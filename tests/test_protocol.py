"""Unit tests for ditoo-libre protocol, inputs, visuals, and assets."""
import datetime
import unittest

from ditoo_libre.config import AUDIO_DIR, SPRITES_DIR, load_config
from ditoo_libre.core.inputs import RfcommButtonParser
from ditoo_libre.core.protocol import (
    build_packet,
    cmd_alarm,
    cmd_brightness,
    cmd_channel,
    cmd_clock,
    cmd_get_alarms,
    cmd_lamp,
    cmd_scoreboard,
    cmd_set_datetime,
    cmd_visualizer,
    cmd_volume,
    cmd_weather,
    encode_16x16_frame,
    encode_anim_frame_block,
    parse_alarms_response,
    parse_packets,
)
from ditoo_libre.visuals import (
    frame_c64_starfield,
    frame_dingir,
    frame_fire_pit,
    frame_hal9000,
    frame_petri_life,
    frame_plasma_palette,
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
        self.assertEqual(cmd_scoreboard(2, 5)[3:-3], bytes([0x45, 0x06, 0x00, 2, 0, 5, 0]))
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

    def test_rfcomm_button_parser(self):
        p = RfcommButtonParser()
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x09, 0x55, 12]))), [("init_vol", "12")])
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x09, 0x55, 13]))), [("vol_up", "13")])
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x09, 0x55, 11]))), [("vol_down", "11")])
        self.assertEqual(p.feed(build_packet(bytes([0x04, 0x46, 0x55, 0x01]))), [("sun", "")])

    def test_visuals_and_assets(self):
        for fn in (
            lambda: frame_dingir(0.5),
            lambda: frame_hal9000(0.5),
            lambda: frame_fire_pit(0.5),
            lambda: frame_petri_life(0.5),
            lambda: frame_c64_starfield(0.5),
            lambda: frame_plasma_palette(0.5, "plasma_cosmic"),
        ):
            self.assertEqual(len(fn()), 256)
        cfg = load_config()
        self.assertIn("mac", cfg)
        self.assertTrue((SPRITES_DIR / "c64_bruce_punch.gif").exists())
        self.assertTrue((AUDIO_DIR / "c64_bruce_lee_sid.wav").exists())


if __name__ == "__main__":
    unittest.main()
