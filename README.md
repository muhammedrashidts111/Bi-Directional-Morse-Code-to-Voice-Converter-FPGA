# Bi-Directional Morse Code to Voice Converter Using FPGA

A real-time assistive communication system implemented on the PYNQ-Z2 FPGA platform that enables bidirectional conversion between Morse code and speech. The system combines FPGA-based digital logic with embedded software to provide an accessible communication solution for speech and hearing-impaired users.

---

## Project Information

| Field | Details |
|---------|---------|
| Project Title | Bi-Directional Morse Code to Voice Converter Using FPGA |
| Duration | 6 Months |
| Domain | Embedded Systems, FPGA, Assistive Technology |
| Platform | PYNQ-Z2 (Zynq-7000 SoC) |
| Team Size | 4 |
| Role | Hardware and Software Developer |

---

## Project Overview

The system supports two-way communication:

### Morse Code → Voice
Users enter Morse code using push buttons connected to the FPGA. The Programmable Logic (PL) decodes Morse sequences into ASCII characters, which are then converted into speech using the eSpeak Text-to-Speech engine running on the ARM Processing System (PS).

### Voice → Morse
Speech captured through a USB microphone is processed using the Vosk offline Speech-to-Text engine. The recognized text is converted into Morse code and displayed using FPGA-controlled LEDs.

---

## Key Features

- Bidirectional Morse ↔ Speech Conversion
- FPGA-based Real-Time Processing
- Offline Speech Recognition (Vosk)
- Offline Text-to-Speech (eSpeak)
- Audio and Visual Feedback
- No Internet Dependency
- Assistive Communication Support
- Embedded FPGA + ARM Co-Design

---

## System Architecture

### Block Diagram

![Block Diagram](images/block_diagram.png)

---

## Hardware Setup

![Hardware Setup](images/hardware_setup.png)

---

## Results

![Results](images/results.png)

---

## Technologies Used

### Hardware

- PYNQ-Z2 FPGA Board
- Zynq-7000 SoC
- USB Microphone
- Push Buttons
- Onboard LEDs
- Audio Output Interface

### Software

- Python 3
- Verilog HDL
- Vivado Design Suite
- PYNQ Framework
- Vosk Speech Recognition
- eSpeak Text-to-Speech
- MMIO
- AXI GPIO

---

## Software Flow

### Voice to Morse

```text
USB Microphone
      ↓
Vosk Speech Recognition
      ↓
Python Processing
      ↓
AXI Interface
      ↓
FPGA Logic
      ↓
LED Morse Output
```

### Morse to Voice

```text
Push Buttons
      ↓
FPGA Morse Decoder
      ↓
ASCII Output
      ↓
eSpeak TTS
      ↓
Audio Output
```

---

## Repository Structure

```text
Bi-Directional-Morse-Code-to-Voice-Converter-FPGA
│
├── README.md
│
├── docs
│   └── Final_Project_Presentation.pptx
│
├── software
│   ├── vosk_capture.py
│   └── voice_morse_ps.py
│
├── hardware
│   ├── voice_morse_pl_top.v
│   ├── pynq_z2.xdc
│   ├── morse_voice.bit
│   └── morse_voice.hwh
│
└── images
    ├── block_diagram.png
    ├── hardware_setup.png
    └── results.png
```

---

## Hardware Files

### Verilog Design

- `voice_morse_pl_top.v`
- Morse Encoder FSM
- Morse Decoder FSM
- Debouncer Logic
- AXI Interface Components

### Constraints

- `pynq_z2.xdc`

### FPGA Build Artifacts

- `morse_voice.bit`
- `morse_voice.hwh`

---

## Python Components

### Voice Recognition Module

`vosk_capture.py`

Features:

- Offline Speech Recognition
- USB Audio Capture
- Vosk Integration
- Real-Time Processing

### Processing System Controller

`voice_morse_ps.py`

Features:

- Speech-to-Morse Conversion
- MMIO Communication
- AXI Register Access
- FPGA Control Interface

---

## Applications

- Assistive Communication
- Speech and Hearing Impairment Support
- Emergency Communication
- Disaster Recovery Systems
- Morse Code Education
- FPGA Learning Platform

---

## Future Enhancements

- Multilingual Speech Support
- Wireless Communication Interface
- OLED/LCD Display Support
- Noise-Robust Speech Recognition
- Extended Morse Character Set
- Mobile Application Integration



---

## Academic Project

Department of Electronics and Communication Engineering

Government Model Engineering College, Kochi

Guided by:
Dr. Rajesh Mohan R
