# ditoo-libre

**Open-source Linux interface for the Divoom Ditoo** — freed from the proprietary phone app.

Control your Ditoo's 16×16 LED matrix, hardware clock, 10-slot alarms (with all 15 built-in ROM tones), RGB mood lamp, music visualizers, scoreboard, weather display, standalone `0x49` animations, 16×16 browser Pixel Studio, and a **playable 16×16 C64 Bruce Lee game with 1984 SID music** — directly over Bluetooth RFCOMM Channel 1.

## Features

- **Hardware Protocol Explorer (`./bin/ditoo-libre explore`)** — Cyan/Teal TrueColor RFCOMM Ch.1 lab for Clock styles (`0x45 00`), RTC sync (`0x18`), RGB Mood Lamp & Effects (`0x45 01`), Native Music Visualizers (`0x45 04`), Scoreboard (`0x45 06`), Weather (`0x5F`), Volume/Brightness, and Raw Hex packet testing.
- **10-Slot Hardware Alarm Manager (`./bin/ditoo-libre alarm`)** — Read (`0x42`) and edit (`0x43`) all 10 hardware alarm slots with named built-in ROM tones (`1..15`).
- **Playable C64 Bruce Lee Game (`./bin/ditoo-libre bruce`)** — Control Bruce Lee live on the 16×16 matrix using the Ditoo's physical buttons (`◀`/`▶` run, `+` jump, `−` duck, Lever fist punch / flying jump kick, `☼` mute) with a 3-voice 1984 C64 SID soundtrack & SFX, plus automatic hardware volume mid-centering (`MID_VOL = 12`) so `+`/`−` work infinitely without drifting speaker volume.
- **16×16 Pixel Studio & Live Mirror (`./bin/ditoo-libre studio`)** — Local browser editor & real-time hardware mirror at `http://127.0.0.1:5004/simple` and `/studio`.
- **Standalone `0x49` Animation Uploader (`./bin/ditoo-libre upload --preset bruce-fight`)** — Upload multi-frame pixel animations that keep looping on the Ditoo even after Bluetooth disconnects.

## Requirements

- Linux with BlueZ (`bluetoothctl`), PipeWire/PulseAudio (`pw-play` or `paplay` for Bruce Lee SID audio)
- **System Python 3** (`/usr/bin/python3`, compiled with `socket.AF_BLUETOOTH`)
- `Pillow` (`sudo apt install python3-pil` or `pip install Pillow`)

## Quick Start

1. Pair your Ditoo via Bluetooth (`Ditoo-audio`, ignore the `Ditoo-light` BLE beacon).
2. `ditoo-libre` automatically detects your paired `Ditoo-audio` MAC via `bluetoothctl` — or set `DITOO_MAC=XX:XX:XX:XX:XX:XX` / copy `config.example.json` to `config.json`.
3. Launch the interactive TrueColor menu:

```bash
./bin/ditoo-libre
```

Or run any command directly:

```bash
./bin/ditoo-libre explore                  # RFCOMM Hardware Protocol Explorer
./bin/ditoo-libre bruce                    # Playable 16x16 C64 Bruce Lee + 1984 SID
./bin/ditoo-libre studio                   # 16x16 Pixel Studio & Live Mirror (:5004)
./bin/ditoo-libre clock                    # Sync Ditoo clock to host time
./bin/ditoo-libre alarm                    # Interactive 10-slot Alarm Manager
./bin/ditoo-libre alarm 07:30 --slot 0     # Set daily alarm directly
./bin/ditoo-libre upload --preset bruce-fight  # Upload standalone 0x49 loop
./bin/ditoo-libre mode bt                  # Switch audio source (bt|sd|aux|fm)
./bin/ditoo-libre doctor                   # Verify Bluetooth, Python & assets
```

## Optional: Editable Python Install

To import `ditoo_libre` from other projects (such as a personal AI walkie-talkie):

```bash
/usr/bin/python3 -m pip install --user -e .
```

---

<p align="center">
  <a href="https://dusseiller.ch/">
    <img src="assets/sprites/c64_bruce_kick.gif" alt="Bruce Lee C64" height="48">
  </a><br>
  <sub>Built at SGMK / Hackteria Lab · <a href="https://dusseiller.ch/">dusseiller.ch</a></sub>
</p>
