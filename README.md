# ditoo-libre

**Free your Divoom Ditoo & DitooPro from the proprietary phone app.**  
Control your Ditoo / DitooPro's 16×16 LED matrix, original audio-reactive music visualizers, streamed animations, clock, alarms, mood lamp, an interactive 16×16 Fireplace + procedural fire synth, and a playable 1984 C64 Bruce Lee game — **100% locally over Bluetooth on Android or Linux**, with no account and no cloud.

> 🎮 **Try it right now in your browser (no Ditoo needed):** **[dusjagr.github.io/ditoo-libre](https://dusjagr.github.io/ditoo-libre/)** *(play the 16×16 Fireplace & Farnell Fire Synth + C64 Bruce Lee online; Bluetooth streaming requires the Android APK or Linux app below).*

<p align="center">
  <img src="docs/images/web_hub_viz.png" alt="ditoo-libre Live Hub with Original Audio-Reactive Visuals" width="780">
</p>

<p align="center">
  <img src="docs/images/ditoo_rainbow_eq.jpg" alt="Center Rainbow EQ on Divoom Ditoo" width="180">
  <img src="docs/images/ditoo_funky_afro.jpg" alt="Funky Afro Visualizer on Divoom Ditoo" width="180">
  <img src="docs/images/ditoo_pixel_dancer.jpg" alt="Pixel Dancer Visualizer on Divoom Ditoo" width="180">
  <img src="docs/images/ditoo_robot_face.jpg" alt="Robot Face Visualizer on Divoom Ditoo" width="180">
</p>

---

## What Can You Do With It?

- **🎵 Original Audio-Reactive Visuals (12 built-in ROM modes):** Switch between all 12 internal audio-reactive Ditoo visualizers with matching 16×16 pixel preview cards (`Grey EQ`, `Duck Face`, `Center Rainbow EQ`, `Funky Afro`, `Matrix Rain`, `Froggy`, `Side Rainbow EQ`, `Robot Face`, `Falling Blocks`, `Pixel Dancer`, `Diamonds`, `Forest Bitch Dance`).
- **📡 Streamed Visuals (12) & Standalone Loops:** Stream our own 12 procedural 16×16 animations (`Dingir`, `Storm Dingir`, `Petri Life`, `Fire Pit`, `Plankton`, `Enki Tablet`, `Inanna Star`, `Cosmic Plasma`, `Copper Plasma`, `HAL 9000`, `Bruce Lee C64`, `C64 Starfield`) live over Bluetooth — or upload them onto the Ditoo so they keep looping even after Bluetooth disconnects.
- **🕹️ Physical Ditoo Button Control:** Use your Ditoo's **`◀` / `▶`** buttons (or keyboard arrows) to cycle visuals, and pull the **`Lever`** to flip between **Streamed Visuals** and **Original Audio-Reactive Visuals**.
- **🎛️ Clock, Mood Lamp, Scoreboard & 10-Slot Alarms:** Sync the Ditoo's hardware clock, pick clock styles & colors, control the RGB mood lamp, play all 15 built-in ambient ROM sounds, and read/edit all 10 hardware alarms.
- **🔥 Interactive 16×16 Fireplace & Fire Synth (`/fire`):** 2D convection pixel fire with stackable wood fuel, oxygen blow gusts (`☼` Sun button), **4 distinct scenes** (`🏰 RandeLab Cheminée`, `🏕️ Pazzo Füür` with custom Swiss voice reactions, `🌈 Crazy Rainbow`, and `🥣 Bitwäschi Feuerschale` with hanging bowl, rising woodsmoke, graffiti & industrial chimney), diverse modal hardwood log-toss impacts, and an 8-parameter Andy Farnell procedural noise & filter fireplace synthesizer.
- **🥋 Playable 1984 C64 Bruce Lee Game:** Fight Black Ninja & Green Yamo on the 16×16 LED matrix using your **Ditoo's physical buttons** (`◀`/`▶`, `+`/`−`, `Lever`, `☼`) or phone touchscreen, complete with 1984 C64 SID music & SFX.

---

## Android App (Easiest — 1-Tap Install)

No computer or terminal needed — the Android app runs the exact same dark graphical interface directly on your phone over Bluetooth.

<p align="center">
  <img src="docs/images/mobile_hub_viz.png" alt="ditoo-libre Android Live Hub" width="240">&nbsp;&nbsp;
  <img src="docs/images/mobile_fire.png" alt="ditoo-libre Android 16x16 Fireplace & Fire Synth" width="240">&nbsp;&nbsp;
  <img src="docs/images/mobile_bruce.png" alt="ditoo-libre Android C64 Bruce Lee Game" width="240">
</p>

### 3-Step Phone Setup
1. **Download & Install:** Open this link on your Android phone to download **`ditoo-libre.apk`** directly (no unzipping, no GitHub login):  
   👉 **[Download ditoo-libre.apk (latest)](https://github.com/dusjagr/ditoo-libre/releases/download/latest/ditoo-libre.apk)**  
   *(Allow "Install unknown apps" when asked. If Google Play Protect says it doesn't recognize the developer, tap **More details → Install anyway** — don't tap OK.)*
2. **Pair your Ditoo / DitooPro:** In Android **Settings → Bluetooth**, pair **`Ditoo-audio`** or **`DitooPro-Audio`** (on classic Ditoo, ignore `Ditoo-light`; on DitooPro, `DitooPro-Audio` / `DitooPro-Light` share the same device).
3. **Open `ditoo-libre`:** Allow Bluetooth permission when asked, pick **`Ditoo-audio`** or **`DitooPro-Audio`** at the top, and tap **Connect**.

---

## Desktop / Browser Interface Tour

| Streamed Visuals (`/`) | Controls, Clock, Mood Lamp & 10-Slot Alarms (`/controls`) |
| :---: | :---: |
| <img src="docs/images/web_hub.jpg" alt="ditoo-libre Streamed Visuals" width="440"> | <img src="docs/images/web_controls.png" alt="ditoo-libre Controls and 10-Slot Alarms" width="440"> |

### 🔥 16×16 Fireplace & Farnell Procedural Fire Synth (`/fire`)

Play it directly in your browser at **[dusjagr.github.io/ditoo-libre/fire.html](https://dusjagr.github.io/ditoo-libre/fire.html)** or stream it live to your Ditoo: toss logs (`Lever` / `Space`), blow oxygen into the coals (`☼` Sun / `B`), switch between **RandeLab Cheminée**, **Pazzo Füür**, **Crazy Rainbow**, and **Bitwäschi Feuerschale** (`◀` / `▶`), and sculpt the continuous noise + resonant filter fire synth in real time.

<p align="center">
  <img src="docs/images/web_fire.png" alt="ditoo-libre 16x16 Fireplace and Farnell Procedural Fire Synth" width="640">
</p>

---

## Use on Linux (Browser App or Terminal)

### 1. Pair `Ditoo-audio` or `DitooPro-Audio`
Pair **`Ditoo-audio`** (or **`DitooPro-Audio`**) in your Linux Bluetooth settings (ignore `Ditoo-light` on classic Ditoo). `ditoo-libre` automatically detects which device is connected and resolves the right RFCOMM SPP channel (Channel 1 on Ditoo, Channel 2 on DitooPro).

### 2. Clone & Start the Web Interface
```bash
git clone https://github.com/dusjagr/ditoo-libre.git
cd ditoo-libre
./bin/ditoo-libre studio
```
Open **`http://127.0.0.1:5004/`** in your browser:
- **`/`** — Live Hub (`Streamed Visuals` + `Original Audio-Reactive Visuals`, controlled with `◀`/`▶` & `Lever`)
- **`/controls`** — Clock, Mood Lamp, Scoreboard, Weather, 15 Ambient ROM Sounds & 10-Slot Alarms
- **`/bruce`** — Playable C64 Bruce Lee Game
- **`/fire`** — Interactive 16×16 Fireplace & Farnell Fire Synth (4 scenes)

*(Press `Ctrl+C` in the terminal to stop the local server.)*

### 3. Quick Terminal Examples
Prefer the terminal? Run `./bin/ditoo-libre` for the interactive menu, or call any command directly:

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
- **[docs/ROADMAP.md](docs/ROADMAP.md)** — Planned security hardening, signed Android Release APKs (1-tap in-place updates), and future ideas.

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
