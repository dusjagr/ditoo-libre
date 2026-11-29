# ditoo-libre

**Free your Divoom Ditoo from the proprietary phone app.**  
Control your Ditoo's 16×16 LED matrix, music visualizers, clock, alarms, mood lamp, pixel art studio, and a playable 1984 C64 Bruce Lee game — **100% locally over Bluetooth on Android or Linux**, with no account and no cloud.

<p align="center">
  <img src="docs/images/web_hub.jpg" alt="ditoo-libre Web Hub" width="760">
</p>

<p align="center">
  <img src="docs/images/ditoo_rainbow_eq.jpg" alt="Center Rainbow EQ on Divoom Ditoo" width="180">
  <img src="docs/images/ditoo_funky_afro.jpg" alt="Funky Afro Visualizer on Divoom Ditoo" width="180">
  <img src="docs/images/ditoo_pixel_dancer.jpg" alt="Pixel Dancer Visualizer on Divoom Ditoo" width="180">
  <img src="docs/images/ditoo_robot_face.jpg" alt="Robot Face Visualizer on Divoom Ditoo" width="180">
</p>

---

## What Can You Do With It?

- **📡 Live Visuals & Standalone Loops:** Stream 12 built-in 16×16 animations (`Dingir`, `Cosmic Plasma`, `Petri Life`, `Fire Pit`, `HAL 9000`, `Bruce Lee C64`, `C64 Starfield`, and more) — or upload them so they keep looping on the Ditoo even after Bluetooth disconnects.
- **🎵 12 Audio-Reactive Music Visualizers:** Switch between all 12 built-in Ditoo visualizers with matching 16×16 pixel preview cards (`Grey EQ`, `Duck Face`, `Center Rainbow EQ`, `Funky Afro`, `Matrix Rain`, `Froggy`, `Side Rainbow EQ`, `Robot Face`, `Falling Blocks`, `Pixel Dancer`, `Diamonds`, `Forest Bitch Dance`).
- **🎛️ Clock, Mood Lamp, Scoreboard & 10-Slot Alarms:** Sync your Ditoo's clock, pick clock styles & colors, control the RGB mood lamp, play all 15 built-in ambient ROM sounds, and read/edit all 10 hardware alarms.
- **🎨 16×16 Pixel & Animation Studio:** Paint pixel art live onto your Ditoo with your finger or mouse, build multi-frame animations, and upload them directly to the Ditoo.
- **🥋 Playable 1984 C64 Bruce Lee Game:** Fight Black Ninja & Green Yamo on the 16×16 LED matrix using your **Ditoo's physical buttons** (`◀`/`▶`, `+`/`−`, `Lever`, `☼`) or phone touchscreen, complete with 1984 C64 SID music & SFX.

---

## Interface Tour

| Controls, 12 Music Visualizers & 10-Slot Alarms (`/controls`) | 16×16 Pixel & Animation Studio (`/studio`) |
| :---: | :---: |
| <img src="docs/images/web_controls.png" alt="ditoo-libre Controls, Music Visualizers and Alarms" width="440"> | <img src="docs/images/web_studio.png" alt="ditoo-libre 16x16 Pixel and Animation Studio" width="440"> |

<p align="center">
  <strong>Playable 16×16 C64 Bruce Lee (<code>/bruce</code>)</strong><br>
  <img src="docs/images/web_bruce.png" alt="ditoo-libre Playable 16x16 C64 Bruce Lee Game" width="520">
</p>

---

## Option 1: Use on Android (Easiest — 1-Tap Install)

No computer or terminal needed — the Android app gives you the full graphical interface directly on your phone over Bluetooth.

1. **Download & Install:** Open this link on your Android phone to download **`ditoo-libre.apk`** directly (no unzipping, no GitHub login):  
   👉 **[Download ditoo-libre.apk (latest)](https://github.com/dusjagr/ditoo-libre/releases/download/latest/ditoo-libre.apk)**  
   *(If Android asks to allow "Install unknown apps", turn it on. If Google Play Protect says it doesn't recognize the developer, tap **More details → Install anyway** — don't tap OK.)*
2. **Pair your Ditoo:** In Android **Settings → Bluetooth**, pair **`Ditoo-audio`** (ignore `Ditoo-light`, which is only a BLE beacon).
3. **Open `ditoo-libre`:** Allow Bluetooth permission when asked, pick **`Ditoo-audio`** at the top, and tap **Connect**.

---

## Option 2: Use on Linux (Browser App or Terminal)

### 1. Pair `Ditoo-audio`
Pair **`Ditoo-audio`** in your Linux Bluetooth settings (ignore `Ditoo-light`).

### 2. Clone & Start the Web Interface
```bash
git clone https://github.com/dusjagr/ditoo-libre.git
cd ditoo-libre
./bin/ditoo-libre studio
```
Open **`http://127.0.0.1:5004/`** in your browser to use:
- **`/`** — Live Hub & Visual Presets
- **`/controls`** — Clock, Mood Lamp, 12 Music Visualizers, Ambient Sounds & 10-Slot Alarms
- **`/bruce`** — Playable C64 Bruce Lee Game
- **`/studio`** — 16×16 Pixel & Animation Studio

*(Press `Ctrl+C` in the terminal to stop the local server.)*

### 3. Quick Terminal Examples
Prefer the terminal? Run `./bin/ditoo-libre` for the interactive menu, or try any command directly:

```bash
./bin/ditoo-libre bruce                         # Play C64 Bruce Lee with Ditoo's physical buttons
./bin/ditoo-libre clock                         # Sync Ditoo clock to your computer's time
./bin/ditoo-libre alarm 07:30 --slot 0          # Set a daily 07:30 hardware alarm
./bin/ditoo-libre upload --preset bruce-fight   # Upload a standalone looping animation
./bin/ditoo-libre mode sd                       # Switch Ditoo audio to MicroSD (or 'bt')
./bin/ditoo-libre doctor                        # Check Bluetooth, Python & audio setup
```

---

## Documentation for Developers & Hackers

- **[docs/TECHNICAL.md](docs/TECHNICAL.md)** — Linux OS dependencies (Debian/Ubuntu, Arch, Fedora), `bluetoothctl` & AVRCP permissions, `config.json`, full CLI reference, Python library API, building the Android APK from source, and troubleshooting.
- **[docs/PROTOCOL.md](docs/PROTOCOL.md)** — Divoom Ditoo RFCOMM Channel 1 binary framing (`0x01..0x02`), command opcodes, and empirical hardware findings.

---

## How It Was Built & Acknowledgements

`ditoo-libre` was built during a multi-day hardware-hacking sprint at **SGMK / Hackteria Lab** — spinning a local wireless AI walkie-talkie experiment into a clean, open-source Linux & Android controller for the Divoom Ditoo.

- **[RomRider/node-divoom-timebox-evo (`PROTOCOL.md`)](https://github.com/RomRider/node-divoom-timebox-evo/blob/master/PROTOCOL.md)** and the Divoom reverse-engineering community — foundational spec for the `0x01..0x02` Bluetooth SPP framing, LSB palette-packed 16×16 encoding (`0x44` / `0x49`), and shared display commands.
- **Empirical Ditoo Hardware Probing (SGMK / Hackteria Lab)** — decoded the `0x42` 10-slot alarm response, empirically auditioned & named all 15 built-in ROM ringtones, catalogued & illustrated all 12 audio-reactive Music Visualizers (`0x45 0x04`), and mapped Ditoo's split AVRCP + RFCOMM physical button controls.
- **1984 Commodore 64 *Bruce Lee* Tribute** — inspired by the classic Datasoft game (Ron J. Fortier; C64 SID music by John A. Fitzpatrick), with authentic 16×16 C64 sprite animations and synthesized SID audio.

## License

MIT — see [LICENSE](LICENSE).

---

<p align="center">
  <a href="https://dusseiller.ch/">
    <img src="assets/sprites/c64_bruce_kick.gif" alt="Bruce Lee C64" height="48">
  </a><br>
  <sub>Built at SGMK / Hackteria Lab · <a href="https://dusseiller.ch/">dusseiller.ch</a></sub>
</p>
