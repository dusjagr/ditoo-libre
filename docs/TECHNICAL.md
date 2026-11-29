# ditoo-libre — Technical Guide, CLI & Developer Reference

This document covers detailed Linux setup, configuration, all CLI subcommands, Python library usage, building the Android APK from source, and troubleshooting.

For the low-level Bluetooth RFCOMM binary packet format and opcodes, see [docs/PROTOCOL.md](PROTOCOL.md).

---

## 1. Linux System Dependencies

`ditoo-libre` uses **system Python 3** (`/usr/bin/python3`, compiled with `socket.AF_BLUETOOTH`) and **Pillow** — no Node.js or external Bluetooth wrapper libraries are required.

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

## 2. Bluetooth Pairing on Linux (`bluetoothctl`)

Always pair **`Ditoo-audio`** (Classic Bluetooth BR/EDR), **not** `Ditoo-light` (which is only the BLE beacon and has no RFCOMM Channel 1):

```bash
bluetoothctl
> power on
> scan on
# Wait for "Ditoo-audio" to appear
> pair XX:XX:XX:XX:XX:XX
> trust XX:XX:XX:XX:XX:XX
> connect XX:XX:XX:XX:XX:XX
> quit
```

`ditoo-libre` automatically detects your paired `Ditoo-audio` MAC via `bluetoothctl` (compatible with both BlueZ ≤ 5.64 `paired-devices` and BlueZ ≥ 5.65 `devices Paired`).

### Optional: Physical Button Input (`◀`, `▶`, `Lever`) without `sudo`

For the terminal Bruce Lee game (`./bin/ditoo-libre bruce`) to read AVRCP button events from `/dev/input/event*`:

```bash
sudo usermod -aG input "$USER"
# Log out and log back in for the group change to apply
```

---

## 3. Configuration Priority

Settings are resolved in the following order (highest priority first):

1. CLI flags: `--config /path/to/config.json`, `--mac XX:XX:XX:XX:XX:XX`
2. Environment variables: `DITOO_MAC`, `DITOO_BRIGHTNESS`, `DITOO_WEB_PORT`
3. Config file: `./config.json` (repo root) or `~/.config/ditoo-libre/config.json`
4. Auto-detection: first paired `Ditoo-audio` device in `bluetoothctl`

Copy `config.example.json` to `config.json` to customize defaults:

```json
{
  "mac": "",
  "brightness": 95,
  "web_host": "127.0.0.1",
  "web_port": 5004
}
```
Leave `"mac": ""` for automatic detection.

---

## 4. Full CLI Reference

Run `./bin/ditoo-libre` for the interactive TrueColor launcher menu, or call any subcommand directly:

```bash
# Web Hub, Controls & Alarms, Bruce Lee & 16x16 Pixel Studio (:5004)
./bin/ditoo-libre studio

# Interactive RFCOMM Hardware Protocol Explorer
./bin/ditoo-libre explore

# Playable 16x16 C64 Bruce Lee game + 1984 SID soundtrack (--no-music to mute)
./bin/ditoo-libre bruce

# Sync Ditoo internal RTC to host time (0x18) and switch to Clock view
./bin/ditoo-libre clock

# Interactive 10-slot Hardware Alarm Manager (reads 0x42, writes 0x43)
./bin/ditoo-libre alarm

# Set or disable an alarm slot directly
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

### Bruce Lee Physical Ditoo Controls

| Ditoo Button | Action |
| :--- | :--- |
| `◀` / `▶` | Run left / right |
| `+` | Jump |
| `−` | Duck |
| `Lever` (Play/Pause) | Fist punch (standing) / Flying jump kick (in mid-air) |
| `☼` (Sun/Brightness) | Toggle 1984 C64 SID music mute (or Restart on Game Over) |

---

## 5. Using `ditoo_libre` as a Python Library

Install in editable mode using system Python:

```bash
/usr/bin/python3 -m pip install --user -e .
```

Minimal Python example:

```python
from ditoo_libre.config import load_config
from ditoo_libre.core.protocol import DitooConnection, cmd_clock
from ditoo_libre.visuals import frame_dingir

cfg = load_config()
conn = DitooConnection(cfg["mac"], brightness=95)
conn.connect()

# Push a live 16x16 procedural frame
conn.send_frame(frame_dingir(0.0))

# Switch back to the native hardware clock
conn.send_packet(cmd_clock(clock_type=0, show_time=True))
conn.close()
```

---

## 6. Building the Android App from Source (`android/`)

The Android app under `android/` is a lightweight Kotlin Classic Bluetooth SPP bridge + loopback HTTP server + `WebView` that bundles the shared `web/` UI and `assets/audio/c64_bruce_lee_sid.wav` directly into the APK.

- **GitHub Actions (automatic):** `.github/workflows/android-apk.yml` runs `gradle testDebugUnitTest assembleDebug` on every push to `main` and publishes the raw `ditoo-libre.apk` to the rolling **`latest`** GitHub Release.
- **Android Studio:** Open `android/` with JDK 17 and Android SDK 35 (`minSdk = 26`, `targetSdk = 35`), then run **Build APK(s)** or **Run** over USB.

---

## 7. Running Tests

```bash
# Python unit tests
/usr/bin/python3 -m unittest discover -s tests -v

# Android JVM protocol tests (requires JDK 17 + Gradle 8.7)
cd android && gradle testDebugUnitTest
```

---

## 8. Troubleshooting

- **`socket.AF_BLUETOOTH` missing:** You are running a custom Python (pyenv, conda, uv, or flatpak) built without BlueZ headers. Use `/usr/bin/python3` (`./bin/ditoo-libre` enforces this automatically).
- **Connection refused / timeout:** Make sure you paired **`Ditoo-audio`** (not `Ditoo-light`), the Ditoo is powered on, and no other phone/app is holding RFCOMM Channel 1.
- **Bluetooth settings flickering between `Ditoo-audio` and `Ditoo-light`:** Normal dual-mode (BR/EDR + BLE) Ditoo behavior — as long as `Ditoo-audio` is paired, `ditoo-libre` locks onto it automatically.
- **Android "App not installed" when updating:** Because CI debug builds generate a fresh debug signing key each run, uninstall the previous `ditoo-libre` build before installing a newer APK. When Google Play Protect warns *"doesn't recognize this app's developer"*, tap **More details → Install anyway** (don't tap **OK**, which cancels the install).
- **Linux `◀`/`▶`/`Lever` buttons not detected:** Add your user to the `input` group (`sudo usermod -aG input "$USER"` and re-login) and ensure the Ditoo is in Bluetooth audio mode (`./bin/ditoo-libre mode bt`).
