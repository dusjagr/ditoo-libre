"""Unit tests for ditoo-libre protocol, inputs, visuals, and assets."""
import datetime
from pathlib import Path
import struct
import tempfile
import threading
import unittest

from ditoo_libre.config import (
    AUDIO_DIR,
    SPRITES_DIR,
    load_config,
    load_custom_viz_slots,
    parse_ditoo_mac_from_lines,
    save_custom_viz_slot,
)
from ditoo_libre.core.audio_meter import compute_pcm_levels
from ditoo_libre.core.inputs import AvrcpWatcher, RfcommButtonParser
from ditoo_libre.modes.explorer import build_visualizer_cycle_list, cmd_visualizer_for_id
from ditoo_libre.core.protocol import (
    build_packet,
    build_sound_reactive_chunks,
    cmd_alarm,
    cmd_brightness,
    cmd_channel,
    cmd_clock,
    cmd_get_alarms,
    cmd_keyboard,
    cmd_lamp,
    cmd_scoreboard,
    cmd_scoreboard_tool,
    cmd_set_datetime,
    cmd_visualizer,
    cmd_visualizer_ext,
    cmd_volume,
    cmd_weather,
    encode_16x16_frame,
    encode_anim_frame_block,
    parse_alarms_response,
    parse_bluez_sink_from_pactl,
    parse_packets,
    parse_sdptool_channel,
)
from ditoo_libre.modes.uploader import (
    SOUND_REACTIVE_PRESETS,
    build_kitt_reactive_frames,
    build_preset_frames,
    build_sound_reactive_test_frames,
)
from ditoo_libre.visuals import (
    frame_acid_mandala,
    frame_bass_woofer,
    frame_biolab_cell,
    frame_c64_starfield,
    frame_dingir,
    frame_fire_pit,
    frame_glitch_skull,
    frame_hal9000,
    frame_hal_eye,
    frame_hypno_tunnel,
    frame_kawaii_slugs,
    frame_kitt,
    frame_oscilloscope,
    frame_outrun_sun,
    frame_petri_life,
    frame_plasma_palette,
    frame_rave_laser,
    frame_tape_vu,
)


class TestDitooLibre(unittest.TestCase):
    def test_packet_roundtrip_and_crc(self):
        pkt = build_packet(bytes([0x74, 95]))
        self.assertEqual(pkt[0], 0x01)
        self.assertEqual(pkt[-1], 0x02)
        buf = bytearray(pkt)
        parsed = parse_packets(buf)
        self.assertEqual(parsed, [pkt])
        self.assertEqual(len(buf), 0)

    def test_commands_and_alarms(self):
        self.assertEqual(cmd_brightness(95)[3:-3], bytes([0x74, 95]))
        self.assertEqual(cmd_volume(12)[3:-3], bytes([0x08, 12]))
        self.assertEqual(cmd_channel("bt")[3:-3], bytes([0x05, 0x00]))
        self.assertEqual(cmd_clock(0)[3:-3], bytes([0x45, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 255, 255, 255]))
        self.assertEqual(cmd_lamp((255, 175, 70), 90, 0)[3:-3], bytes([0x45, 0x01, 255, 175, 70, 90, 0, 1, 0, 0, 0]))
        self.assertEqual(cmd_visualizer(3)[3:-3], bytes([0x45, 0x04, 3]))
        self.assertEqual(cmd_visualizer_ext(13)[3:-3], bytes([0x45, 0x04, 13, 0, 0, 0, 0, 0, 0, 0, 0]))
        self.assertEqual(cmd_scoreboard(2, 5)[3:-3], bytes([0x45, 0x06, 0x00, 2, 0, 5, 0]))
        self.assertEqual(cmd_scoreboard_tool(12, 34)[3:-3], bytes([0x72, 0x01, 0x01, 12, 0, 34, 0]))
        self.assertEqual(cmd_keyboard("prev")[3:-3], bytes([0x23, 0x00]))
        self.assertEqual(cmd_keyboard("next")[3:-3], bytes([0x23, 0x01]))
        self.assertEqual(cmd_keyboard("toggle")[3:-3], bytes([0x23, 0x02]))
        self.assertEqual(cmd_weather(22, 1)[3:-3], bytes([0x5F, 22, 1]))
        self.assertEqual(cmd_get_alarms()[3:-3], bytes([0x42]))

        dt = datetime.datetime(2026, 11, 29, 17, 30, 0)
        self.assertEqual(cmd_set_datetime(dt)[3:-3], bytes([0x18, 26, 20, 11, 29, 17, 30, 0, 0]))

        al = cmd_alarm(7, 30, enabled=True, slot=0, week_bits=0x7F, mode=2, tone=1, volume=80)
        self.assertEqual(al[3:-3], bytes([0x43, 0, 1, 7, 30, 0x7F, 2, 1, 0, 0, 80]))

        fake_rx = build_packet(bytes([0x04, 0x42, 0x55]) + bytes([0, 1, 7, 30, 0x7F, 2, 1, 80, 0, 0]))
        slots = parse_alarms_response(fake_rx)
        self.assertEqual(len(slots), 1)
        self.assertEqual((slots[0]["slot"], slots[0]["hour"], slots[0]["minute"], slots[0]["tone"]), (0, 7, 30, 1))

    def test_encode_frames_and_anim(self):
        px = [(255, 0, 0)] * 256
        pkt = encode_16x16_frame(px)
        self.assertEqual(pkt[0], 0x01)
        self.assertEqual(pkt[-1], 0x02)
        blk = encode_anim_frame_block(px, 120)
        self.assertGreater(len(blk), 10)

        reactive = build_sound_reactive_test_frames()
        self.assertEqual(len(reactive), 16)
        self.assertTrue(all(len(f[0]) == 256 for f in reactive))
        total_len, pkts = build_sound_reactive_chunks(reactive, slot=2)
        self.assertGreater(total_len, 200)
        self.assertGreater(len(pkts), 1)
        reassembled = bytearray()
        for idx, pkt in enumerate(pkts):
            payload = pkt[3:-3]
            self.assertEqual(payload[0], 0xB7)
            self.assertEqual(payload[1], 0x02)
            self.assertEqual(payload[4], idx)
            reassembled.extend(payload[5:])
        self.assertEqual(len(reassembled), total_len)

    def test_rfcomm_button_parser(self):
        p = RfcommButtonParser()
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x09, 0x55, 12]))), [("init_vol", "12")])
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x09, 0x55, 13]))), [("vol_up", "13")])
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x09, 0x55, 11]))), [("vol_down", "11")])
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x46, 0x55, 0x01]))), [("sun", "")])
        watcher = AvrcpWatcher("AA:BB:CC:DD:EE:02", lambda _a: None, threading.Event(), on_raw_key=lambda _c, _v: None)
        self.assertIsNotNone(watcher.on_raw_key)

    def test_visuals_and_assets(self):
        for fn in (
            lambda: frame_dingir(0.5),
            lambda: frame_hal9000(0.5),
            lambda: frame_fire_pit(0.5),
            lambda: frame_petri_life(0.5),
            lambda: frame_c64_starfield(0.5),
            lambda: frame_plasma_palette(0.5, "plasma_cosmic"),
            lambda: frame_kawaii_slugs(0.0),
            lambda: frame_kawaii_slugs(0.8),
            lambda: frame_kawaii_slugs(2.2),
            lambda: frame_kawaii_slugs(3.8),
        ):
            px = fn()
            self.assertEqual(len(px), 256)
            self.assertTrue(all(0 <= c <= 255 for rgb in px for c in rgb))

        slug_frames = build_preset_frames("kawaii-slugs")
        self.assertEqual(len(slug_frames), 24)
        total_slug_bytes = 0
        for px, dur in slug_frames:
            self.assertEqual(len(px), 256)
            self.assertGreaterEqual(dur, 80)
            total_slug_bytes += len(encode_anim_frame_block(px, dur))
        self.assertLess(total_slug_bytes, 51200)
        cfg = load_config()
        self.assertIn("mac", cfg)
        self.assertIn("channel", cfg)
        self.assertTrue((SPRITES_DIR / "c64_bruce_punch.gif").exists())
        self.assertTrue((AUDIO_DIR / "c64_bruce_lee_sid.wav").exists())
        vj_html = Path(__file__).resolve().parent.parent / "web" / "vj.html"
        self.assertTrue(vj_html.is_file())
        vj_src = vj_html.read_text(encoding="utf-8")
        for eng in ("ikeda_data", "ikeda_matrix", "paik_crt", "vasulka_lissajous", "game_of_rave", "fft_city", "cyber_tunnel", "ferro_blob"):
            self.assertIn(eng, vj_src)

    def test_ditoo_pro_discovery_and_sdp_parsing(self):
        lines = [
            "Device 11:22:33:44:55:66 Ditoo-light",
            "Device AA:BB:CC:DD:EE:02 DitooPro-Audio",
        ]
        self.assertEqual(parse_ditoo_mac_from_lines(lines), "AA:BB:CC:DD:EE:02")
        self.assertEqual(
            parse_ditoo_mac_from_lines(["Device AA:BB:CC:DD:EE:02 DitooPro-Light"]),
            "AA:BB:CC:DD:EE:02",
        )
        self.assertEqual(
            parse_ditoo_mac_from_lines(["Device AA:BB:CC:DD:EE:01 Ditoo-audio"]),
            "AA:BB:CC:DD:EE:01",
        )
        sdp_out = """
Searching for SP on AA:BB:CC:DD:EE:02 ...
Service Name: Serial Port
Service Class ID List:
  "Serial Port" (0x1101)
Protocol Descriptor List:
  "L2CAP" (0x0100)
  "RFCOMM" (0x0003)
    Channel: 2
"""
        self.assertEqual(parse_sdptool_channel(sdp_out), 2)
        self.assertIsNone(parse_sdptool_channel("No service found"))

        pactl_out = (
            "71058\talsa_output.pci-0000_00_1f.3.analog-stereo\tPipeWire\ts24le 2ch 48000Hz\tIDLE\n"
            "72603\tbluez_output.AA_BB_CC_DD_EE_02.1\tPipeWire\ts16le 2ch 48000Hz\tRUNNING\n"
        )
        self.assertEqual(
            parse_bluez_sink_from_pactl(pactl_out, "aa:bb:cc:dd:ee:02"),
            "bluez_output.AA_BB_CC_DD_EE_02.1",
        )
        self.assertEqual(parse_bluez_sink_from_pactl(pactl_out, "AA:BB:CC:DD:EE:01"), "")
        try:
            import dbus  # type: ignore

            self.assertTrue(bool(dbus.Boolean(1)))
            self.assertFalse(bool(dbus.Boolean(0)))
        except ImportError:
            pass

    def test_kitt_voice_box_and_audio_meter(self):
        for mode in ("normal", "auto", "pursuit", "dynamic"):
            for lvl in (0.0, 0.5, 1.0):
                px = frame_kitt(0.25, level=lvl, left=lvl, right=lvl, cruise_mode=mode)
                self.assertEqual(len(px), 256)
                self.assertTrue(all(0 <= c <= 255 for rgb in px for c in rgb))

        # Dynamic mode: green lens at low level, red pursuit lens at peak
        low_px = frame_kitt(0.0, level=0.1, cruise_mode="dynamic")
        high_px = frame_kitt(0.0, level=0.95, cruise_mode="dynamic")
        lens_low = low_px[12 * 16 + 7]
        lens_high = high_px[12 * 16 + 7]
        self.assertGreater(lens_low[1], lens_low[0])    # green > red in NORMAL CRUISE
        self.assertGreater(lens_high[0], lens_high[1])  # red > green in PURSUIT

        kitt_frames = build_kitt_reactive_frames()
        self.assertEqual(len(kitt_frames), 16)
        self.assertTrue(all(len(f[0]) == 256 and f[1] == 500 for f in kitt_frames))
        # Balanced curve: f0 = green NORMAL, f1 gentle (<= 3 lit rows), f7 = amber AUTO, f12 = red PURSUIT
        f0_lens = kitt_frames[0][0][12 * 16 + 7]
        f7_lens = kitt_frames[7][0][12 * 16 + 7]
        f12_lens = kitt_frames[12][0][12 * 16 + 7]
        self.assertGreater(f0_lens[1], f0_lens[0])
        f1_center_rows = sum(1 for y in range(11) if kitt_frames[1][0][y * 16 + 7][0] > 120)
        self.assertLessEqual(f1_center_rows, 3)
        self.assertGreater(f7_lens[0], 180)
        self.assertGreater(f7_lens[1], 120)
        self.assertLess(f7_lens[2], 60)
        self.assertGreater(f12_lens[0], 180)
        self.assertLess(f12_lens[1], 60)
        lit_left_flank = sum(1 for y in range(11) if kitt_frames[12][0][y * 16 + 5][0] > 120)
        lit_right_flank = sum(1 for y in range(11) if kitt_frames[12][0][y * 16 + 10][0] > 120)
        self.assertGreaterEqual(lit_left_flank, 7)
        self.assertGreaterEqual(lit_right_flank, 7)

        with tempfile.TemporaryDirectory() as tmpd:
            state_path = Path(tmpd) / "custom_viz_slots.json"
            self.assertEqual(load_custom_viz_slots(state_path), {})
            save_custom_viz_slot(13, 2, "K.I.T.T.", kitt_frames[10][0], path=state_path)
            loaded = load_custom_viz_slots(state_path)
            self.assertIn(13, loaded)
            self.assertEqual(loaded[13]["slot"], 2)
            self.assertEqual(loaded[13]["label"], "K.I.T.T.")
            self.assertEqual(len(loaded[13]["pixels"]), 256)

        for slot_idx in (1, 3):
            _, s_pkts = build_sound_reactive_chunks(kitt_frames, slot=slot_idx)
            self.assertEqual(s_pkts[0][3:-3][1], slot_idx)

        for fn in (
            frame_oscilloscope, frame_hal_eye, frame_biolab_cell, frame_tape_vu, frame_outrun_sun,
            frame_rave_laser, frame_acid_mandala, frame_glitch_skull, frame_bass_woofer, frame_hypno_tunnel,
        ):
            for lvl in (None, 0.0, 0.5, 1.0):
                px = fn(0.25, level=lvl)
                self.assertEqual(len(px), 256)
                self.assertTrue(all(0 <= c <= 255 for rgb in px for c in rgb))

        for preset_name in SOUND_REACTIVE_PRESETS:
            pframes = build_preset_frames(preset_name)
            self.assertEqual(len(pframes), 16)
            self.assertTrue(all(len(f[0]) == 256 and f[1] == 500 for f in pframes))
            total_len, pkts = build_sound_reactive_chunks(pframes, slot=3)
            self.assertGreater(total_len, 100)
            self.assertEqual(pkts[0][3:-3][1], 3)

        silence = b"\x00" * 640
        self.assertEqual(compute_pcm_levels(silence), (0.0, 0.0, 0.0))
        loud_samples = [12000 if (i % 2 == 0) else -12000 for i in range(320)]
        loud_pcm = struct.pack(f"<{len(loud_samples)}h", *loud_samples)
        c, l, r = compute_pcm_levels(loud_pcm, gain=1.2)
        self.assertGreater(c, 0.5)
        self.assertGreater(l, 0.5)
        self.assertGreater(r, 0.5)

    def test_explorer_visualizer_cycle(self):
        default_cycle = build_visualizer_cycle_list({})
        self.assertEqual(len(default_cycle), 24)
        self.assertEqual([vid for vid, _ in default_cycle], list(range(24)))
        self.assertIn("Op-Art Tunnel (0xB7)", default_cycle[-1][1])

        custom_cycle = build_visualizer_cycle_list({
            13: {"label": "K.I.T.T."},
            24: {"label": "Test Slot"},
        })
        self.assertEqual([vid for vid, _ in custom_cycle], list(range(25)))
        self.assertEqual(dict(custom_cycle)[13], "K.I.T.T. (0xB7)")
        self.assertEqual(dict(custom_cycle)[24], "Test Slot (0xB7)")
        self.assertEqual(cmd_visualizer_for_id(3), cmd_visualizer(3))
        self.assertEqual(cmd_visualizer_for_id(14), cmd_visualizer_ext(14))


if __name__ == "__main__":
    unittest.main()
