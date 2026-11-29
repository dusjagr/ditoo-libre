# ditoo-libre

**Open-source Linux interface for the Divoom Ditoo** — freed from the proprietary phone app.

Control your Ditoo's 16×16 LED matrix, hardware clock, 10-slot alarms (with all 15 built-in ROM tones), RGB mood lamp, music visualizers, scoreboard, weather display, standalone `0x49` animations, 16×16 browser Pixel Studio, and a **playable 16×16 C64 Bruce Lee game with 1984 SID music** — directly over Bluetooth RFCOMM Channel 1.

---

## Features

- **Interactive TrueColor TUI (`ditoo-libre`)** — Unified menu to launch every mode from the terminal.
- **Hardware Protocol Explorer (`ditoo-libre explore`)** — Interactive RFCOMM Ch.1 lab for Clock styles (`0x45 00`), RTC sync (`0x18`), RGB Mood Lamp & Effects (`0x45 01`), Native Music Visualizers (`0x45 04`), Scoreboard (`0x45 06`), Weather (`0x5F`), Volume/Brightness, and Raw Hex packet testing.
- **10-Slot Hardware Alarm Manager (`ditoo-libre alarm`)** — Read (`0x42`) and edit (`0x43`) all 10 hardware alarm slots with named built-in ROM tones (`1..15`).
- **Playable C64 Bruce Lee Game (`ditoo-libre bruce`)** — Control Bruce Lee live on the 16×16 matrix using the Ditoo's physical buttons (`◀`/`▶` run, `+` jump, `−` duck, Lever fist punch / flying jump kick, `☼` mute) with a 3-voice 1984 C64 SID soundtrack & SFX, plus automatic hardware volume mid-centering (`MID_VOL = 12`) so `+`/`−` work without drifting speaker volume.
- **Web Hub, Controls & 16×16 Pixel Studio (`ditoo-libre studio`)** — Local browser server (`http://127.0.0.1:5004/`) with live hardware mirror & streaming visual presets (`/`), hardware controls, internal ROM visuals & 10-slot alarms (`/controls`), and 16×16 Pixel & Animation Studio (`/studio`).
- **Standalone `0x49` Animation Uploader (`ditoo-libre upload --preset bruce-fight`)** — Upload multi-frame pixel animations that keep looping on the Ditoo even after Bluetooth disconnects.

---

## Requirements

- **Linux** with BlueZ (`bluetoothctl`)
- **System Python 3** (`/usr/bin/python3`, compiled with `socket.AF_BLUETOOTH`)
- **Pillow** (`python3-pil` or `pip install Pillow`)
- **Audio player** (optional, for Bruce Lee SID music): `pw-play` (PipeWire) or `paplay` (PulseAudio) or `aplay` (ALSA)

### Install System Dependencies

**Debian / Ubuntu:**
```bash
sudo apt update
sudo apt install bluez python3-pil pipewire-audio
```

**Arch Linux:**
```bash
sudo pacman -S bluez bluez-utils python-pillow pipewire-pulse
```

**Fedora:**
```bash
sudo dnf install bluez python3-pillow pipewire-utils
```

---

## Setup & Bluetooth Pairing

### 1. Pair your Ditoo

Turn on your Divoom Ditoo and pair it via `bluetoothctl`:

```bash
bluetoothctl
> power on
> scan on
# Wait until you see "Ditoo-audio" (ignore "Ditoo-light", which is the BLE beacon)
> pair XX:XX:XX:XX:XX:XX
> trust XX:XX:XX:XX:XX:XX
> connect XX:XX:XX:XX:XX:XX
> quit
```

> **Tip:** Always pair **`Ditoo-audio`** (classic Bluetooth / BR-EDR), not `Ditoo-light`. `ditoo-libre` auto-detects the paired `Ditoo-audio` MAC address via `bluetoothctl`.

### 2. Optional: Allow Physical Button Input (AVRCP)

For `ditoo-libre bruce` to read the Ditoo's `◀`, `▶`, and `Lever` buttons via `/dev/input/event*` without `sudo`, add your user to the `input` group (then log out and back in):

```bash
sudo usermod -aG input "$USER"
```

### 3. Clone & Verify

```bash
git clone https://github.com/dusjagr/ditoo-libre.git
cd ditoo-libre
./bin/ditoo-libre doctor
```

### 4. Optional: Install as a CLI & Python Library

To run `ditoo-libre` from anywhere or import `ditoo_libre` in your own Python scripts:

```bash
/usr/bin/python3 -m pip install --user -e .
```

---

## Configuration

`ditoo-libre` resolves settings in the following order (highest priority first):

1. CLI flags: `--config /path/to/config.json`, `--mac XX:XX:XX:XX:XX:XX`
2. Environment variables: `DITOO_MAC`, `DITOO_BRIGHTNESS`, `DITOO_WEB_PORT`
3. Config file: `./config.json` (repo root) or `~/.config/ditoo-libre/config.json`
4. Auto-detection: first paired `Ditoo-audio` device in `bluetoothctl`

To create a local config file:

```bash
cp config.example.json config.json
```

`config.example.json`:
```json
{
  "mac": "",
  "brightness": 95,
  "web_host": "127.0.0.1",
  "web_port": 5004
}
```
Leave `"mac": ""` for automatic detection, or set your device's MAC address explicitly.

---

## Usage

Launch the interactive TrueColor menu:

```bash
./bin/ditoo-libre
```

Or run any subcommand directly:

```bash
# Interactive RFCOMM Hardware Protocol Explorer
./bin/ditoo-libre explore

# Playable 16x16 C64 Bruce Lee game + 1984 SID soundtrack (use --no-music to mute)
./bin/ditoo-libre bruce

# Web Hub, Controls & 16x16 Pixel Studio (http://127.0.0.1:5004/, /controls, /studio)
./bin/ditoo-libre studio

# Sync Ditoo hardware clock to host time & show Clock view
./bin/ditoo-libre clock

# Interactive 10-slot Hardware Alarm Manager
./bin/ditoo-libre alarm

# Set or disable a daily alarm directly
./bin/ditoo-libre alarm 07:30 --slot 0 --tone 1 --vol 80
./bin/ditoo-libre alarm off --slot 0

# Upload a standalone looping 0x49 animation
# Presets: dingir, bruce, bruce-fight, bruce-run, bruce-climb, ninja, yamo, starfield
./bin/ditoo-libre upload --preset bruce-fight

# Switch Ditoo audio source
./bin/ditoo-libre mode bt    # bt | sd | sd5

# Verify Python AF_BLUETOOTH, Pillow, audio player & Bluetooth pairing
./bin/ditoo-libre doctor
```

### Bruce Lee Physical Controls

| Ditoo Button | Action |
| :--- | :--- |
| `◀` / `▶` | Run left / right |
| `+` | Jump |
| `−` | Duck |
| `Lever` (Play/Pause) | Fist punch (standing) / Flying jump kick (in air) |
| `☼` (Sun/Brightness) | Toggle SID music mute |

---

## Using `ditoo_libre` as a Python Library

Once installed with `pip install --user -e .`, you can control the Ditoo from your own Python scripts:

```python
from ditoo_libre.config import load_config
from ditoo_libre.core.protocol import DitooConnection, cmd_clock, encode_16x16_frame
from ditoo_libre.visuals import frame_dingir

cfg = load_config()
conn = DitooConnection(cfg["mac"], brightness=95)
conn.connect()

# Send a live 16x16 procedural frame
pixels = frame_dingir(0.0)
conn.send_frame(pixels)

# Or switch back to the native hardware clock
conn.send_packet(cmd_clock(clock_type=0, show_time=True))
conn.close()
```

See [docs/PROTOCOL.md](docs/PROTOCOL.md) for the full RFCOMM Channel 1 packet format and command opcode reference.

---

## Android App (`android/`)

`android/` packages the exact same graphical web interface (**Live Hub**, **Controls & Alarms**, and **16×16 Pixel Studio**) into a standalone Android APK backed by native Classic Bluetooth RFCOMM (`BluetoothSocket`) — no terminal, Termux, or PC server required.

### How to Install the APK (1-Tap)

1. **Direct Download (easiest — no unzipping, no GitHub login):** Open [Releases → `ditoo-libre.apk`](https://github.com/dusjagr/ditoo-libre/releases/download/latest/ditoo-libre.apk) directly on your Android phone, then tap **Open → Install** (if Google Play Protect warns about an unrecognized developer, tap **More details → Install anyway**).
2. **Android Studio (build from source):** Open the `android/` folder in Android Studio (JDK 17, Android SDK 35) and click **Run** or **Build APK(s)**.

### Using It on Your Phone

1. Pair **`Ditoo-audio`** in Android's Bluetooth Settings (ignore `Ditoo-light`).
2. Open **ditoo-libre**, grant Bluetooth permission when prompted, and tap **Connect** (or it connects automatically when `Ditoo-audio` is paired).
3. Use **Live Hub** (`/`), **Controls & Alarms** (`/controls`), and **Pixel Studio** (`/studio` with touch drag-to-paint) directly on your phone.

---

## Troubleshooting

- **`socket.AF_BLUETOOTH` missing:** You are running a custom Python build (pyenv, conda, uv, or flatpak) compiled without BlueZ headers. Use `/usr/bin/python3` (the `./bin/ditoo-libre` launcher enforces this automatically).
- **Connection refused / timeout:** Make sure you paired `Ditoo-audio` (not `Ditoo-light`), the Ditoo is powered on, and no phone app is currently holding RFCOMM Channel 1.
- **`◀`/`▶`/`Lever` buttons not detected:** Ensure your user is in the `input` group (`sudo usermod -aG input "$USER"` and re-login) and the Ditoo is in Bluetooth audio mode (`./bin/ditoo-libre mode bt`).

---

## Development & Tests

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```

## How It Was Built & Acknowledgements

`ditoo-libre` was built over a multi-day hardware-hacking sprint at **SGMK / Hackteria Lab** (spun out of a local wireless AI walkie-talkie experiment into a clean, standalone open-source Linux controller for the Divoom Ditoo).

### Protocol & Community Sources
- **[RomRider/node-divoom-timebox-evo (`PROTOCOL.md`)](https://github.com/RomRider/node-divoom-timebox-evo/blob/master/PROTOCOL.md)** and the broader Divoom reverse-engineering community — foundational reference for the `0x01..0x02` Bluetooth SPP packet framing, LSB palette-packed 16×16 image/animation encoding (`0x44` / `0x49`), and shared Timebox-Evo / Ditoo display opcodes (`0x18`, `0x45`, `0x5F`, `0x74`).
- **Empirical Ditoo Hardware Probing** — live RFCOMM Channel 1 testing on real Ditoo hardware to:
  - Lock onto Classic Bluetooth `Ditoo-audio` RFCOMM Channel 1 (`Serial Port 1`) while avoiding HFP Channel 3 and the `Ditoo-light` BLE beacon.
  - Decode the `0x42` 10-slot hardware alarm query (`04 42 55` + 10×10-byte records), verify `0x43` alarm writes and `0x40` sleep sounds, and audition/name all **15 built-in ROM ringtones**.
  - Map Ditoo's split Linux input path: `◀`, `▶`, and `Lever` arrive as Linux **AVRCP** events (`/dev/input/event*`), while `+`, `−`, and `☼` arrive as **RFCOMM Channel 1** notifications (which inspired the `MID_VOL = 12` volume mid-centering hack so `+`/`−` work continuously as Jump/Duck game controls).

### Retro Art, Audio & Open-Source Stack
- **1984 Commodore 64 *Bruce Lee* Tribute** — inspired by the classic 1984 Datasoft game (Ron J. Fortier; C64 SID music by John A. Fitzpatrick), with custom 16×16 pixel sprite sheets (`assets/sprites/c64_*.gif`) and a Python-synthesized C64 SID soundtrack & SFX engine.
- **Linux & Python Ecosystem** — built directly on **BlueZ** (`bluetoothctl`), Linux kernel **`AF_BLUETOOTH` / `BTPROTO_RFCOMM`** sockets via system Python 3, **`evdev`** (`/dev/input/event*`), **PipeWire / PulseAudio** (`pw-play` / `paplay`), and **Pillow (PIL)** — zero proprietary apps or cloud services.

## License

MIT — see [LICENSE](LICENSE).

---

<p align="center">
  <a href="https://dusseiller.ch/">
    <img src="assets/sprites/c64_bruce_kick.gif" alt="Bruce Lee C64" height="48">
  </a><br>
  <sub>Built at SGMK / Hackteria Lab · <a href="https://dusseiller.ch/">dusseiller.ch</a></sub>
</p>
