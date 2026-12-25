"""Divoom Ditoo / DitooPro Bluetooth Classic RFCOMM SPP binary protocol."""
from __future__ import annotations

import datetime
import math
import re
import select
import shutil
import socket
import struct
import subprocess
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from ..config import detect_device_name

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


def build_sound_reactive_chunks(
    frames: Sequence[Tuple[Sequence[Pixel], int]],
    slot: int = 2,
    chunk_size: int = 200,
) -> Tuple[int, List[bytes]]:
    """Build wrapped 0xB7 packets for standalone sound-reactive custom animations."""
    if not frames:
        raise ValueError("No frames provided for sound-reactive upload")
    frame_list = list(frames)
    if len(frame_list) == 1:
        frame_list = [frame_list[0], frame_list[0]]

    all_bytes = bytearray()
    for px, dur_ms in frame_list:
        all_bytes.extend(encode_anim_frame_block(px, dur_ms))

    total_len = len(all_bytes)
    chunks = [bytes(all_bytes[i : i + chunk_size]) for i in range(0, total_len, chunk_size)]
    packets = [
        build_packet(struct.pack("<BBHB", 0xB7, slot & 0xFF, total_len, idx) + ch)
        for idx, ch in enumerate(chunks)
    ]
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


def cmd_time_mode(is_24h: bool = True) -> bytes:
    """Set Ditoo clock display format: 24-hour (0x2D 0x01) or 12-hour (0x2D 0x00)."""
    return build_packet(bytes([0x2D, 0x01 if is_24h else 0x00]))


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


def cmd_visualizer_ext(viz_id: int = 13) -> bytes:
    """Switch DitooPro to extended/custom sound-reactive visualizer (e.g. 0x45 0x04 0x0D)."""
    return build_packet(bytes([0x45, 0x04, viz_id & 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]))


def cmd_scoreboard(red: int = 0, blue: int = 0) -> bytes:
    """Display native Red vs Blue Scoreboard (0x45 0x06 0x00 <red:u16> <blue:u16>)."""
    r_val = max(0, min(999, int(red)))
    b_val = max(0, min(999, int(blue)))
    return build_packet(bytes([0x45, 0x06, 0x00]) + struct.pack("<HH", r_val, b_val))


def cmd_scoreboard_tool(red: int = 0, blue: int = 0) -> bytes:
    """Display Red vs Blue Scoreboard via 0x72 tool opcode (supported on DitooPro)."""
    r_val = max(0, min(999, int(red)))
    b_val = max(0, min(999, int(blue)))
    return build_packet(bytes([0x72, 0x01, 0x01]) + struct.pack("<HH", r_val, b_val))


def cmd_keyboard(mode: str | int = "next") -> bytes:
    """Cycle or toggle mechanical keyboard LED backlight (0x23 <0=prev, 1=next, 2=toggle>)."""
    if isinstance(mode, str):
        mapping = {"prev": 0x00, "previous": 0x00, "next": 0x01, "toggle": 0x02}
        low = mode.strip().lower()
        val = mapping[low] if low in mapping else int(low, 0)
    else:
        val = int(mode)
    return build_packet(bytes([0x23, val & 0xFF]))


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


_SPP_CHANNEL_CACHE: Dict[str, int] = {}
A2DP_SINK_UUID = "0000110b-0000-1000-8000-00805f9b34fb"


def parse_sdptool_channel(output: str) -> Optional[int]:
    """Extract RFCOMM channel integer from `sdptool search --bdaddr <mac> SP` output."""
    m = re.search(r"\bChannel:\s*(\d+)", output)
    return int(m.group(1)) if m else None


def resolve_spp_channel(mac: str, explicit_channel: int = 0, device_name: str = "") -> int:
    """Resolve Serial Port (0x1101) RFCOMM channel via SDP, with model-name fallback."""
    if explicit_channel and int(explicit_channel) > 0:
        return int(explicit_channel)
    norm_mac = (mac or "").strip().upper()
    if norm_mac in _SPP_CHANNEL_CACHE:
        return _SPP_CHANNEL_CACHE[norm_mac]

    if norm_mac and shutil.which("sdptool"):
        try:
            res = subprocess.run(
                ["sdptool", "search", "--bdaddr", norm_mac, "SP"],
                capture_output=True,
                text=True,
                timeout=4.0,
            )
            ch = parse_sdptool_channel(res.stdout)
            if ch is not None and ch > 0:
                _SPP_CHANNEL_CACHE[norm_mac] = ch
                return ch
        except Exception:
            pass

    name = (device_name or (detect_device_name(norm_mac) if norm_mac else "")).lower()
    if "ditoopro" in name or "ditoo pro" in name or "ditoomic" in name:
        ch = 2
    else:
        ch = 1
    if norm_mac:
        _SPP_CHANNEL_CACHE[norm_mac] = ch
    return ch


def parse_bluez_sink_from_pactl(output: str, mac: str) -> str:
    """Return PipeWire/PulseAudio BlueZ sink name matching `mac`, or '' if absent."""
    card_key = (mac or "").strip().upper().replace(":", "_")
    if not card_key:
        return ""
    token = f"bluez_output.{card_key}"
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].startswith(token):
            return parts[1]
    return ""


def find_bluez_sink(mac: str) -> str:
    """Query `pactl list sinks short` for an active `bluez_output.<MAC>` sink."""
    if not mac or not shutil.which("pactl"):
        return ""
    try:
        res = subprocess.run(["pactl", "list", "sinks", "short"], capture_output=True, text=True, timeout=2.0)
        return parse_bluez_sink_from_pactl(res.stdout, mac)
    except Exception:
        return ""


def activate_bluez_audio_sink(mac: str, move_streams: bool = True) -> str:
    """Set `bluez_output.<MAC>` as default PipeWire sink and move active streams to it."""
    sink = find_bluez_sink(mac)
    if not sink:
        return ""
    try:
        subprocess.run(["pactl", "set-default-sink", sink], capture_output=True, text=True, timeout=2.0)
        if move_streams:
            res = subprocess.run(["pactl", "list", "sink-inputs", "short"], capture_output=True, text=True, timeout=2.0)
            for line in res.stdout.splitlines():
                parts = line.split()
                if parts and parts[0].isdigit():
                    subprocess.run(
                        ["pactl", "move-sink-input", parts[0], sink],
                        capture_output=True,
                        text=True,
                        timeout=2.0,
                    )
    except Exception:
        pass
    return sink


def ensure_classic_audio_profile(
    mac: str,
    set_default_sink: bool = True,
    wait_s: float = 2.5,
    retry_on_ble: bool = False,
) -> bool:
    """Attach Classic BT A2DP/AVRCP via BlueZ D-Bus and optionally promote PipeWire default sink."""
    if not mac or not mac.strip():
        return False
    norm_mac = mac.strip().upper()
    if find_bluez_sink(norm_mac):
        if set_default_sink:
            activate_bluez_audio_sink(norm_mac)
        return True
    bus = None
    try:
        import dbus  # type: ignore

        bus = dbus.SystemBus(private=True)
        bus.set_exit_on_disconnect(False)
        mac_us = norm_mac.replace(":", "_")
        dev_path = f"/org/bluez/hci0/dev_{mac_us}"
        dev = dbus.Interface(bus.get_object("org.bluez", dev_path), "org.bluez.Device1")
        try:
            dev.ConnectProfile(A2DP_SINK_UUID)
        except Exception:
            time.sleep(0.7)
            try:
                dev.ConnectProfile(A2DP_SINK_UUID)
            except Exception:
                if not retry_on_ble:
                    return False
                try:
                    dev.Disconnect()
                except Exception:
                    pass
                time.sleep(1.2)
                dev.ConnectProfile(A2DP_SINK_UUID)
    except Exception:
        return False
    finally:
        if bus is not None:
            try:
                bus.close()
            except Exception:
                pass

    if not shutil.which("pactl"):
        return True
    mac_us = norm_mac.replace(":", "_")
    tried_profile = False
    deadline = time.monotonic() + max(0.0, float(wait_s))
    while True:
        sink = find_bluez_sink(norm_mac)
        if sink:
            if set_default_sink:
                activate_bluez_audio_sink(norm_mac)
            return True
        if not tried_profile and _has_bluez_audio_card(norm_mac):
            tried_profile = True
            try:
                subprocess.run(
                    ["pactl", "set-card-profile", f"bluez_card.{mac_us}", "a2dp-sink"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
            except Exception:
                pass
            sink = find_bluez_sink(norm_mac)
            if sink:
                if set_default_sink:
                    activate_bluez_audio_sink(norm_mac)
                return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.25)


def _has_bluez_audio_card(mac: str) -> bool:
    """Return True if PipeWire/PulseAudio has an active bluez_card for `mac` (or pactl is absent)."""
    if not mac or not shutil.which("pactl"):
        return True
    try:
        res = subprocess.run(["pactl", "list", "cards", "short"], capture_output=True, text=True, timeout=2.0)
        card_id = f"bluez_card.{mac.strip().upper().replace(':', '_')}"
        return card_id in res.stdout
    except Exception:
        return True


def _drain_socket_brief(sock: socket.socket, wait_s: float = 0.15) -> bytes:
    """Drain any immediate ACK/status bytes (e.g. DitooPro 04 46 55 on brightness)."""
    buf = bytearray()
    deadline = time.monotonic() + wait_s
    while True:
        rem = deadline - time.monotonic()
        if rem <= 0:
            break
        try:
            r, _, _ = select.select([sock], [], [], rem)
        except Exception:
            break
        if not r:
            break
        try:
            chunk = sock.recv(1024)
            if not chunk:
                break
            buf.extend(chunk)
        except BlockingIOError:
            break
        except OSError:
            break
    return bytes(buf)


def connect_spp(
    mac: str,
    channel: int = 0,
    retries: int = 3,
    timeout: float = 5.0,
    settle_s: float = 0.55,
) -> Tuple[socket.socket, int]:
    """Connect to the Ditoo/DitooPro Serial Port RFCOMM channel with post-connect settle."""
    if not mac or not mac.strip():
        raise ValueError(
            "No Ditoo Bluetooth MAC configured or auto-detected. "
            "Pair 'Ditoo-audio' or 'DitooPro-Audio' via bluetoothctl, pass --mac XX:XX:XX:XX:XX:XX, or set DITOO_MAC."
        )
    if not hasattr(socket, "AF_BLUETOOTH"):
        raise RuntimeError("Run with /usr/bin/python3 (system Python required for socket.AF_BLUETOOTH).")

    ch = resolve_spp_channel(mac, explicit_channel=channel)
    if not _has_bluez_audio_card(mac):
        ensure_classic_audio_profile(mac, set_default_sink=True, wait_s=2.0)
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        s = None
        try:
            s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            s.settimeout(timeout)
            s.connect((mac, ch))
            if settle_s > 0:
                time.sleep(settle_s)
            print(f"Connected to Ditoo {mac} on RFCOMM channel {ch}!", flush=True)
            return s, ch
        except OSError as exc:
            last_err = exc
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
            if attempt + 1 < retries:
                time.sleep(0.8)
    raise ConnectionError(f"Could not connect to Ditoo {mac} on channel {ch}: {last_err}")


def connect_channel_1(mac: str, retries: int = 3, timeout: float = 5.0, channel: int = 0) -> socket.socket:
    """Backwards-compatible wrapper around connect_spp() returning only the socket."""
    sock, _ = connect_spp(mac, channel=channel, retries=retries, timeout=timeout)
    return sock


class DitooConnection:
    """Thread-safe RFCOMM SPP manager with guarded SD->BT wake, A2DP attach, and auto-reconnect."""

    def __init__(self, mac: str, brightness: int = 95, channel: int = 0) -> None:
        self.mac = mac
        self.brightness = brightness
        self.channel = int(channel or 0)
        self.active_channel: Optional[int] = None
        self.lock = threading.Lock()
        self.sock: Optional[socket.socket] = None

    @property
    def connected(self) -> bool:
        return self.sock is not None

    def connect(self, ensure_bt_if_no_avrcp: bool = False, has_avrcp_fn: Optional[Callable[[], bool]] = None) -> None:
        with self.lock:
            self._close_unlocked()
            s, ch = connect_spp(self.mac, channel=self.channel)
            self.active_channel = ch
            if ensure_bt_if_no_avrcp and has_avrcp_fn and not has_avrcp_fn():
                print("📀 Ditoo not in BT/AVRCP mode — sending 0x05 0x00 & attaching Classic BT Audio...", flush=True)
                s.sendall(cmd_channel("bt"))
                time.sleep(0.8)
                if not ensure_classic_audio_profile(self.mac):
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
            _drain_socket_brief(s, 0.15)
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
                # Use a short blocking timeout during sendall so multi-chunk
                # packets never get truncated mid-frame by BlockingIOError.
                self.sock.settimeout(0.35)
                self.sock.sendall(pkt)
                return True
            except socket.timeout:
                return False
            except BlockingIOError:
                return False
            except OSError:
                self._close_unlocked()
                return False
            finally:
                if self.sock is not None:
                    try:
                        self.sock.setblocking(False)
                    except Exception:
                        pass

    def send_frame(self, pixels: Sequence[Pixel]) -> bool:
        return self.send_packet(encode_16x16_frame(pixels))

    def upload_anim(self, frames: Sequence[Tuple[Sequence[Pixel], int]], delay_s: float = 0.05) -> int:
        total_len, pkts = build_anim_chunks(frames)
        for attempt in range(2):
            with self.lock:
                try:
                    if self.sock is None:
                        s, ch = connect_spp(self.mac, channel=self.channel)
                        self.active_channel = ch
                        s.sendall(cmd_brightness(self.brightness))
                        _drain_socket_brief(s, 0.15)
                        s.setblocking(False)
                        self.sock = s
                    for pkt in pkts:
                        self.sock.sendall(pkt)
                        time.sleep(delay_s)
                    time.sleep(0.35)
                    return total_len
                except Exception:
                    self._close_unlocked()
                    if attempt == 1:
                        raise
        return total_len

    def upload_sound_reactive(
        self,
        frames: Sequence[Tuple[Sequence[Pixel], int]],
        slot: int = 2,
        activate_viz_id: int = 13,
        delay_s: float = 0.05,
    ) -> int:
        """Upload 0xB7 sound-reactive frames and switch to custom visualizer slot (e.g. 0x0D)."""
        total_len, pkts = build_sound_reactive_chunks(frames, slot=slot)
        for attempt in range(2):
            with self.lock:
                try:
                    if self.sock is None:
                        s, ch = connect_spp(self.mac, channel=self.channel)
                        self.active_channel = ch
                        s.sendall(cmd_brightness(self.brightness))
                        _drain_socket_brief(s, 0.15)
                        s.setblocking(False)
                        self.sock = s
                    for pkt in pkts:
                        self.sock.sendall(pkt)
                        time.sleep(delay_s)
                    time.sleep(0.15)
                    self.sock.sendall(cmd_visualizer_ext(activate_viz_id))
                    time.sleep(0.35)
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
                s, ch = connect_spp(self.mac, channel=self.channel, retries=1)
                self.active_channel = ch
                need_bt = bool(has_avrcp_fn and not has_avrcp_fn())
                if need_bt:
                    s.sendall(cmd_channel("bt"))
                    time.sleep(0.2)
                s.sendall(cmd_brightness(self.brightness))
                _drain_socket_brief(s, 0.15)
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
