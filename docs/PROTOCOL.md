# Divoom Ditoo & DitooPro RFCOMM SPP Protocol Reference

`ditoo-libre` communicates with the Divoom **Ditoo** and **DitooPro** over classic Bluetooth **RFCOMM Serial Port Profile (`0x1101`)**, auto-resolving the SPP channel via `sdptool search --bdaddr <MAC> SP` (avoiding HFP and the `Ditoo-light` BLE-only beacon; note that on DitooPro, `DitooPro-Audio` and `DitooPro-Light` share one dual-mode MAC).

> **Requirement:** Linux system Python (`/usr/bin/python3`) compiled with `socket.AF_BLUETOOTH` and `socket.BTPROTO_RFCOMM`.

## Packet Framing

Every command and response packet uses the following wire format:

```
0x01  <len_lo>  <len_hi>  <payload...>  <crc_lo>  <crc_hi>  0x02
```

- **Start byte:** `0x01`
- **Length (`uint16_le`):** `len(payload) + 2` (includes the 2-byte checksum)
- **Checksum (`uint16_le`):** `sum(len_lo, len_hi, *payload) & 0xFFFF`
- **End byte:** `0x02`

Implemented in `ditoo_libre/core/protocol.py` (`build_packet`, `parse_packets`).

## Command Opcodes

| Opcode | Helper | Description |
| :--- | :--- | :--- |
| `0x05 <mode>` | `cmd_channel` | Switch audio source: `0x00` Bluetooth, `0x03` MicroSD/TF, `0x05` SD alt |
| `0x08 <vol>` | `cmd_volume` | Set speaker volume (`0..16`) |
| `0x18 ...` | `cmd_set_datetime` | Sync internal RTC: `yy_lo, yy_hi, month, day, hour, minute, second, 0x00` |
| `0x23 <mode>` | `cmd_keyboard` | Cycle/toggle mechanical keyboard LED backlight (`0=prev`, `1=next`, `2=toggle`) |
| `0x40 ...` | `cmd_sleep_sound` | Start/stop built-in sleep/ROM ambient sound (`minutes, tone, enabled, 0, 0, volume`) |
| `0x42` | `cmd_get_alarms` | Query all 10 hardware alarm slots (`04 42 55` + 10 × 10-byte records) |
| `0x43 ...` | `cmd_alarm` | Configure alarm slot `0..9` (`slot, enabled, hour, minute, week_bits, mode, tone, 0, 0, vol`) |
| `0x44 ...` | `encode_16x16_frame` | Push a single live 16×16 RGB frame (palette-indexed, LSB-packed) |
| `0x45 0x00 ...` | `cmd_clock` | Switch to native Clock view (`clock_type, show_time, show_weather, show_temp, show_calendar, r, g, b`) |
| `0x45 0x01 ...` | `cmd_lamp` | Switch to native RGB Mood Lamp (`r, g, b, brightness, lamp_type, power, 0, 0, 0`) |
| `0x45 0x03 <id>` | `cmd_vj_effect` | Timebox-Evo VJ Effects (ignored on Ditoo firmware) |
| `0x45 0x04 <id>` | `cmd_visualizer` / `cmd_visualizer_ext` | Switch to audio-reactive Music Visualizer (`0..11` built-in, `12..27` custom `0xB7` slots `1..16`) |
| `0x45 0x06 0x00 ...` | `cmd_scoreboard` | Display Red vs Blue Scoreboard on classic Ditoo (`red:u16_le`, `blue:u16_le`, `0..999`) |
| `0x49 <total:u16> <idx:u8> ...` | `build_anim_chunks` | Upload multi-frame standalone looping animation in 200-byte chunks |
| `0x5F <temp:i8> <type>` | `cmd_weather` | Push temperature (°C, signed byte) and weather icon code |
| `0x72 0x01 0x01 ...` | `cmd_scoreboard_tool` | Display Red vs Blue Scoreboard on DitooPro (`red:u16_le`, `blue:u16_le`, `0..999`) |
| `0x74 <level>` | `cmd_brightness` | Set LED matrix brightness (`0..100`) |
| `0xB7 <slot> <total:u16> <idx:u8> ...` | `build_sound_reactive_chunks` | Upload 16-frame standalone sound-reactive visualizer (`slot=1..16`, activated via `0x45 0x04 (11 + slot)`, i.e. `#12..#27`) |

## Hardware Input Events

Physical button presses on the Ditoo arrive in two ways on Linux:

1. **AVRCP `/dev/input/event*`** (requires user in `input` group): `◀` (Previous), `▶` (Next), and `Lever` (Play/Pause).
2. **RFCOMM Channel 1 notifications** (parsed by `parse_rfcomm_button_events`): `+` (Vol+), `−` (Vol−), and `☼` (Brightness/Sun button).

## Acknowledgements & Empirical Notes

- **Community Protocol Reference:** The core Divoom SPP packet framing (`0x01..0x02`), LSB palette-packed 16×16 frame/animation encoding (`0x44` / `0x49`), and shared Timebox-Evo / Ditoo display opcodes (`0x18`, `0x45`, `0x5F`, `0x74`) build on the community documentation in [RomRider/node-divoom-timebox-evo/PROTOCOL.md](https://github.com/RomRider/node-divoom-timebox-evo/blob/master/PROTOCOL.md).
- **Ditoo & DitooPro Empirical Findings (SGMK / Hackteria Lab):**
  - **RFCOMM Channel Mapping:** Original `Ditoo-audio` exposes SPP (`0x1101`) on **Channel 1** and HFP on Channel 3, whereas `DitooPro-Audio` (MVSilicon BT 5.0) swaps them — HFP is on Channel 1 and SPP (`0x1101`) is on **Channel 2**. `ditoo-libre` resolves the SPP channel automatically via `sdptool search --bdaddr <mac> SP` (override with `--channel`).
  - **Post-Connect Settle Delay:** `DitooPro-Audio` drops frames sent immediately after `connect()`. Waiting ~`0.55s` after opening the RFCOMM socket before sending the first command (`0x74` / `0x46` / `0x44`) makes all unescaped `0x01..0x02` frames work reliably. Also, DitooPro answers `0x74` (brightness) with an initial `04 46 55 ...` status packet, which `DitooConnection` drains before listening for button notifications.
  - **Dual-Mode Classic vs. BLE Pairing (Linux):** If GNOME/BlueZ initially connects `DitooPro-Audio` over BLE (`< LE`) only, A2DP Audio, AVRCP, and SPP won't behave normally until Classic BR/EDR (`< ACL`) attaches via BlueZ `ConnectProfile("0000110b-0000-1000-8000-00805f9b34fb")`.
  - `0x42` returns `04 42 55` followed by ten 10-byte alarm slot records; all 15 built-in ROM tones (`1..15`) were empirically auditioned and catalogued in `ditoo_libre/modes/explorer.py`.
  - `0x45 0x03` (Timebox-Evo VJ Effects) is ignored on Ditoo firmware, whereas `0x45 0x04 <id>` (Audio-Reactive Music Visualizers) maps empirically to: `0` Grey EQ, `1` Duck Face, `2` Center Rainbow EQ, `3` Funky Afro, `4` Matrix Rain, `5` Froggy, `6` Side Rainbow EQ, `7` Robot Face, `8` Falling Blocks, `9` Pixel Dancer, `10` Diamonds, `11` Forest Bitch Dance, plus **16 custom `0xB7` flash slots** `1..16` mapped to visualizer IDs **`12..27` (`0x0C..0x1B`, formula `viz_id = 11 + slot`)**. Unpopulated custom slots reject `0x45 0x04 <id>` and clamp back to `0` until written via `0xB7 <slot>`; `slot=17` (`#28`) is rejected (`0x46` reports `0`).
  - **Custom Sound-Reactive Upload (`0xB7`):** Decoded via Android HCI snoop capture and probed empirically on DitooPro — uploads 16 standard `0xAA` frame blocks in 200-byte chunks (`0xB7 <slot:1..16> <total:u16> <idx:u8> <data>`), then activates via `0x45 0x04 <11+slot> 00 ...`.
  - **Periodic Heartbeat (`0xF7`):** DitooPro emits periodic unsolicited `04 f7 55 ...` status packets on RFCOMM Ch. 2; these are ignored by `RfcommButtonParser`.
  - Physical button presses are split across Linux AVRCP (`/dev/input/event*` for `◀`, `▶`, `Lever`) and unsolicited RFCOMM SPP frames (`+`, `−`, `☼`).
