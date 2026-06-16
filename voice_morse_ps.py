"""
Voice to Morse Converter - PS (Processing System) Side
PYNQ-Z2 Board - ARMv7l compatible version
---------------------------------------------------------------------------
Location: /home/xilinx/jupyter_notebooks/Group15/morse_voice/voice_morse_ps.py

Uses Vosk (offline STT) - works on ARMv7l (no PyTorch needed)

Flow:
  USB Mic → sounddevice capture → Vosk STT → text_to_morse()
  → write morse string to AXI-mapped MMIO register → PL handles display

Hardware:
  I2C LCD (PCF8574 backpack) → PmodB JB1_P (SCL=W14) / JB1_N (SDA=Y14)
  AXI base address           → 0x41200000

Run:
  cd /home/xilinx/jupyter_notebooks/Group15/morse_voice/
  python3 voice_morse_ps.py
"""

import os
import time
import json
import queue
import sounddevice as sd
from vosk import Model, KaldiRecognizer
from pynq import MMIO

# ── Paths ──────────────────────────────────────────────────────────────────
SCRIPT_DIR      = "/home/xilinx/jupyter_notebooks/Group15/morse_voice"
VOSK_MODEL_PATH = "/home/xilinx/vosk-model-small-en-us-0.15"
BITSTREAM_PATH  = "/home/xilinx/jupyter_notebooks/Group15/morse_voice/voice_morse_bd_wrapper.bit"

# ── AXI register map (must match PL Verilog) ──────────────────────────────
AXI_BASE        = 0x41200000
REG_MORSE_DATA  = 0x00   # [23:0]=packed symbols  [31:24]=ASCII char
REG_MORSE_LEN   = 0x04   # [4:0]=number of symbols
REG_CHAR_READY  = 0x08   # write 1 to trigger PL
REG_STATUS      = 0x0C   # bit0=PL busy  bit1=LCD ready

# ── Audio settings ─────────────────────────────────────────────────────────
SAMPLE_RATE  = 16000   # Vosk requires 16 kHz
RECORD_SECS  = 5       # recording window in seconds
CHANNELS     = 1

# ── Morse code table ───────────────────────────────────────────────────────
# 0 = dot, 1 = dash
MORSE_TABLE = {
    'A': [0,1],        'B': [1,0,0,0],    'C': [1,0,1,0],
    'D': [1,0,0],      'E': [0],          'F': [0,0,1,0],
    'G': [1,1,0],      'H': [0,0,0,0],    'I': [0,0],
    'J': [0,1,1,1],    'K': [1,0,1],      'L': [0,1,0,0],
    'M': [1,1],        'N': [1,0],        'O': [1,1,1],
    'P': [0,1,1,0],    'Q': [1,1,0,1],    'R': [0,1,0],
    'S': [0,0,0],      'T': [1],          'U': [0,0,1],
    'V': [0,0,0,1],    'W': [0,1,1],      'X': [1,0,0,1],
    'Y': [1,0,1,1],    'Z': [1,1,0,0],
    '0': [1,1,1,1,1],  '1': [0,1,1,1,1],  '2': [0,0,1,1,1],
    '3': [0,0,0,1,1],  '4': [0,0,0,0,1],  '5': [0,0,0,0,0],
    '6': [1,0,0,0,0],  '7': [1,1,0,0,0],  '8': [1,1,1,0,0],
    '9': [1,1,1,1,0],
    ' ': [],
}

# ── Morse helpers ──────────────────────────────────────────────────────────
def encode_morse(symbols: list) -> int:
    """Pack dot/dash list into 32-bit integer. Bit0 = first symbol."""
    val = 0
    for i, s in enumerate(symbols):
        val |= (s & 1) << i
    return val

def text_to_morse(text: str) -> list:
    """Return list of (char, symbols) for each character in text."""
    result = []
    for ch in text.upper():
        if ch in MORSE_TABLE:
            result.append((ch, MORSE_TABLE[ch]))
        else:
            result.append((ch, []))
    return result

def morse_string(symbols: list) -> str:
    """Convert symbol list to dot-dash string for display."""
    return ''.join('.' if s == 0 else '-' for s in symbols)

# ── Vosk speech recognition ────────────────────────────────────────────────
def load_vosk_model():
    """Load Vosk model from disk."""
    if not os.path.exists(VOSK_MODEL_PATH):
        raise FileNotFoundError(
            f"\n[PS] ERROR: Vosk model not found at:\n"
            f"  {VOSK_MODEL_PATH}\n\n"
            f"Download it with:\n"
            f"  cd /home/xilinx\n"
            f"  wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip\n"
            f"  unzip vosk-model-small-en-us-0.15.zip\n"
        )
    print("[PS] Loading Vosk model...")
    model = Model(VOSK_MODEL_PATH)
    print("[PS] Vosk model ready.")
    return model

def record_and_transcribe(model) -> str:
    """Record audio from USB mic and transcribe using Vosk."""
    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    recognizer.SetWords(True)

    audio_queue = queue.Queue()

    def audio_callback(indata, frames, time_info, status):
        if status:
            print(f"[PS] Audio status: {status}")
        audio_queue.put(bytes(indata))

    print(f"[PS] Recording {RECORD_SECS}s ... Speak now!")

    with sd.RawInputStream(
        samplerate=SAMPLE_RATE,
        blocksize=8000,
        dtype='int16',
        channels=CHANNELS,
        callback=audio_callback
    ):
        start = time.time()
        while time.time() - start < RECORD_SECS:
            data = audio_queue.get()
            recognizer.AcceptWaveform(data)

    result = json.loads(recognizer.FinalResult())
    text = result.get('text', '').strip()
    return text

# ── AXI / PL helpers ──────────────────────────────────────────────────────
def wait_pl_ready(mmio: MMIO, timeout: float = 5.0) -> bool:
    """Poll STATUS register until PL is not busy."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        status = mmio.read(REG_STATUS)
        if (status & 0x1) == 0:
            return True
        time.sleep(0.01)
    print("[PS] WARNING: PL timeout")
    return False

def send_char_to_pl(mmio: MMIO, ch: str, symbols: list):
    """Write one morse character to PL via AXI registers."""
    ascii_val = (ord(ch) if ch.isprintable() else 0x20) & 0xFF

    if not symbols:
        mmio.write(REG_MORSE_DATA, (ascii_val << 24) | 0x00)
        mmio.write(REG_MORSE_LEN,  0)
    else:
        packed = encode_morse(symbols)
        mmio.write(REG_MORSE_DATA, (ascii_val << 24) | (packed & 0x00FFFFFF))
        mmio.write(REG_MORSE_LEN,  len(symbols))

    # Pulse CHAR_READY to trigger PL
    mmio.write(REG_CHAR_READY, 1)
    time.sleep(0.001)
    mmio.write(REG_CHAR_READY, 0)

    wait_pl_ready(mmio)

# ── Main ───────────────────────────────────────────────────────────────────
def main():
    print("=" * 52)
    print("  Voice → Morse Converter  (PYNQ-Z2 / Vosk)")
    print("=" * 52)

    # Check bitstream exists
    if not os.path.exists(BITSTREAM_PATH):
        print(f"\n[PS] ERROR: Bitstream not found at:\n  {BITSTREAM_PATH}")
        print(f"\n  Copy your .bit file to:\n  {SCRIPT_DIR}/")
        print(f"  and rename it to: voice_morse_bd_wrapper.bit\n")
        return

    # Load bitstream into PL
    print(f"[PS] Loading bitstream from:\n  {BITSTREAM_PATH}")
    from pynq import Overlay
    ol = Overlay(BITSTREAM_PATH)
    print("[PS] Bitstream loaded successfully.")

    # Load Vosk model
    model = load_vosk_model()

    # Map AXI registers
    mmio = MMIO(AXI_BASE, 0x10000)
    print(f"[PS] AXI MMIO mapped @ 0x{AXI_BASE:08X}")

    # Wait for PL LCD init
    print("[PS] Waiting for PL/LCD initialisation...")
    wait_pl_ready(mmio, timeout=10.0)
    print("[PS] PL ready.")

    try:
        while True:
            input("\n[PS] Press ENTER to record (5 seconds)...")

            text = record_and_transcribe(model)

            if not text:
                print("[PS] No speech detected. Please try again.")
                continue

            print(f"\n[PS] Recognised: \"{text}\"")

            morse_chars = text_to_morse(text)

            print("[PS] Morse encoding:")
            morse_line = ""
            for ch, symbols in morse_chars:
                if symbols:
                    ms = morse_string(symbols)
                    morse_line += ms + "  "
                    print(f"       '{ch}'  →  {ms}")
                elif ch == ' ':
                    morse_line += "/ "
                    print(f"       ' '  →  [word gap]")

            print(f"\n[PS] Full morse: {morse_line}")
            print("[PS] Sending to PL...")

            for ch, symbols in morse_chars:
                send_char_to_pl(mmio, ch, symbols)

            print("[PS] Done. Check LCD display and LEDs.")

    except KeyboardInterrupt:
        print("\n[PS] Stopped by user.")

if __name__ == "__main__":
    main()
