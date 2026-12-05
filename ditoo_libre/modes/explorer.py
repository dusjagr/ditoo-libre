"""Interactive TrueColor CLI to explore native Divoom Ditoo RFCOMM commands."""
from __future__ import annotations

import datetime
import sys
import termios
import time
import tty
from typing import Any, Dict, Optional, Tuple

from ..config import load_config, load_custom_viz_slots
from ..core.inputs import find_ditoo_avrcp_devices
from ..core.protocol import (
    DitooConnection,
    build_packet,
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
    cmd_sleep_sound,
    cmd_visualizer,
    cmd_visualizer_ext,
    cmd_vj_effect,
    cmd_volume,
    cmd_weather,
    parse_alarms_response,
)

RST = "\033[0m"
BOLD = "\033[1m"
GOLD = "\033[38;2;250;204;21m"
ORANGE = "\033[38;2;255;107;53m"
CYAN = "\033[38;2;56;189;248m"
TEAL = "\033[38;2;20;184;166m"
MINT = "\033[38;2;52;211;153m"
VIOLET = "\033[38;2;167;139;250m"
GREEN = "\033[38;2;34;197;94m"
MAGENTA = "\033[38;2;192;132;252m"
RED = "\033[38;2;251;113;133m"
SLATE = "\033[38;2;148;163;184m"
WHITE = "\033[38;2;241;245;249m"

CLOCK_STYLES = [
    (0, "Fullscreen Digital"),
    (1, "Rainbow"),
    (2, "With Box"),
    (3, "Analog Square"),
    (4, "Fullscreen Negative"),
    (5, "Analog Round"),
]

LAMP_PRESETS: list[Tuple[str, Tuple[int, int, int]]] = [
    ("Warm Candle", (255, 175, 70)),
    ("Cyber Cyan", (40, 230, 255)),
    ("HAL Red", (255, 25, 35)),
    ("Biolab Green", (40, 255, 130)),
    ("Žižek Violet", (180, 90, 255)),
    ("Pure White", (255, 255, 255)),
]

WEATHER_TYPES = [
    (1, "Clear / Sunny"),
    (3, "Cloudy"),
    (5, "Thunderstorm"),
    (6, "Rain"),
    (8, "Snow"),
    (9, "Fog"),
]

BUILTIN_VIZ_NAMES = (
    "Grey EQ",
    "Duck Face",
    "Center Rainbow EQ",
    "Funky Afro",
    "Matrix Rain",
    "Froggy",
    "Side Rainbow EQ",
    "Robot Face",
    "Falling Blocks",
    "Pixel Dancer",
    "Diamonds",
    "Forest Bitch Dance",
)

DEFAULT_CUSTOM_VIZ_NAMES: Dict[int, str] = {
    12: "Reactive Pulse (0xB7)",
    13: "K.I.T.T. (0xB7)",
    14: "CRT Oscilloscope (0xB7)",
    15: "HAL 9000 Iris (0xB7)",
    16: "Biolab Mitosis (0xB7)",
    17: "Analog Tape VU (0xB7)",
    18: "Outrun Horizon (0xB7)",
    19: "Techno Laser X (0xB7)",
    20: "Acid Mandala (0xB7)",
    21: "Glitch Skull (0xB7)",
    22: "Dub Subwoofer (0xB7)",
    23: "Op-Art Tunnel (0xB7)",
}


def build_visualizer_cycle_list(
    custom_slots: Optional[Dict[int, Dict[str, Any]]] = None,
) -> list[Tuple[int, str]]:
    """Build ordered (viz_id, label) cycle covering #0..#11 ROM + #12..#27 0xB7 slots."""
    items: list[Tuple[int, str]] = [(idx, name) for idx, name in enumerate(BUILTIN_VIZ_NAMES)]
    saved = load_custom_viz_slots() if custom_slots is None else custom_slots
    custom_map: Dict[int, str] = dict(DEFAULT_CUSTOM_VIZ_NAMES)
    for raw_vid, entry in saved.items():
        vid = int(raw_vid)
        if not (12 <= vid <= 27):
            continue
        label = str((entry or {}).get("label") or "").strip() if isinstance(entry, dict) else ""
        if label:
            custom_map[vid] = label if "(0xB7)" in label else f"{label} (0xB7)"
        elif vid not in custom_map:
            custom_map[vid] = f"Custom Slot {vid - 11} (0xB7)"
    for vid in sorted(custom_map):
        items.append((vid, custom_map[vid]))
    return items


def cmd_visualizer_for_id(vid: int) -> bytes:
    """Use extended 0x45 0x04 packet for custom 0xB7 slots (#12..#27)."""
    return cmd_visualizer_ext(vid) if int(vid) >= 12 else cmd_visualizer(vid)


WEEK_PRESETS = [
    (0x7F, "Daily"),
    (0x3E, "Mon-Fri"),
    (0x41, "Sat-Sun"),
    (0x00, "Once"),
]

ALARM_MODES = [
    (2, "Built-in Sound"),
    (0, "Visual Only"),
    (3, "MicroSD / TF"),
]

# Empirically verified on Marc's Ditoo hardware (all 15 ROM tones!)
ROM_TONE_NAMES = {
    1: "Bells & Crickets",
    2: "Birds & Forest",
    3: "Beach Waves",
    4: "Cave Water Drops",
    5: "Music Box",
    6: "Train / Fire",
    7: "Spacey Synths",
    8: "Thunderstorm",
    9: "Jungle Birds",
    10: "Crickets",
    11: "Flowing Water",
    12: "Dark Howling",
    13: "Cheesy Ringtone",
    14: "Bird Chirps",
    15: "Frog Squeaks",
}


def _tone_label(tone: int) -> str:
    name = ROM_TONE_NAMES.get(tone)
    return f"#{tone} ({name})" if name else f"#{tone}"


def _week_label(bits: int) -> str:
    for b, name in WEEK_PRESETS:
        if bits == b:
            return name
    days = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"]
    return ",".join(d for i, d in enumerate(days) if bits & (1 << i)) or "Once"


def _mode_label(mode: int) -> str:
    for m, name in ALARM_MODES:
        if m == mode:
            return name
    return f"Mode {mode}"


def _fetch_alarms(conn: DitooConnection) -> list[dict]:
    conn.send_packet(cmd_get_alarms())
    time.sleep(0.25)
    raw = b""
    for _ in range(3):
        try:
            chunk = conn.recv_chunk(1024)
            if chunk:
                raw += chunk
        except Exception:
            break
        if len(raw) >= 100:
            break
        time.sleep(0.08)
    parsed = parse_alarms_response(raw)
    if parsed:
        return parsed
    return [
        {"slot": i, "enabled": False, "hour": 7, "minute": 30, "week_bits": 0x7F, "mode": 2, "tone": 1, "volume": 80}
        for i in range(10)
    ]


def run_alarm_submenu(conn: DitooConnection) -> None:
    """Detailed interactive Alarm & ROM Sound Tester submenu."""
    alarms = _fetch_alarms(conn)
    sel = 0
    status = "Loaded 10 hardware alarm slots from Ditoo (0x42)."
    w = 72

    while True:
        if sys.stdout.isatty():
            print("\033[2J\033[H", end="")
        cur = alarms[sel]
        now_str = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"{GOLD}╔{'═' * w}╗{RST}")
        print(f"{GOLD}║{RST} {BOLD}{ORANGE}⏰  D I T O O   A L A R M   &   R O M   S O U N D   M A N A G E R{RST}  {SLATE}{now_str}{RST}")
        print(f"{GOLD}╠{'═' * w}╣{RST}")
        for a in alarms:
            mark = f"{GOLD}▶{RST}" if a["slot"] == sel else " "
            st_txt = f"{GREEN}ON {RST}" if a["enabled"] else f"{SLATE}OFF{RST}"
            line = (
                f"{mark} [{a['slot']}] {st_txt}  {WHITE}{a['hour']:02d}:{a['minute']:02d}{RST}  "
                f"{CYAN}{_week_label(a['week_bits']):<8}{RST}  "
                f"{MAGENTA}{_mode_label(a['mode']):<14}{RST}  "
                f"Tone {_tone_label(a['tone']):<18}  Vol {a['volume']:>3d}%"
            )
            print(f"{GOLD}║{RST} {line}")
        print(f"{GOLD}╠{'═' * w}╣{RST}")
        print(f"{GOLD}║{RST} {BOLD}{WHITE}Editing Slot [{sel}]:{RST}  {cur['hour']:02d}:{cur['minute']:02d} · {'ON' if cur['enabled'] else 'OFF'} · {_week_label(cur['week_bits'])} · {_mode_label(cur['mode'])} · Tone {_tone_label(cur['tone'])} · Vol {cur['volume']}%")
        print(f"{GOLD}║{RST}   {BOLD}{CYAN}[0-9]{RST} Select Slot     {BOLD}{GREEN}[e]{RST} Toggle ON/OFF   {BOLD}{GOLD}[t]{RST} Set HH:MM")
        print(f"{GOLD}║{RST}   {BOLD}{ORANGE}[n]{RST}   Test Now+1min   {BOLD}{CYAN}[d]{RST} Repeat Days     {BOLD}{MAGENTA}[m]{RST} Sound Mode")
        print(f"{GOLD}║{RST}   {BOLD}{GOLD}[+/-]{RST} Tone (1..15)    {BOLD}{GREEN}[p]{RST} Play ROM Tone   {BOLD}{RED}[o]{RST} Stop Tone")
        print(f"{GOLD}║{RST}   {BOLD}{CYAN}[v]{RST}   Volume (0..100) {BOLD}{GREEN}[s]{RST} SAVE to Ditoo   {BOLD}{SLATE}[r] Refresh  [b] Back{RST}")
        print(f"{GOLD}╠{'═' * w}╣{RST}")
        print(f"{GOLD}║{RST} {SLATE}{status[:70]}{RST}")
        print(f"{GOLD}╚{'═' * w}╝{RST}")
        print(f"\n  {BOLD}{GOLD}▶ Alarm cmd [0-9, e, t, n, d, m, +, -, p, o, v, s, r, b]:{RST} ", end="", flush=True)

        k = _read_key()
        print(k)
        if k in ("b", "q"):
            return
        elif k.isdigit():
            sel = int(k)
            status = f"Selected alarm slot #{sel}."
        elif k == "e":
            cur["enabled"] = not cur["enabled"]
            status = f"Slot #{sel} -> {'ON' if cur['enabled'] else 'OFF'} (press [s] to save)."
        elif k == "t":
            try:
                raw = input(f"  {GOLD}Enter time HH:MM (24h):{RST} ").strip()
                hh, mm = (int(x) for x in raw.split(":"))
                cur["hour"], cur["minute"] = max(0, min(23, hh)), max(0, min(59, mm))
                cur["enabled"] = True
                status = f"Slot #{sel} time -> {cur['hour']:02d}:{cur['minute']:02d} ON (press [s] to save)."
            except Exception as exc:
                status = f"Invalid time: {exc}"
        elif k == "n":
            nxt = datetime.datetime.now() + datetime.timedelta(minutes=1)
            cur["hour"], cur["minute"], cur["enabled"], cur["week_bits"] = nxt.hour, nxt.minute, True, 0x00
            pkt = cmd_alarm(cur["hour"], cur["minute"], True, sel, 0x00, cur["mode"], cur["tone"], cur["volume"])
            status = f"Saved TEST alarm #{sel} -> {cur['hour']:02d}:{cur['minute']:02d} (tone #{cur['tone']}): " + _send_and_peek(conn, pkt)
        elif k == "d":
            idx = next((i for i, (b, _) in enumerate(WEEK_PRESETS) if b == cur["week_bits"]), -1)
            cur["week_bits"] = WEEK_PRESETS[(idx + 1) % len(WEEK_PRESETS)][0]
            status = f"Slot #{sel} repeat -> {_week_label(cur['week_bits'])} (press [s] to save)."
        elif k == "m":
            idx = next((i for i, (m, _) in enumerate(ALARM_MODES) if m == cur["mode"]), -1)
            cur["mode"] = ALARM_MODES[(idx + 1) % len(ALARM_MODES)][0]
            status = f"Slot #{sel} mode -> {_mode_label(cur['mode'])} (press [s] to save)."
        elif k == "+":
            cur["tone"] = (cur["tone"] % 15) + 1
            status = f"Slot #{sel} tone -> #{cur['tone']} (press [p] to preview or [s] to save)."
        elif k == "-":
            cur["tone"] = 15 if cur["tone"] <= 1 else cur["tone"] - 1
            status = f"Slot #{sel} tone -> #{cur['tone']} (press [p] to preview or [s] to save)."
        elif k == "p":
            status = f"Audition ROM tone #{cur['tone']} (0x40): " + _send_and_peek(conn, cmd_sleep_sound(tone=cur["tone"], enabled=True, volume=cur["volume"]))
        elif k == "o":
            status = "Stopped ROM tone (0x40): " + _send_and_peek(conn, cmd_sleep_sound(tone=cur["tone"], enabled=False, volume=cur["volume"]))
        elif k == "v":
            try:
                raw = input(f"  {CYAN}Enter alarm volume (0..100):{RST} ").strip()
                cur["volume"] = max(0, min(100, int(raw)))
                status = f"Slot #{sel} volume -> {cur['volume']}% (press [s] to save)."
            except Exception as exc:
                status = f"Invalid volume: {exc}"
        elif k == "s":
            pkt = cmd_alarm(cur["hour"], cur["minute"], cur["enabled"], sel, cur["week_bits"], cur["mode"], cur["tone"], cur["volume"])
            res = _send_and_peek(conn, pkt)
            alarms = _fetch_alarms(conn)
            status = f"Saved slot #{sel}! {res}"
        elif k == "r":
            alarms = _fetch_alarms(conn)
            status = "Refreshed all 10 alarm slots from Ditoo (0x42)."


def run_alarm_cli_menu(cfg: Optional[Dict[str, Any]] = None) -> None:
    """Standalone launcher for the Alarm & ROM Sound Manager."""
    cfg = cfg or load_config()
    mac = cfg["mac"]
    conn = DitooConnection(mac, brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
    print(f"{CYAN}📡 Connecting RFCOMM SPP ({mac})...{RST}", flush=True)
    conn.connect(ensure_bt_if_no_avrcp=True, has_avrcp_fn=lambda: bool(find_ditoo_avrcp_devices(mac)))
    try:
        run_alarm_submenu(conn)
    except KeyboardInterrupt:
        pass
    finally:
        conn.close()


LAMP_TYPES = [
    (0, "Plain Color (RGB)"),
    (1, "Rainbow Color Fade"),
    (2, "Red/Blue Bars (Grow Light)"),
    (3, "Solid Green (Anti-Mosquito)"),
    (4, "Warm Orange (Sleep)"),
]


def run_effects_submenu(conn: DitooConnection, brightness: int = 95) -> None:
    """Interactive submenu to test Ditoo 0x45 channels, Lamp Effects (0..4) & Visualizers."""
    viz_list = build_visualizer_cycle_list()
    color_i = 0
    viz_i = 0
    lamp_t = 0
    probe_ch = 0x05
    probe_sub = 0x00
    status = "Pick a Lamp Effect [1-5], Custom Anim [f], Visualizer [v], or probe 0x45!"
    w = 72

    while True:
        if sys.stdout.isatty():
            print("\033[2J\033[H", end="")
        cname, rgb = LAMP_PRESETS[color_i]
        next_vid, next_vname = viz_list[viz_i % len(viz_list)]
        print(f"{GOLD}╔{'═' * w}╗{RST}")
        print(f"{GOLD}║{RST} {BOLD}{MAGENTA}✨  D I T O O   D I S P L A Y   &   L A M P   E F F E C T S   (0x45){RST}")
        print(f"{GOLD}╠{'═' * w}╣{RST}")
        print(f"{GOLD}║{RST} {BOLD}{WHITE}Lighting / Lamp Effects (0x45 0x01):{RST}  Color = {CYAN}{cname}{RST} {SLATE}{rgb}{RST}")
        for idx, (lt_id, lt_name) in enumerate(LAMP_TYPES, start=1):
            mark = f"{GOLD}▶{RST}" if lt_id == lamp_t else " "
            print(f"{GOLD}║{RST}   {mark} {BOLD}{ORANGE}[{idx}]{RST} 💡 Type {lt_id}: {WHITE}{lt_name}{RST}")
        print(f"{GOLD}║{RST}     {BOLD}{CYAN}[c]{RST} 🎨 Cycle Lamp Color")
        print(f"{GOLD}╠{'═' * w}╣{RST}")
        print(f"{GOLD}║{RST} {BOLD}{WHITE}Other Native 0x45 Channels:{RST}")
        print(f"{GOLD}║{RST}   {BOLD}{GREEN}[f]{RST} 🎞️  Saved Custom 0x49 Animation {SLATE}(0x45 0x05){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{MAGENTA}[v]{RST} 🎵 Cycle Music Visualizer       {SLATE}(next: #{next_vid} {next_vname}, 0x45 0x04){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{CYAN}[k]{RST} ☁️  Cloud Channel                {SLATE}(0x45 0x02){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{GOLD}[p]{RST} 🧪 Send Probe 0x45 {probe_ch:02x} {probe_sub:02x}       {SLATE}([n]/[m] cycle ch/sub){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{SLATE}[b]{RST} ↩  Back to Explorer")
        print(f"{GOLD}╠{'═' * w}╣{RST}")
        print(f"{GOLD}║{RST} {SLATE}{status[:70]}{RST}")
        print(f"{GOLD}╚{'═' * w}╝{RST}")
        print(f"\n  {BOLD}{GOLD}▶ Effect cmd [1-5, c, f, v, k, p, n, m, b]:{RST} ", end="", flush=True)

        k = _read_key()
        print(k)
        if k in ("b", "q"):
            return
        elif k in ("1", "2", "3", "4", "5"):
            lamp_t = int(k) - 1
            lt_name = LAMP_TYPES[lamp_t][1]
            status = f"Lamp {lt_name} ({cname}): " + _send_and_peek(conn, cmd_lamp(rgb=rgb, brightness=brightness, lamp_type=lamp_t))
        elif k == "c":
            color_i = (color_i + 1) % len(LAMP_PRESETS)
            cname, rgb = LAMP_PRESETS[color_i]
            status = f"Lamp Color -> {cname}: " + _send_and_peek(conn, cmd_lamp(rgb=rgb, brightness=brightness, lamp_type=lamp_t))
        elif k == "f":
            status = "Saved 0x49 Anim (45 05): " + _send_and_peek(conn, build_packet(bytes([0x45, 0x05])))
        elif k == "k":
            status = "Cloud Channel (45 02): " + _send_and_peek(conn, build_packet(bytes([0x45, 0x02])))
        elif k == "v":
            viz_list = build_visualizer_cycle_list()
            vid, vname = viz_list[viz_i % len(viz_list)]
            viz_i = (viz_i + 1) % len(viz_list)
            status = f"Visualizer #{vid} ({vname}): " + _send_and_peek(conn, cmd_visualizer_for_id(vid))
        elif k == "n":
            probe_ch = (probe_ch + 1) % 12
            status = f"Probe channel -> 0x45 0x{probe_ch:02x} 0x{probe_sub:02x} (press [p] to send)"
        elif k == "m":
            probe_sub = (probe_sub + 1) % 16
            status = f"Probe sub -> 0x45 0x{probe_ch:02x} 0x{probe_sub:02x} (press [p] to send)"
        elif k == "p":
            status = f"Probe 45 {probe_ch:02x} {probe_sub:02x}: " + _send_and_peek(conn, build_packet(bytes([0x45, probe_ch, probe_sub])))


def _read_key() -> str:
    if not sys.stdin.isatty():
        try:
            return input("Command: ").strip().lower()
        except EOFError:
            return "q"
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch in ("\x03", "\x04"):
            return "q"
        return ch.lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _send_and_peek(conn: DitooConnection, pkt: bytes) -> str:
    ok = conn.send_packet(pkt)
    if not ok:
        return "TX FAILED"
    time.sleep(0.08)
    rx = b""
    try:
        rx = conn.recv_chunk(512)
    except Exception:
        pass
    if rx:
        return f"TX {pkt.hex(' ')}  |  RX {rx.hex(' ')}"
    return f"TX {pkt.hex(' ')}"


def _render_explorer_banner() -> None:
    """Render Cyan/Teal/Violet RFCOMM Hardware Chip + block-art EXPLORER banner."""
    c = CYAN
    t = TEAL
    m = MINT
    v = VIOLET
    s = SLATE
    lines = [
        f"  {v}  ╷ ╷ ╷ ╷  {RST}  {BOLD}{c}█▀▀ █ █ █▀█ █   █▀█ █▀█ █▀▀ █▀█{RST}",
        f"  {t}╭─┴─┴─┴─┴─╮{RST}  {BOLD}{t}█▀▀ ▄▀▄ █▀▀ █   █ █ █▀▄ █▀▀ █▀▄{RST}",
        f"  {t}│{m} 0x45 ∿▲ {t}│{RST}  {BOLD}{m}▀▀▀ ▀ ▀ ▀   ▀▀▀ ▀▀▀ ▀ ▀ ▀▀▀ ▀ ▀{RST}",
        f"  {t}╰─┬─┬─┬─┬─╯{RST}  {BOLD}{v}RFCOMM SPP · HARDWARE HEX LAB{RST}  {s}NO APP{RST}",
        f"  {v}  ╵ ╵ ╵ ╵  {RST}  {s}Direct Divoom protocol: Clock · Lamp · Viz · Alarm{RST}",
    ]
    for ln in lines:
        print(ln)


def run_explorer(cfg: Optional[Dict[str, Any]] = None) -> None:
    """Interactive RFCOMM protocol explorer for Ditoo native features."""
    cfg = cfg or load_config()
    mac = cfg["mac"]

    conn = DitooConnection(mac, brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
    print(f"{CYAN}📡 Connecting RFCOMM SPP ({mac})...{RST}", flush=True)
    conn.connect(ensure_bt_if_no_avrcp=True, has_avrcp_fn=lambda: bool(find_ditoo_avrcp_devices(mac)))

    viz_list = build_visualizer_cycle_list()
    st = {
        "clock_i": 0,
        "viz_i": 0,
        "vj_i": 0,
        "lamp_i": 0,
        "bright": int(cfg["brightness"]),
        "vol": 10,
        "red": 0,
        "blue": 0,
        "last": "Connected! Pick any hardware command below.",
    }

    w = 66
    try:
        while True:
            if sys.stdout.isatty():
                print("\033[2J\033[H", end="")
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            next_vid, next_vname = viz_list[st["viz_i"] % len(viz_list)]
            _render_explorer_banner()
            print(f"{TEAL}╔{'═' * w}{RST}")
            print(f"{TEAL}║{RST}   {BOLD}{MINT}[t]{RST} 🕒 {BOLD}{WHITE}Sync Ditoo Clock to Host Time{RST} {SLATE}({now_str}, 0x18){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{CYAN}[c]{RST} 🕰️  {WHITE}Cycle Clock Style{RST} {SLATE}(next: {CLOCK_STYLES[st['clock_i']][1]}, 0x45 00){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{VIOLET}[v]{RST} 🎵 {WHITE}Cycle Native Music Visualizer{RST} {SLATE}(#{next_vid} {next_vname}, 0x45 04){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{CYAN}[j]{RST} ✨ {WHITE}Display & Lamp Effects Submenu{RST} {SLATE}(0x45 Lamp 0..4 / Probe){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{MINT}[l]{RST} 💡 {WHITE}Quick Cycle RGB Mood Lamp{RST} {SLATE}(next: {LAMP_PRESETS[st['lamp_i']][0]}, 0x45 01){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{VIOLET}[s]{RST} 🏆 {WHITE}Set Scoreboard (Red vs Blue){RST} {SLATE}({st['red']}:{st['blue']}, 0x45 06){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{CYAN}[w]{RST} 🌡️  {WHITE}Push Weather & Temperature{RST} {SLATE}(0x5F){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{MINT}[a]{RST} ⏰ {WHITE}Set / Disable Hardware Alarm{RST} {SLATE}(0x43, slots 0..9){RST}")
            print(f"{TEAL}║{RST}   {BOLD}{CYAN}[k]/[o]{RST} ⌨️  {WHITE}Keyboard LEDs Next / Toggle{RST} {SLATE}(0x23){RST}")
            print(f"{TEAL}╠{'═' * w}{RST}")
            print(f"{TEAL}║{RST}   {BOLD}{CYAN}[+]/[-]{RST} 🔊 Volume ({st['vol']}/16)    {BOLD}{MINT}[u]/[d]{RST} ☀️  Brightness ({st['bright']}%)")
            print(f"{TEAL}║{RST}   {BOLD}{VIOLET}[x]{RST}     🧪 Send Raw Hex Payload   {BOLD}{RED}[q]{RST}     ✖  Quit")
            print(f"{TEAL}╠{'═' * w}{RST}")
            print(f"{TEAL}║{RST} {CYAN}Last:{RST} {WHITE}{st['last'][:59]}{RST}")
            print(f"{TEAL}╚{'═' * w}{RST}")
            print(f"\n  {BOLD}{CYAN}▶ Press key [t, c, v, j, l, s, w, a, k, o, +, -, u, d, x, q]:{RST} ", end="", flush=True)

            k = _read_key()
            print(k)
            if k == "q":
                break
            elif k == "t":
                r1 = _send_and_peek(conn, cmd_set_datetime())
                time.sleep(0.08)
                cid, cname = CLOCK_STYLES[st["clock_i"]]
                _send_and_peek(conn, cmd_clock(clock_type=cid, show_time=True, show_temp=False))
                st["last"] = f"Synced RTC -> {now_str} ({cname}) | {r1}"
            elif k == "c":
                cid, cname = CLOCK_STYLES[st["clock_i"]]
                st["clock_i"] = (st["clock_i"] + 1) % len(CLOCK_STYLES)
                st["last"] = f"Clock -> {cname}: " + _send_and_peek(conn, cmd_clock(clock_type=cid, show_time=True, show_temp=False))
            elif k == "v":
                viz_list = build_visualizer_cycle_list()
                vid, vname = viz_list[st["viz_i"] % len(viz_list)]
                st["viz_i"] = (st["viz_i"] + 1) % len(viz_list)
                st["last"] = f"Visualizer #{vid} ({vname}): " + _send_and_peek(conn, cmd_visualizer_for_id(vid))
            elif k == "j":
                run_effects_submenu(conn, brightness=st["bright"])
                st["last"] = "Returned from Display & Lamp Effects Submenu."
            elif k == "l":
                lname, rgb = LAMP_PRESETS[st["lamp_i"]]
                st["lamp_i"] = (st["lamp_i"] + 1) % len(LAMP_PRESETS)
                st["last"] = f"Lamp -> {lname}: " + _send_and_peek(conn, cmd_lamp(rgb=rgb, brightness=st["bright"]))
            elif k == "s":
                try:
                    raw = input(f"  {CYAN}Enter 'red blue' (e.g. 42 7):{RST} ").strip()
                    parts = raw.split()
                    if len(parts) == 2:
                        st["red"], st["blue"] = int(parts[0]), int(parts[1])
                        r1 = _send_and_peek(conn, cmd_scoreboard(st["red"], st["blue"]))
                        time.sleep(0.05)
                        r2 = _send_and_peek(conn, cmd_scoreboard_tool(st["red"], st["blue"]))
                        st["last"] = f"Score {st['red']}:{st['blue']}: {r2 or r1}"
                except Exception as exc:
                    st["last"] = f"Invalid score: {exc}"
            elif k == "w":
                try:
                    print("  Weather codes: " + ", ".join(f"{c}={n}" for c, n in WEATHER_TYPES))
                    raw = input(f"  {CYAN}Enter 'temp_c code' (e.g. 21 1):{RST} ").strip()
                    parts = raw.split()
                    if len(parts) >= 1:
                        temp_c = int(parts[0])
                        wtype = int(parts[1]) if len(parts) > 1 else 1
                        st["last"] = f"Weather {temp_c}C (#{wtype}): " + _send_and_peek(conn, cmd_weather(temp_c, wtype))
                except Exception as exc:
                    st["last"] = f"Invalid weather: {exc}"
            elif k == "a":
                run_alarm_submenu(conn)
                st["last"] = "Returned from Alarm & ROM Sound Manager."
            elif k == "k":
                st["last"] = "Keyboard LED Next: " + _send_and_peek(conn, cmd_keyboard("next"))
            elif k == "o":
                st["last"] = "Keyboard LED Toggle: " + _send_and_peek(conn, cmd_keyboard("toggle"))
            elif k == "+":
                st["vol"] = min(16, st["vol"] + 1)
                st["last"] = f"Volume {st['vol']}/16: " + _send_and_peek(conn, cmd_volume(st["vol"]))
            elif k == "-":
                st["vol"] = max(0, st["vol"] - 1)
                st["last"] = f"Volume {st['vol']}/16: " + _send_and_peek(conn, cmd_volume(st["vol"]))
            elif k == "u":
                st["bright"] = min(100, st["bright"] + 15)
                st["last"] = f"Brightness {st['bright']}%: " + _send_and_peek(conn, cmd_brightness(st["bright"]))
            elif k == "d":
                st["bright"] = max(5, st["bright"] - 15)
                st["last"] = f"Brightness {st['bright']}%: " + _send_and_peek(conn, cmd_brightness(st["bright"]))
            elif k == "x":
                try:
                    raw = input(f"  {MAGENTA}Payload hex bytes (e.g. 45 04 02):{RST} ").strip()
                    if raw:
                        payload = bytes.fromhex(raw)
                        st["last"] = _send_and_peek(conn, build_packet(payload))
                except Exception as exc:
                    st["last"] = f"Hex error: {exc}"
    except KeyboardInterrupt:
        pass
    finally:
        conn.close()
        print(f"\n{SLATE}🔬 Explorer disconnected cleanly.{RST}", flush=True)
