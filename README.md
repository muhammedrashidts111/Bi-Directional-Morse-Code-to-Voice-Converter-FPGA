# Bi-Directional-Morse-Code-to-Voice-Converter-FPGA
Real-time FPGA-based bidirectional Morse code and speech conversion system using PYNQ-Z2, Verilog, Python, Vosk STT and eSpeak TTS.



## Overview

This project implements a real-time bidirectional communication system capable of converting Morse code into speech and speech into Morse code using the PYNQ-Z2 FPGA platform.

The system combines FPGA-based digital logic with embedded software to provide an assistive communication solution for speech and hearing-impaired users.

---

## Project Information

- Duration: 6 Months
- Domain: Embedded Systems and FPGA Design
- Platform: PYNQ-Z2 (Zynq-7000 SoC)
- Team Size: 4
- Role: Hardware and Software Developer

---

## Technologies Used

### Hardware

- FPGA (PYNQ-Z2)
- Verilog HDL
- Vivado Design Suite

### Software

- Python
- Vosk Speech Recognition
- eSpeak Text-to-Speech
- PYNQ Framework
- MMIO and AXI GPIO

---

## Features

- Voice to Morse Conversion
- Morse to Voice Conversion
- Offline Speech Recognition
- Offline Text-to-Speech
- Real-Time FPGA Processing
- Audio and Visual Feedback
- Fully Offline Operation

---

## System Architecture

### Voice to Morse

USB Microphone
→ Vosk Speech Recognition
→ Python Processing
→ AXI Interface
→ FPGA Logic
→ Morse LED Output

### Morse to Voice

Push Buttons
→ FPGA Decoder
→ ASCII Output
→ eSpeak TTS
→ Audio Output

---

## Repository Structure

docs/       Project documentation and presentation

software/   Python source code

hardware/   Verilog source files, constraints and FPGA bitstream

images/     Block diagrams and screenshots

---

## Future Improvements

- Wireless communication support
- Multilingual speech support
- OLED display integration
- Improved noise-robust speech recognition
- Extended Morse character support
