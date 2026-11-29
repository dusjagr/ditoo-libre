"""Divoom Ditoo Bluetooth Classic RFCOMM Channel 1 binary protocol."""
from __future__ import annotations

import datetime
import math
import select
import socket
import struct
import subprocess
import threading
import time
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

Pixel = Tuple[int, int, int]

MODE_BYTES = {
    "bt": 0x00,
    "aux": 0x01,
    "fm": 0x02,
    "sd": 0x03,
    "tf": 0x03,
    "sd5": 0x05,
}


def build_packet(payload: bytes) -> bytes:
    """Wrap payload in Divoom Timebox-Evo / Ditoo 0x01..0x02 packet framing."""
    length = len(payload) + 2
    len_bytes = struct.pack("<H", length)
    crc = sum(len_bytes + payload) & 0xFFFF
    crc_bytes = struct.pack("<H", crc)
    return b"\x01" + len_bytes + payload + crc_bytes + b"\x02"


def parse_packets(buf: bytearray) -> List[bytes]:
    """Extract all complete 0x01..0x02 frames from a streaming byte buffer."""
    packets: List[bytes] = []
    while True:
        try:
            start = buf.index(0x01)
        except ValueError:
            buf.clear()
            break
        if start > 0:
            del buf[:start]
        if len(buf) < 6:
            break
        length = buf[1] | (buf[2] << 8)
        total = 1 + 2 + length + 1
        if len(buf) < total:
            break
        if buf[total - 1] == 0x02:
            packets.append(bytes(buf[:total]))
            del buf[:total]
        else:
            del buf[:1]
    return packets


def _pack_lsb_palette(pixels: Sequence[Pixel]) -> Tuple[int, bytes, bytes]:
    """Quantize exact pixel list into a palette + LSB-packed bitstream."""
    palette: List[Pixel] = []
    color_idx = {}
    indices: List[int] = []
    for rgb in pixels:
        c = (int(rgb[0]) & 0xFF, int(rgb[1]) & 0xFF, int(rgb[2]) & 0xFF)
        if c not in color_idx:
            color_idx[c] = len(palette)
            palette.append(c)
        indices.append(color_idx[c])

    n_colors = len(palette)
    bpp = max(1, math.ceil(math.log2(max(2, n_colors))))
    bitbuf = 0
    bitlen = 0
    packed = bytearray()
    for idx in indices:
        bitbuf |= idx << bitlen
        bitlen += bpp
        while bitlen >= 8:
            packed.append(bitbuf & 0xFF)
            bitbuf >>= 8
            bitlen -= 8
    if bitlen > 0:
        packed.append(bitbuf & 0xFF)

    pal_bytes = bytearray()
    for r, g, b in palette:
        pal_bytes.extend((r, g, b))
    return n_colors, bytes(pal_bytes), bytes(packed)


def encode_16x16_frame(pixels: Sequence[Pixel]) -> bytes:
    """Encode 256 RGB pixels into a live 0x44 packet."""
    if len(pixels) != 256:
        raise ValueError(f"Expected 256 pixels, got {len(pixels)}")
    n_colors, pal_bytes, packed = _pack_lsb_palette(pixels)
    frame_len = 7 + len(pal_bytes) + len(packed)
    header = struct.pack("<BHHBB", 0xAA, frame_len, 0, 0, n_colors & 0xFF)
    payload = bytes([0x44, 0x00, 0x0A, 0x0A, 0x04]) + header + pal_bytes + packed
    return build_packet(payload)


def encode_anim_frame_block(pixels: Sequence[Pixel], time_ms: int = 180) -> bytes:
    """Encode one 0xAA frame block for 0x49 standalone multi-frame animation upload."""
    if len(pixels) != 256:
        raise ValueError(f"Expected 256 pixels, got {len(pixels)}")
    n_colors, pal_bytes, packed = _pack_lsb_palette(pixels)
    frame_len = 7 + len(pal_bytes) + len(packed)
    header = struct.pack("<BHHBB", 0xAA, frame_len, int(time_ms), 0, n_colors & 0xFF)
    return header + pal_bytes + packed


def build_anim_chunks(frames: Sequence[Tuple[Sequence[Pixel], int]], chunk_size: int = 200) -> Tuple[int, List[bytes]]:
    """Build wrapped 0x49 packets for a standalone Ditoo animation loop."""
    if not frames:
        raise ValueError("No frames provided for animation upload")
    frame_list = list(frames)
    # Ditoo firmware expects >= 2 frames for 0x49 standalone animation loops
    if len(frame_list) == 1:
        frame_list = [frame_list[0], frame_list[0]]

    all_bytes = bytearray()
    for px, dur_ms in frame_list:
        all_bytes.extend(encode_anim_frame_block(px, dur_ms))

    total_len = len(all_bytes)
    chunks = [bytes(all_bytes[i : i + chunk_size]) for i in range(0, total_len, chunk_size)]
    packets = [build_packet(struct.pack("<BHB", 0x49, total_len, idx) + ch) for idx, ch in enumerate(chunks)]
    return total_len, packets


def cmd_brightness(level: int) -> bytes:
    """Build brightness command packet (0..100)."""
    return build_packet(bytes([0x74, max(0, min(100, int(level)))]))


def cmd_volume(level: int) -> bytes:
    """Build volume command packet (0..16)."""
    return build_packet(bytes([0x08, max(0, min(16, int(level)))]))


def cmd_channel(mode: str | int) -> bytes:
    """Build audio source switch packet (0x05 <mode>)."""
    if isinstance(mode, str):
        m = mode.lower()
        mode_byte = MODE_BYTES[m] if m in MODE_BYTES else int(m, 0)
    else:
        mode_byte = int(mode)
    return build_packet(bytes([0x05, mode_byte & 0xFF]))


def cmd_set_datetime(dt: Optional[datetime.datetime] = None) -> bytes:
    """Sync Ditoo internal RTC to host date/time (0x18)."""
    now = dt or datetime.datetime.now()
    return build_packet(bytes([
        0x18,
        now.year % 100,
        now.year // 100,
        now.month,
        now.day,
        now.hour,
        now.minute,
        now.second,
        0x00,
    ]))


def cmd_clock(
    clock_type: int = 0,
    show_time: bool = True,
    show_weather: bool = False,
    show_temp: bool = False,
    show_calendar: bool = False,
    rgb: Pixel = (255, 255, 255),
) -> bytes:
    """Switch Ditoo to native Clock view (0x45 0x00 0x01 ...)."""
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return build_packet(bytes([
        0x45, 0x00, 0x01,
        clock_type & 0xFF,
        1 if show_time else 0,
        1 if show_weather else 0,
        1 if show_temp else 0,
        1 if show_calendar else 0,
        r, g, b,
    ]))


def cmd_lamp(
    rgb: Pixel = (255, 200, 120),
    brightness: int = 100,
    lamp_type: int = 0,
    power: bool = True,
) -> bytes:
    """Switch Ditoo to native RGB Mood Lamp (0x45 0x01 ...)."""
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    br = max(0, min(100, int(brightness)))
    return build_packet(bytes([
        0x45, 0x01, r, g, b, br, lamp_type & 0xFF, 1 if power else 0, 0x00, 0x00, 0x00,
    ]))


def cmd_vj_effect(effect_id: int = 0) -> bytes:
    """Switch Ditoo to native built-in VJ Effect (0x45 0x03 <id>)."""
    return build_packet(bytes([0x45, 0x03, effect_id & 0xFF]))


def cmd_visualizer(viz_id: int = 0) -> bytes:
    """Switch Ditoo to native audio-reactive Music Visualizer (0x45 0x04 <id>)."""
    return build_packet(bytes([0x45, 0x04, viz_id & 0xFF]))


def cmd_scoreboard(red: int = 0, blue: int = 0) -> bytes:
    """Display native Red vs Blue Scoreboard (0x45 0x06 0x00 <red:u16> <blue:u16>)."""
    r_val = max(0, min(999, int(red)))
    b_val = max(0, min(999, int(blue)))
    return build_packet(bytes([0x45, 0x06, 0x00]) + struct.pack("<HH", r_val, b_val))


def cmd_weather(temp_c: int = 20, weather_type: int = 1) -> bytes:
    """Push temperature (°C, signed byte) and weather icon code (0x5F)."""
    t_byte = max(-128, min(127, int(temp_c))) & 0xFF
    return build_packet(bytes([0x5F, t_byte, weather_type & 0xFF]))


def cmd_alarm(
    hour: int = 7,
    minute: int = 30,
    enabled: bool = True,
    slot: int = 0,
    week_bits: int = 0x7F,
    mode: int = 2,
    tone: int = 1,
    volume: int = 80,
) -> bytes:
    """Configure Ditoo hardware alarm slot 0..9 via 0x43 (mode=2 built-in ringtone, 0=silent visual)."""
    return build_packet(bytes([
        0x43,
        max(0, min(9, int(slot))),
        1 if enabled else 0,
        max(0, min(23, int(hour))),
        max(0, min(59, int(minute))),
        week_bits & 0x7F,
        mode & 0xFF,
        tone & 0xFF,
        0x00,
        0x00,
        max(0, min(100, int(volume))),
    ]))


def cmd_get_alarms() -> bytes:
    """Query all 10 hardware alarm slots from Ditoo (0x42)."""
    return build_packet(bytes([0x42]))


def parse_alarms_response(raw: bytes) -> List[dict]:
    """Parse Ditoo 0x42 RX frame (04 42 55 + 10x 10-byte alarm slots)."""
    buf = bytearray(raw)
    alarms: List[dict] = []
    for pkt in parse_packets(buf):
        payload = pkt[3:-3]
        if len(payload) >= 13 and payload[0] == 0x04 and payload[1] == 0x42 and payload[2] == 0x55:
            body = payload[3:]
            for off in range(0, len(body) - 9, 10):
                rec = body[off : off + 10]
                alarms.append({
                    "slot": rec[0],
                    "enabled": bool(rec[1]),
                    "hour": rec[2],
                    "minute": rec[3],
                    "week_bits": rec[4],
                    "mode": rec[5],
                    "tone": rec[6],
                    "volume": rec[9],
                })
    return alarms


def cmd_sleep_sound(
    tone: int = 1,
    enabled: bool = True,
    volume: int = 70,
    minutes: int = 10,
) -> bytes:
    """Start or stop Ditoo built-in sleep/ROM ambient sound (0x40)."""
    return build_packet(bytes([
        0x40,
        max(1, min(120, int(minutes))),
        max(0, min(15, int(tone))),
        1 if enabled else 0,
        0x00,
        0x00,
        max(0, min(100, int(volume))),
        255, 160, 80,
        60,
    ]))


def connect_channel_1(mac: str, retries: int = 3, timeout: float = 4.0) -> socket.socket:
    """Connect strictly to RFCOMM Channel 1 (Serial Port 1). Never falls back to HFP Ch 3."""
    if not mac or not mac.strip():
        raise ValueError(
            "No Ditoo Bluetooth MAC configured or auto-detected. "
            "Pair 'Ditoo-audio' via bluetoothctl, pass --mac XX:XX:XX:XX:XX:XX, or set DITOO_MAC."
        )
    if not hasattr(socket, "AF_BLUETOOTH"):
        raise RuntimeError("Run with /usr/bin/python3 (system Python required for socket.AF_BLUETOOTH).")
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        s = None
        try:
            s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            s.settimeout(timeout)
            s.connect((mac, 1))
            print(f"Connected to Ditoo {mac} on RFCOMM channel 1!", flush=True)
            return s
        except OSError as exc:
            last_err = exc
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
            if attempt + 1 < retries:
                time.sleep(0.8)
    raise ConnectionError(f"Could not connect to Ditoo {mac} on channel 1: {last_err}")


class DitooConnection:
    """Thread-safe RFCOMM Channel 1 manager with guarded SD->BT wake and auto-reconnect."""

    def __init__(self, mac: str, brightness: int = 95) -> None:
        self.mac = mac
        self.brightness = brightness
        self.lock = threading.Lock()
        self.sock: Optional[socket.socket] = None

    @property
    def connected(self) -> bool:
        return self.sock is not None

    def connect(self, ensure_bt_if_no_avrcp: bool = False, has_avrcp_fn: Optional[Callable[[], bool]] = None) -> None:
        with self.lock:
            self._close_unlocked()
            s = connect_channel_1(self.mac)
            if ensure_bt_if_no_avrcp and has_avrcp_fn and not has_avrcp_fn():
                print("📀 Ditoo not in BT/AVRCP mode — sending 0x05 0x00 & connecting BT Audio...", flush=True)
                s.sendall(cmd_channel("bt"))
                time.sleep(0.8)
                try:
                    subprocess.run(
                        ["bluetoothctl", "connect", self.mac],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                    )
                except Exception:
                    pass
                for _ in range(12):
                    time.sleep(0.25)
                    if has_avrcp_fn():
                        break
            s.sendall(cmd_brightness(self.brightness))
            time.sleep(0.08)
            s.setblocking(False)
            self.sock = s

    def _close_unlocked(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def close(self) -> None:
        with self.lock:
            self._close_unlocked()

    def send_packet(self, pkt: bytes) -> bool:
        with self.lock:
            if self.sock is None:
                return False
            try:
                self.sock.sendall(pkt)
                return True
            except BlockingIOError:
                return False
            except OSError:
                self._close_unlocked()
                return False

    def send_frame(self, pixels: Sequence[Pixel]) -> bool:
        return self.send_packet(encode_16x16_frame(pixels))

    def upload_anim(self, frames: Sequence[Tuple[Sequence[Pixel], int]], delay_s: float = 0.05) -> int:
        total_len, pkts = build_anim_chunks(frames)
        for attempt in range(2):
            with self.lock:
                try:
                    if self.sock is None:
                        s = connect_channel_1(self.mac)
                        s.sendall(cmd_brightness(self.brightness))
                        time.sleep(0.08)
                        s.setblocking(False)
                        self.sock = s
                    for pkt in pkts:
                        self.sock.sendall(pkt)
                        time.sleep(delay_s)
                    return total_len
                except Exception:
                    self._close_unlocked()
                    if attempt == 1:
                        raise
        return total_len

    def reconnect_loop(
        self,
        stop_event: threading.Event,
        has_avrcp_fn: Optional[Callable[[], bool]] = None,
        on_reconnected: Optional[Callable[[bool], None]] = None,
    ) -> bool:
        with self.lock:
            self._close_unlocked()
        while not stop_event.is_set():
            try:
                s = connect_channel_1(self.mac, retries=1)
                need_bt = bool(has_avrcp_fn and not has_avrcp_fn())
                if need_bt:
                    s.sendall(cmd_channel("bt"))
                    time.sleep(0.2)
                s.sendall(cmd_brightness(self.brightness))
                s.setblocking(False)
                with self.lock:
                    self.sock = s
                print("🔄 RFCOMM reconnected!", flush=True)
                if on_reconnected:
                    on_reconnected(need_bt)
                return True
            except Exception:
                stop_event.wait(1.5)
        return False

    def recv_chunk(self, bufsize: int = 1024) -> Optional[bytes]:
        s = self.sock
        if s is None:
            return None
        r, _, _ = select.select([s], [], [], 0.15)
        if not r:
            return b""
        chunk = s.recv(bufsize)
        if not chunk:
            raise OSError("RFCOMM EOF")
        return chunk
