"""Linux /dev/uinput virtual keyboard, AVRCP evdev auto-healer, RFCOMM parser & HFP AT+CHUP watcher."""
from __future__ import annotations

import fcntl
import os
import select
import struct
import subprocess
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

from .protocol import parse_packets

# Linux input / uinput constants
EV_SYN = 0x00
EV_KEY = 0x01
SYN_REPORT = 0x00

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
BUS_USB = 0x03

KEY_ESC = 1
KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7, KEY_8, KEY_9, KEY_0 = 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
KEY_MINUS = 12
KEY_EQUAL = 13
KEY_BACKSPACE = 14
KEY_TAB = 15
KEY_Q, KEY_W, KEY_E, KEY_R, KEY_T, KEY_Y, KEY_U, KEY_I, KEY_O, KEY_P = 16, 17, 18, 19, 20, 21, 22, 23, 24, 25
KEY_LEFTBRACE = 26
KEY_RIGHTBRACE = 27
KEY_ENTER = 28
KEY_LEFTCTRL = 29
KEY_A, KEY_S, KEY_D, KEY_F, KEY_G, KEY_H, KEY_J, KEY_K, KEY_L = 30, 31, 32, 33, 34, 35, 36, 37, 38
KEY_SEMICOLON = 39
KEY_APOSTROPHE = 40
KEY_LEFTSHIFT = 42
KEY_Z, KEY_X, KEY_C, KEY_V, KEY_B, KEY_N, KEY_M = 44, 45, 46, 47, 48, 49, 50
KEY_COMMA = 51
KEY_DOT = 52
KEY_SLASH = 53
KEY_LEFTALT = 56
KEY_SPACE = 57
KEY_PAGEUP = 104
KEY_PAGEDOWN = 109
KEY_LEFTMETA = 125

ALL_KEYS = [
    KEY_ESC, KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7, KEY_8, KEY_9, KEY_0,
    KEY_MINUS, KEY_EQUAL, KEY_BACKSPACE, KEY_TAB,
    KEY_Q, KEY_W, KEY_E, KEY_R, KEY_T, KEY_Y, KEY_U, KEY_I, KEY_O, KEY_P,
    KEY_LEFTBRACE, KEY_RIGHTBRACE, KEY_ENTER, KEY_LEFTCTRL,
    KEY_A, KEY_S, KEY_D, KEY_F, KEY_G, KEY_H, KEY_J, KEY_K, KEY_L,
    KEY_SEMICOLON, KEY_APOSTROPHE, KEY_LEFTSHIFT,
    KEY_Z, KEY_X, KEY_C, KEY_V, KEY_B, KEY_N, KEY_M,
    KEY_COMMA, KEY_DOT, KEY_SLASH, KEY_LEFTALT, KEY_SPACE, KEY_PAGEUP, KEY_PAGEDOWN,
    KEY_LEFTMETA,
]

_BASE_LETTERS = {
    "a": KEY_A, "b": KEY_B, "c": KEY_C, "d": KEY_D, "e": KEY_E, "f": KEY_F,
    "g": KEY_G, "h": KEY_H, "i": KEY_I, "j": KEY_J, "k": KEY_K, "l": KEY_L,
    "m": KEY_M, "n": KEY_N, "o": KEY_O, "p": KEY_P, "q": KEY_Q, "r": KEY_R,
    "s": KEY_S, "t": KEY_T, "u": KEY_U, "v": KEY_V, "w": KEY_W, "x": KEY_X,
    "y": KEY_Y, "z": KEY_Z,
    "1": KEY_1, "2": KEY_2, "3": KEY_3, "4": KEY_4, "5": KEY_5,
    "6": KEY_6, "7": KEY_7, "8": KEY_8, "9": KEY_9, "0": KEY_0,
}


def char_to_key(ch: str, layout: str = "ch") -> Optional[Tuple[int, Tuple[int, ...]]]:
    """Map a character to (keycode, modifiers) for Swiss-German ('ch') or US ('us') layout."""
    if ch == " ":
        return (KEY_SPACE, ())
    if ch == "\n":
        return (KEY_ENTER, ())

    is_ch = layout.lower().startswith("ch")
    low = ch.lower()
    shift = (KEY_LEFTSHIFT,) if ch.isupper() else ()

    if low in _BASE_LETTERS:
        if is_ch and low == "y":
            return (KEY_Z, shift)
        if is_ch and low == "z":
            return (KEY_Y, shift)
        return (_BASE_LETTERS[low], shift)

    if is_ch:
        ch_punct = {
            ".": (KEY_DOT, ()),
            ",": (KEY_COMMA, ()),
            ":": (KEY_DOT, (KEY_LEFTSHIFT,)),
            ";": (KEY_COMMA, (KEY_LEFTSHIFT,)),
            "-": (KEY_SLASH, ()),
            "_": (KEY_SLASH, (KEY_LEFTSHIFT,)),
            "'": (KEY_MINUS, ()),
            "?": (KEY_MINUS, (KEY_LEFTSHIFT,)),
            '"': (KEY_2, (KEY_LEFTSHIFT,)),
            "(": (KEY_8, (KEY_LEFTSHIFT,)),
            ")": (KEY_9, (KEY_LEFTSHIFT,)),
            "/": (KEY_7, (KEY_LEFTSHIFT,)),
            "!": (KEY_RIGHTBRACE, (KEY_LEFTSHIFT,)),
            "ü": (KEY_LEFTBRACE, ()),
            "ö": (KEY_SEMICOLON, ()),
            "ä": (KEY_APOSTROPHE, ()),
        }
        return ch_punct.get(low)

    us_punct = {
        ".": (KEY_DOT, ()),
        ",": (KEY_COMMA, ()),
        ":": (KEY_SEMICOLON, (KEY_LEFTSHIFT,)),
        ";": (KEY_SEMICOLON, ()),
        "-": (KEY_MINUS, ()),
        "_": (KEY_MINUS, (KEY_LEFTSHIFT,)),
        "'": (KEY_APOSTROPHE, ()),
        "?": (KEY_SLASH, (KEY_LEFTSHIFT,)),
        '"': (KEY_APOSTROPHE, (KEY_LEFTSHIFT,)),
        "(": (KEY_9, (KEY_LEFTSHIFT,)),
        ")": (KEY_0, (KEY_LEFTSHIFT,)),
        "/": (KEY_SLASH, ()),
        "!": (KEY_1, (KEY_LEFTSHIFT,)),
    }
    return us_punct.get(low)

AVRCP_KEYCODES = {
    114: "vol_down",
    115: "vol_up",
    163: "next",
    164: "lever",
    165: "prev",
    200: "lever",
    201: "lever",
}


class UInputKeyboard:
    """Zero-dependency Linux kernel virtual USB keyboard via /dev/uinput (Wayland & X11)."""

    # IMPORTANT: NEVER include 'Ditoo' in the device name (avoids matching find_ditoo_evdev!).
    def __init__(self, name: str = "Technomancy Virtual HID") -> None:
        try:
            self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        except PermissionError as exc:
            raise PermissionError(
                "Cannot open /dev/uinput! Run scripts/install_linux_setup.sh once."
            ) from exc

        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        for k in ALL_KEYS:
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, k)

        name_bytes = name.encode("utf-8")[:79].ljust(80, b"\x00")
        uinput_dev = name_bytes + struct.pack("<HHHHI", BUS_USB, 0x1234, 0x5678, 1, 0) + (b"\x00" * (4 * 64 * 4))
        os.write(self.fd, uinput_dev)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.25)

    def _emit(self, ev_type: int, code: int, value: int) -> None:
        os.write(self.fd, struct.pack("llHHi", 0, 0, ev_type, code, value))

    def _syn(self) -> None:
        self._emit(EV_SYN, SYN_REPORT, 0)

    def tap(self, key: int, mods: Tuple[int, ...] = (), hold: float = 0.035) -> None:
        for m in mods:
            self._emit(EV_KEY, m, 1)
        self._emit(EV_KEY, key, 1)
        self._syn()
        time.sleep(hold)
        self._emit(EV_KEY, key, 0)
        for m in reversed(mods):
            self._emit(EV_KEY, m, 0)
        self._syn()

    def type_text(self, text: str, layout: str = "ch", char_delay: float = 0.005) -> None:
        """Type text directly via /dev/uinput (works on Wayland & X11 with zero clipboard issues)."""
        for ch in text:
            mapped = char_to_key(ch, layout=layout)
            if mapped is None:
                continue
            key, mods = mapped
            self.tap(key, mods=mods, hold=char_delay)
            time.sleep(char_delay)

    def close(self) -> None:
        for fn in (lambda: fcntl.ioctl(self.fd, UI_DEV_DESTROY), lambda: os.close(self.fd)):
            try:
                fn()
            except Exception:
                pass


def find_ditoo_avrcp_devices(mac: str = "") -> List[Tuple[str, str]]:
    """Return [(name, /dev/input/eventX), ...] matching Ditoo AVRCP only."""
    found: List[Tuple[str, str]] = []
    mac_l = mac.lower().strip()
    try:
        with open("/proc/bus/input/devices", "r", encoding="utf-8", errors="ignore") as f:
            for block in f.read().split("\n\n"):
                bl = block.lower()
                if ("ditoo" in bl or (mac_l and mac_l in bl)) and "avrcp" in bl:
                    name, handlers = "", ""
                    for line in block.splitlines():
                        if line.startswith("N: Name="):
                            name = line.split("=", 1)[1].strip('"')
                        elif line.startswith("H: Handlers="):
                            handlers = line.split("=", 1)[1]
                    for tok in handlers.split():
                        if tok.startswith("event"):
                            found.append((name, f"/dev/input/{tok}"))
    except Exception:
        pass
    return found


class AvrcpWatcher:
    """Auto-healing /dev/input/event* watcher for Ditoo AVRCP keys (<, >, Lever)."""

    def __init__(
        self,
        mac: str,
        on_action: Callable[[str], None],
        stop_event: threading.Event,
        on_raw_key: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        self.mac = mac
        self.on_action = on_action
        self.stop_event = stop_event
        self.on_raw_key = on_raw_key
        self._lock = threading.Lock()
        self._fds: Dict[int, Tuple[str, str]] = {}
        self.has_avrcp = False

    def refresh(self) -> None:
        known_devs = {dev for _, dev in self._fds.values()}
        for name, dev in find_ditoo_avrcp_devices(self.mac):
            if dev in known_devs:
                continue
            try:
                fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
                with self._lock:
                    self._fds[fd] = (name, dev)
                    self.has_avrcp = True
                print(f"🎮 AVRCP active on {dev} ({name})", flush=True)
            except PermissionError:
                print(f"⚠️  No read permission on {dev} — check 99-ditoo-avrcp.rules", flush=True)
            except Exception:
                pass

    def reopen_all(self) -> None:
        with self._lock:
            for fd in list(self._fds.keys()):
                try:
                    os.close(fd)
                except Exception:
                    pass
            self._fds.clear()
            self.has_avrcp = False

    def start(self) -> threading.Thread:
        self.refresh()
        if not self._fds:
            print("⚠️  Waiting for Ditoo AVRCP device (will attach automatically)...", flush=True)
        th = threading.Thread(target=self._run, daemon=True)
        th.start()
        return th

    def _run(self) -> None:
        fmt = "llHHi"
        sz = struct.calcsize(fmt)
        last_scan = 0.0
        while not self.stop_event.is_set():
            now_m = time.monotonic()
            with self._lock:
                fd_keys = list(self._fds.keys())
            if not fd_keys or (now_m - last_scan > 1.2):
                self.refresh()
                last_scan = now_m
                with self._lock:
                    fd_keys = list(self._fds.keys())
            if not fd_keys:
                self.stop_event.wait(0.15)
                continue
            try:
                r, _, _ = select.select(fd_keys, [], [], 0.15)
            except Exception:
                self.reopen_all()
                continue
            for fd in r:
                try:
                    data = os.read(fd, 4096)
                    if not data:
                        raise OSError("EOF on evdev")
                except BlockingIOError:
                    continue
                except OSError:
                    with self._lock:
                        dead = self._fds.pop(fd, None)
                        self.has_avrcp = bool(self._fds)
                    try:
                        os.close(fd)
                    except Exception:
                        pass
                    if dead:
                        print(f"🔌 AVRCP disconnected ({dead[1]}), waiting for reconnect...", flush=True)
                    continue
                for i in range(0, len(data) - (len(data) % sz), sz):
                    _s, _u, ev_type, code, value = struct.unpack(fmt, data[i : i + sz])
                    if ev_type == 1:
                        if self.on_raw_key is not None:
                            self.on_raw_key(code, value)
                        if value == 1:
                            act = AVRCP_KEYCODES.get(code)
                            if act:
                                self.on_action(act)


class HfpChupWatcher:
    """Watches WirePlumber journal for AT+CHUP (Lever Pull 2 in --ditoo-mic HFP mode)."""

    def __init__(self, on_hangup: Callable[[], None], stop_event: threading.Event) -> None:
        self.on_hangup = on_hangup
        self.stop_event = stop_event
        self.proc: Optional[subprocess.Popen] = None

    def start(self) -> threading.Thread:
        th = threading.Thread(target=self._run, daemon=True)
        th.start()
        return th

    def _run(self) -> None:
        try:
            self.proc = subprocess.Popen(
                ["journalctl", "--user", "-u", "wireplumber", "-f", "-n", "0", "-o", "cat"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                if self.stop_event.is_set():
                    break
                if "AT+CHUP" in line:
                    print("📞 [HFP AT+CHUP] Lever hangup detected!", flush=True)
                    self.on_hangup()
        except Exception as exc:
            print(f"⚠️  [HFP] journalctl watcher error: {exc}", flush=True)

    def stop(self) -> None:
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass


class RfcommButtonParser:
    """Decodes Divoom RFCOMM events: volume +/- (0x09), Sun (0x46), fallback Lever (0xBD)."""

    def __init__(self) -> None:
        self.last_vol: Optional[int] = None
        self.buf = bytearray()

    def feed(self, chunk: bytes, has_avrcp: bool = True) -> List[Tuple[str, str]]:
        events: List[Tuple[str, str]] = []
        self.buf.extend(chunk)
        for pkt in parse_packets(self.buf):
            payload = pkt[3:-3]
            if len(payload) >= 3 and payload[0] == 0x04 and payload[2] == 0x55:
                cmd = payload[1]
                data = payload[3:]
                if cmd == 0x09 and len(data) >= 1:
                    vol = data[0]
                    prev = self.last_vol
                    self.last_vol = vol
                    if prev is None:
                        events.append(("init_vol", str(vol)))
                    elif vol > prev or (vol == 16 and prev == 16):
                        events.append(("vol_up", str(vol)))
                    elif vol < prev or (vol == 0 and prev == 0):
                        events.append(("vol_down", str(vol)))
                elif cmd == 0x46:
                    events.append(("sun", ""))
                elif cmd == 0xBD and len(data) >= 1 and data[0] != 0x17 and not has_avrcp:
                    events.append(("lever", ""))
        return events
