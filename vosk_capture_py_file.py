"""
vosk_capture.py  —  Voice-to-Morse PYNQ-Z2
===========================================
Captures audio directly from the TI PCM2902 USB microphone using pyusb
(bypasses ALSA/sounddevice entirely — works even when arecord shows no cards).

Device:
    Bus 001 Device 002: ID 08bb:2902  Texas Instruments PCM2902 Audio Codec

Confirmed interface layout (from device probe):
    Interface 0  alt=0  class=1 sub=1  — Audio Control          (no endpoints)
    Interface 1  alt=0  class=1 sub=2  — Audio Streaming idle    (no endpoints)
    Interface 1  alt=1  class=1 sub=2  — Audio Streaming ACTIVE  ← mic
                                         EP 0x82 iso IN  maxpkt=100  attr=9
    Interface 2  alt=0  class=3 sub=0  — HID (buttons/volume)   (not used)

Capture chain:
    USB ISO read (48 kHz, 16-bit mono)
        → downsample 3:1 → 16 kHz
        → accumulate 0.5 s chunks
        → Vosk KaldiRecognizer
        → yield text strings

Dependencies:
    /usr/local/share/pynq-venv/bin/pip install pyusb vosk

Usage:
    from vosk_capture import VoskCapture
    stt = VoskCapture()
    for text in stt.listen():
        print("Recognised:", text)
    stt.stop()
"""

import json
import struct
import logging
import threading
import queue
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional imports
# ---------------------------------------------------------------------------
try:
    import usb.core
    import usb.util
except ImportError:
    raise ImportError(
        "pyusb not found.\n"
        "Install: sudo /usr/local/share/pynq-venv/bin/pip install pyusb"
    )

try:
    import vosk
except ImportError:
    raise ImportError(
        "vosk not found.\n"
        "Install: sudo /usr/local/share/pynq-venv/bin/pip install vosk"
    )

# ---------------------------------------------------------------------------
# PCM2902 USB identifiers  (confirmed by lsusb + device probe)
# ---------------------------------------------------------------------------
VENDOR_ID  = 0x08BB
PRODUCT_ID = 0x2902

# Audio Streaming IN — confirmed from device probe
MIC_INTERFACE   = 1      # Interface 1 = audio streaming
MIC_ALTERNATE   = 1      # alt=1 = active (iso IN enabled)
MIC_ENDPOINT    = 0x82   # EP addr=0x82, attr=9 (isochronous), dir=IN
MIC_PACKET_SIZE = 100    # wMaxPacketSize = 100 bytes = 50 samples per 1 ms frame

# Rates
CAPTURE_RATE     = 48000  # PCM2902 hardware capture rate (Hz)
VOSK_RATE        = 16000  # Vosk requires 16 kHz
DOWNSAMPLE_RATIO = CAPTURE_RATE // VOSK_RATE   # = 3

# ISO packets per USB read call
ISO_PACKETS = 16

# Accumulate this many 16 kHz samples before feeding Vosk (~0.5 s)
VOSK_CHUNK_SAMPLES = 8000

# Default model path
DEFAULT_MODEL = "/home/xilinx/jupyter_notebooks/Group15/combined/vosk-model"


# ---------------------------------------------------------------------------
# Downsample: 48 kHz → 16 kHz by keeping every 3rd sample
# ---------------------------------------------------------------------------
def _downsample(raw_bytes: bytes, ratio: int) -> bytes:
    n = len(raw_bytes) // 2
    if n == 0:
        return b""
    samples = struct.unpack_from(f"<{n}h", raw_bytes)
    kept = samples[::ratio]
    return struct.pack(f"<{len(kept)}h", *kept)


# ---------------------------------------------------------------------------
# VoskCapture
# ---------------------------------------------------------------------------
class VoskCapture:
    """
    Continuous speech recogniser using pyusb to read directly from the
    TI PCM2902 USB microphone, feeding audio into Vosk offline STT.

    Parameters
    ----------
    model_path : str
        Directory containing the unpacked Vosk model.
    sample_rate : int
        Output sample rate expected by Vosk (default 16000).
    """

    def __init__(
        self,
        model_path: str = DEFAULT_MODEL,
        device=None,          # accepted for API compatibility — ignored (pyusb finds mic by VID/PID)
        sample_rate: int = VOSK_RATE,
    ):
        # ---- Vosk ----
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Vosk model not found at '{model_path}'.\n"
                "Download and extract:\n"
                "  wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip\n"
                "  unzip vosk-model-small-en-us-0.15.zip\n"
                f"  mv vosk-model-small-en-us-0.15 {model_path}"
            )

        logger.info("Loading Vosk model from %s ...", model_path)
        vosk.SetLogLevel(-1)
        self._model      = vosk.Model(str(model_path))
        self._recogniser = vosk.KaldiRecognizer(self._model, sample_rate)
        self._recogniser.SetMaxAlternatives(0)
        self._recogniser.SetWords(False)

        self._sample_rate    = sample_rate
        self._q              = queue.Queue()
        self._stop_event     = threading.Event()
        self._dev            = None
        self._capture_thread = None

        logger.info("VoskCapture ready | model=%s | rate=%d Hz",
                    model_path.name, sample_rate)

    # ------------------------------------------------------------------
    # USB open / close
    # ------------------------------------------------------------------
    def _open_device(self):
        """Find PCM2902, detach kernel driver, set active alternate."""
        dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
        if dev is None:
            raise RuntimeError(
                f"USB mic not found (VID=0x{VENDOR_ID:04x} PID=0x{PRODUCT_ID:04x}).\n"
                "Check USB connection and run:  lsusb"
            )

        # ----------------------------------------------------------------
        # CRITICAL FIX: detach kernel drivers from ALL interfaces BEFORE
        # set_configuration().  The snd_usb_audio module claims interfaces
        # 0 and 1 at enumeration time; detaching after set_configuration()
        # is too late and causes [Errno 16] Resource busy.
        # ----------------------------------------------------------------
        cfg = dev.get_active_configuration()
        if cfg is None:
            # No active config yet — iterate via configuration 1
            try:
                cfg = dev[0]
            except Exception:
                cfg = None

        # Collect every interface number present on the device
        iface_numbers = set()
        if cfg is not None:
            for intf in cfg:
                iface_numbers.add(intf.bInterfaceNumber)
        else:
            # Fallback: known PCM2902 interface numbers
            iface_numbers = {0, 1, 2}

        for iface in iface_numbers:
            try:
                if dev.is_kernel_driver_active(iface):
                    logger.info("Detaching kernel driver from interface %d ...", iface)
                    dev.detach_kernel_driver(iface)
                    logger.info("  → detached interface %d", iface)
            except usb.core.USBError as e:
                logger.debug("  detach iface %d skipped: %s", iface, e)

        # Now safe to set configuration
        dev.set_configuration()

        # Explicitly claim the audio streaming interface so the kernel
        # cannot re-acquire it before we start reading.
        usb.util.claim_interface(dev, MIC_INTERFACE)

        # Switch to alternate setting 1 — activates the isochronous IN endpoint
        dev.set_interface_altsetting(
            interface=MIC_INTERFACE,
            alternate_setting=MIC_ALTERNATE
        )

        logger.info(
            "PCM2902 opened | interface=%d alt=%d endpoint=0x%02x maxpkt=%d",
            MIC_INTERFACE, MIC_ALTERNATE, MIC_ENDPOINT, MIC_PACKET_SIZE
        )
        self._dev = dev

    def _close_device(self):
        """Switch back to idle alt setting and release."""
        if self._dev is None:
            return
        try:
            self._dev.set_interface_altsetting(
                interface=MIC_INTERFACE,
                alternate_setting=0
            )
            usb.util.release_interface(self._dev, MIC_INTERFACE)
            try:
                self._dev.attach_kernel_driver(MIC_INTERFACE)
            except Exception:
                pass
        except Exception as e:
            logger.warning("Device close warning: %s", e)
        finally:
            usb.util.dispose_resources(self._dev)
            self._dev = None
            logger.info("PCM2902 released.")

    # ------------------------------------------------------------------
    # USB capture thread
    # ------------------------------------------------------------------
    def _capture_loop(self):
        """
        Background thread: reads isochronous packets from EP 0x82,
        downsamples 48→16 kHz, accumulates ~0.5 s chunks, pushes to queue.
        """
        accumulator  = b""
        target_bytes = VOSK_CHUNK_SAMPLES * 2   # 16-bit samples → bytes

        logger.info("USB capture thread started.")

        while not self._stop_event.is_set():
            try:
                data = self._dev.read(
                    MIC_ENDPOINT,
                    MIC_PACKET_SIZE * ISO_PACKETS,
                    timeout=100
                )
                if len(data) == 0:
                    continue

                downsampled  = _downsample(bytes(data), DOWNSAMPLE_RATIO)
                accumulator += downsampled

                while len(accumulator) >= target_bytes:
                    self._q.put(accumulator[:target_bytes])
                    accumulator = accumulator[target_bytes:]

            except usb.core.USBTimeoutError:
                continue
            except usb.core.USBError as e:
                if self._stop_event.is_set():
                    break
                logger.error("USB read error: %s", e)
                break

        logger.info("USB capture thread stopped.")

    # ------------------------------------------------------------------
    # Generator
    # ------------------------------------------------------------------
    def listen(self):
        """
        Open the USB mic, start capture, and yield recognised sentences
        as plain lowercase strings. Empty results are suppressed.

        Yields
        ------
        str
            Transcribed text, stripped and lowercased.
        """
        self._stop_event.clear()
        self._open_device()

        self._capture_thread = threading.Thread(
            target=self._capture_loop,
            daemon=True,
            name="usb-capture"
        )
        self._capture_thread.start()

        logger.info("Listening ... (speak into USB mic)")

        try:
            while not self._stop_event.is_set():
                try:
                    chunk = self._q.get(timeout=0.2)
                except queue.Empty:
                    continue

                if self._recogniser.AcceptWaveform(chunk):
                    result = json.loads(self._recogniser.Result())
                    text   = result.get("text", "").strip().lower()
                    if text:
                        logger.info("Recognised: '%s'", text)
                        yield text

            # Flush any final partial result
            final = json.loads(self._recogniser.FinalResult())
            text  = final.get("text", "").strip().lower()
            if text:
                yield text

        finally:
            self._stop_event.set()
            if self._capture_thread:
                self._capture_thread.join(timeout=2.0)
            self._close_device()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def stop(self):
        """Signal the listen() generator to stop."""
        self._stop_event.set()
        logger.info("VoskCapture stop requested.")

    @staticmethod
    def list_devices():
        """Print all connected USB devices."""
        devices = list(usb.core.find(find_all=True))
        if not devices:
            print("No USB devices found.")
            return
        print(f"{'VID':>6}  {'PID':>6}  {'Manufacturer':<30}  Product")
        print("-" * 72)
        for d in devices:
            try:
                mfr  = usb.util.get_string(d, d.iManufacturer) if d.iManufacturer else ""
                prod = usb.util.get_string(d, d.iProduct)      if d.iProduct      else ""
            except Exception:
                mfr, prod = "", ""
            print(f"0x{d.idVendor:04x}  0x{d.idProduct:04x}  {mfr:<30}  {prod}")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.stop()


# ---------------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    if "--list-devices" in sys.argv:
        VoskCapture.list_devices()
        sys.exit(0)

    print("USB mic capture test — speak into the mic. Ctrl+C to stop.")
    print(f"Model : {DEFAULT_MODEL}")
    print(f"Device: VID=0x{VENDOR_ID:04x} PID=0x{PRODUCT_ID:04x} "
          f"EP=0x{MIC_ENDPOINT:02x} iface={MIC_INTERFACE} alt={MIC_ALTERNATE}")
    print("-" * 55)

    try:
        stt = VoskCapture()
        for text in stt.listen():
            print(f">> {text}")
            if "stop" in text:
                stt.stop()
                break
    except KeyboardInterrupt:
        print("\nStopped by user.")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)
