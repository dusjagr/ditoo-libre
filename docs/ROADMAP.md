# ditoo-libre — Security Hardening & Future Roadmap

This document tracks planned security hardening, Android release signing for 1-tap updates, and future feature ideas.

---

## 1. Security Hardening (Priority Before Signed Release)

### Local HTTP Bridge (`ditoo_libre/core/hub.py` & `android/.../LocalHubServer.kt`)
- **Remove wildcard CORS (`Access-Control-Allow-Origin: *`):** Same-origin pages served from `http://127.0.0.1:<port>/` do not need CORS. Removing wildcard CORS prevents arbitrary websites open in a browser from sending commands to the Ditoo (`POST /api/cmd`, `POST /api/alarm`, `GET /api/alarms`).
- **Enforce `Origin` validation:** Reject state-changing `POST` requests (and sensitive `GET` endpoints like `/api/alarms`) when an `Origin` header is present and does not match `http://127.0.0.1:<port>` (or `http://localhost:<port>`).
- **Cap HTTP `Content-Length`:** Enforce a hard maximum request body size (`512 KB`, returning `413 Payload Too Large`) to prevent out-of-memory crashes from oversized `Content-Length` headers.
- **Bound thread pool on Android:** Replace `Executors.newCachedThreadPool()` in `LocalHubServer.kt` with a bounded pool (e.g. `Executors.newFixedThreadPool(8)`).

### Android WebView & Manifest (`MainActivity.kt` & `AndroidManifest.xml`)
- **Lock `WebView` navigation:** Override `shouldOverrideUrlLoading` so the `WebView` only loads `http://127.0.0.1:<port>/*` (ignoring or opening any external links in the system browser).
- **Disable file/content access in `WebView`:** Explicitly set `settings.allowFileAccess = false` and `settings.allowContentAccess = false`.
- **Disable cloud backup:** Set `android:allowBackup="false"` in `AndroidManifest.xml`.

---

## 2. Signed Release APK & 1-Tap In-Place Updates

Currently, GitHub Actions builds `assembleDebug` using an ephemeral random `debug.keystore` per run, which requires uninstalling the previous APK before installing a newer build.

### Planned Upgrade
1. **Generate one persistent signing keystore** locally (never committed to git; keep an encrypted offline backup):
   ```bash
   keytool -genkeypair -v -keystore ditoo-libre-release.jks -keyalg RSA -keysize 2048 -validity 10000 -alias ditoo-libre
   ```
2. **Store credentials in GitHub Repository Secrets** (`ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`) — only accessed on `push` to `main` / `workflow_dispatch`, never on `pull_request`.
3. **Configure `signingConfigs.release` in `android/app/build.gradle.kts`** with auto-incrementing `versionCode` (e.g. from `GITHUB_RUN_NUMBER`) and build **`assembleRelease`** (`debuggable = false`).
4. **Result:**
   - Android shows **"Update"** in place (no uninstalling, Bluetooth permissions stay granted).
   - Works seamlessly with **[Obtainium](https://github.com/ImranR98/Obtainium)** for automatic updates from GitHub Releases.
   - Clean path to **F-Droid** submission (100% FOSS, zero Google Play Services).

---

## 3. Future Feature Ideas

- **ESP32 Wi-Fi ↔ Bluetooth Classic Bridge & Remote Control (Outside LAN):**
  - *Hardware requirement:* Must use an **original ESP32** (`ESP-WROOM-32` / `ESP32-WROVER`, dual-mode Bluetooth Classic SPP — **not** ESP32-S3/C3/C6 which are BLE-only).
  - *Standalone `ditoo-libre` bridge firmware:* ESP32 stays paired to `Ditoo-audio` over `BluetoothSerial` (RFCOMM Ch.1) and exposes a WebSocket / HTTP bridge (`/api/frame`, `/api/cmd`, `/api/events`) over Wi-Fi so any browser (including the GitHub Pages playground) can stream directly to a Ditoo without Linux or Android Bluetooth.
  - *Safe outside-LAN access (no raw port-forwarding):* Private access via **Tailscale / WireGuard** on the LAN, or public/shared interactive mode (e.g., friends tossing logs into a real RandeLab/Bitwäschi Ditoo from the web) via an outbound **MQTTS / WSS** relay with token auth and rate-limiting.
  - *Home Assistant integration & protocol reference:* Evaluate **[d03n3rfr1tz3/hass-divoom](https://github.com/d03n3rfr1tz3/hass-divoom)** and **[d03n3rfr1tz3/esp32-divoom](https://github.com/d03n3rfr1tz3/esp32-divoom)** for ESPHome/HA proxy compatibility and extra Ditoo commands (timers, countdowns, scrolling text, screen power on/off).
- **Custom Audio-Reactive Streamed Visuals:**
  - *Linux:* Tap PipeWire/PulseAudio output monitor (`pw-record` / `parec`) directly with zero room noise to drive beat-reactive Dingir, HAL 9000 eye, Fire Pit, or custom 16-band spectrum visuals at ~8–10 FPS over RFCOMM Ch.1.
  - *Browser / Android:* Optional `Web Audio API` (`AnalyserNode`) microphone mode (requires `RECORD_AUDIO` permission on Android).
- **Battery Status Display:** Probe HFP / BlueZ (`bluetoothctl info` / `upower` on Linux; `ACTION_BATTERY_LEVEL_CHANGED` on Android) to show a live 🔋 badge when supported by the Ditoo firmware.
- **CLI Cleanup:** Add `./bin/ditoo-libre web` as an alias for `./bin/ditoo-libre studio` (reflecting the removal of the manual Pixel Studio).
