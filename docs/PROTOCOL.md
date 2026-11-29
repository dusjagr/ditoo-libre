# Divoom Ditoo RFCOMM Channel 1 Protocol Reference

`ditoo-libre` communicates with the Divoom Ditoo over classic Bluetooth **RFCOMM Channel 1** (`Serial Port 1`), avoiding the HFP channel (Channel 3) and the `Ditoo-light` BLE beacon.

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
| `0x40 ...` | `cmd_sleep_sound` | Start/stop built-in sleep/ROM ambient sound (`minutes, tone, enabled, 0, 0, volume`) |
| `0x42` | `cmd_get_alarms` | Query all 10 hardware alarm slots (`04 42 55` + 10 × 10-byte records) |
| `0x43 ...` | `cmd_alarm` | Configure alarm slot `0..9` (`slot, enabled, hour, minute, week_bits, mode, tone, 0, 0, vol`) |
| `0x44 ...` | `encode_16x16_frame` | Push a single live 16×16 RGB frame (palette-indexed, LSB-packed) |
| `0x45 0x00 ...` | `cmd_clock` | Switch to native Clock view (`clock_type, show_time, show_weather, show_temp, show_calendar, r, g, b`) |
| `0x45 0x01 ...` | `cmd_lamp` | Switch to native RGB Mood Lamp (`r, g, b, brightness, lamp_type, power, 0, 0, 0`) |
| `0x45 0x03 <id>` | `cmd_vj_effect` | Timebox-Evo VJ Effects (ignored on Ditoo firmware) |
| `0x45 0x04 <id>` | `cmd_visualizer` | Switch to audio-reactive Music Visualizer |
| `0x45 0x06 0x00 ...` | `cmd_scoreboard` | Display Red vs Blue Scoreboard (`red:u16_le`, `blue:u16_le`, `0..999`) |
| `0x49 <total:u16> <idx:u8> ...` | `build_anim_chunks` | Upload multi-frame standalone looping animation in 200-byte chunks |
| `0x5F <temp:i8> <type>` | `cmd_weather` | Push temperature (°C, signed byte) and weather icon code |
| `0x74 <level>` | `cmd_brightness` | Set LED matrix brightness (`0..100`) |

## Hardware Input Events

Physical button presses on the Ditoo arrive in two ways on Linux:

1. **AVRCP `/dev/input/event*`** (requires user in `input` group): `◀` (Previous), `▶` (Next), and `Lever` (Play/Pause).
2. **RFCOMM Channel 1 notifications** (parsed by `parse_rfcomm_button_events`): `+` (Vol+), `−` (Vol−), and `☼` (Brightness/Sun button).

## Acknowledgements & Empirical Notes

- **Community Protocol Reference:** The core Divoom SPP packet framing (`0x01..0x02`), LSB palette-packed 16×16 frame/animation encoding (`0x44` / `0x49`), and shared Timebox-Evo / Ditoo display opcodes (`0x18`, `0x45`, `0x5F`, `0x74`) build on the community documentation in [RomRider/node-divoom-timebox-evo/PROTOCOL.md](https://github.com/RomRider/node-divoom-timebox-evo/blob/master/PROTOCOL.md).
- **Ditoo-Specific Empirical Findings (SGMK / Hackteria Lab):**
  - Classic Bluetooth `Ditoo-audio` exposes RFCOMM **Channel 1** (`Serial Port 1`) for the binary protocol; `Ditoo-light` is a separate BLE beacon and Channel 3 is HFP audio.
  - `0x42` returns `04 42 55` followed by ten 10-byte alarm slot records; all 15 built-in ROM tones (`1..15`) were empirically auditioned and catalogued in `ditoo_libre/modes/explorer.py`.
  - `0x45 0x03` (Timebox-Evo VJ Effects) is ignored on Ditoo firmware, whereas `0x45 0x04 <id>` (Audio-Reactive Music Visualizers) maps empirically to: `0` Grey EQ, `1` Duck Face, `2` Center Rainbow EQ, `3` Funky Afro, `4` Matrix Rain, `5` Froggy, `6` Side Rainbow EQ, `7` Robot Face, `8` Falling Blocks, `9` Pixel Dancer, `10` Diamonds, `11` Forest Bitch Dance.
  - Physical button presses are split across Linux AVRCP (`/dev/input/event*` for `◀`, `▶`, `Lever`) and unsolicited RFCOMM Ch.1 frames (`+`, `−`, `☼`).
