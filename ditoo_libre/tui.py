"""TrueColor ANSI interactive launcher menu for ditoo-libre."""
from __future__ import annotations

import shutil
import subprocess
import sys
import termios
import tty
from typing import Any, Dict, Tuple

RST = "\033[0m"
BOLD = "\033[1m"
GOLD = "\033[38;2;250;204;21m"
ORANGE = "\033[38;2;255;107;53m"
CYAN = "\033[38;2;56;189;248m"
TEAL = "\033[38;2;20;184;166m"
GREEN = "\033[38;2;34;197;94m"
MAGENTA = "\033[38;2;192;132;252m"
RED = "\033[38;2;251;113;133m"
SLATE = "\033[38;2;148;163;184m"
WHITE = "\033[38;2;241;245;249m"


def _check_bt_connected(mac: str) -> Tuple[bool, str]:
    if not shutil.which("bluetoothctl"):
        return False, mac
    try:
        out = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True, timeout=1.5).stdout
        connected = "Connected: yes" in out
        name = mac
        for ln in out.splitlines():
            if "Name:" in ln:
                name = ln.split("Name:", 1)[1].strip()
                break
        return connected, name
    except Exception:
        return False, mac


def _read_key() -> str:
    if not sys.stdin.isatty():
        try:
            return input("Select: ").strip().lower()
        except EOFError:
            return "q"
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch in ("\x03", "\x04"):
            return "q"
        if ch in ("\r", "\n"):
            return "enter"
        return ch.lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _render_banner() -> None:
    d, g, o, r, m, s, w = CYAN, GOLD, ORANGE, RED, MAGENTA, SLATE, WHITE
    lines = [
        f"  {d}╭─────────╮{RST}    {BOLD}{g}█▀▄ █ ▀█▀ █▀█ █▀█{RST}   {BOLD}{CYAN}L I B R E{RST}",
        f"  {d}│{RST} {g}▀{o}▄{r}███{o}▄{g}▀ {d}│{RST}    {BOLD}{o}█ █ █  █  █ █ █ █{RST}   {s}NO PHONE APP · RFCOMM CH.1{RST}",
        f"  {d}│{RST} {o}▄{r}█{w}●{r}██{o}▄{g}▀ {d}│{RST}{w}─●{RST}  {BOLD}{r}▀▀  ▀  ▀  ▀▀▀ ▀▀▀{RST}   {m}16×16 PIXELS · C64 · SID{RST}",
        f"  {d}├─────────┤{RST}{s} │{RST}  {s}Open-source Linux Divoom Ditoo Interface{RST}",
        f"  {d}│{RST}{s}[◀][−][▶]{d}│{RST}{s}─╯{RST}  {s}Clock · Alarms · Lamp · Pixel Studio · Games{RST}",
        f"  {d}╰─────────╯{RST}",
    ]
    for ln in lines:
        print(ln)


def run_launcher_menu(cfg: Dict[str, Any], callbacks: Dict[str, Any]) -> int:
    w = 66
    while True:
        if sys.stdout.isatty():
            print("\033[2J\033[H", end="")
        bt_ok, bt_name = _check_bt_connected(cfg["mac"])
        bt_badge = f"{GREEN}● {bt_name}{RST}" if bt_ok else f"{RED}○ {bt_name}{RST}"

        _render_banner()
        print(f"{GOLD}╔{'═' * w}{RST}")
        print(f"{GOLD}║{RST} {BOLD}{WHITE}DEVICE{RST}  📡 BT {bt_badge}  {SLATE}({cfg['mac']}){RST}  🌐 {CYAN}:{cfg['web_port']}/simple{RST}")
        print(f"{GOLD}╠{'═' * w}{RST}")
        print(f"{GOLD}║{RST}   {BOLD}{CYAN}[1]{RST} 🔬 {BOLD}{WHITE}Hardware Protocol Explorer{RST} {SLATE}(Clock, Viz, Lamp, Weather, Hex){RST} {GOLD}★{RST}")
        print(f"{GOLD}║{RST}   {BOLD}{GREEN}[2]{RST} 🎮 {WHITE}Playable C64 Bruce Lee Game{RST} {SLATE}(Ditoo Buttons + 1984 SID){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{MAGENTA}[3]{RST} 🎨 {WHITE}16×16 Pixel Studio & Live Mirror{RST} {SLATE}(http://127.0.0.1:{cfg['web_port']}){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{ORANGE}[4]{RST} ⏰ {WHITE}10-Slot Hardware Alarm Manager{RST} {SLATE}(15 Built-in ROM Tones){RST}")
        print(f"{GOLD}║{RST}   {BOLD}{GOLD}[5]{RST} 💾 {WHITE}Upload Standalone 0x49 Loop{RST} {SLATE}(Bruce Fight / Starfield / Dingir){RST}")
        print(f"{GOLD}╠{'═' * w}{RST}")
        print(f"{GOLD}║{RST}   {BOLD}{GREEN}[c]{RST} 🕒 Sync Clock Now        {BOLD}{CYAN}[b]{RST} 🔵 Mode -> Bluetooth")
        print(f"{GOLD}║{RST}   {BOLD}{MAGENTA}[s]{RST} 💾 Mode -> MicroSD       {BOLD}{GOLD}[d]{RST} 🩺 System Doctor    {BOLD}{RED}[q]{RST} ✖ Quit")
        print(f"{GOLD}╚{'═' * w}{RST}")
        print(f"\n  {BOLD}{GOLD}▶ Press a key [1-5, c, b, s, d, q] (Enter = Explorer):{RST} ", end="", flush=True)

        k = _read_key()
        print("1" if k == "enter" else k)
        print()
        if k == "q":
            return 0
        try:
            if k in ("1", "enter"):
                callbacks["explore"]()
                return 0
            if k == "2":
                callbacks["bruce"]()
                return 0
            if k == "3":
                callbacks["studio"]()
                return 0
            if k == "4":
                callbacks["alarm"]()
                return 0
            if k == "5":
                presets = ["bruce-fight", "starfield", "dingir", "bruce", "ninja", "yamo"]
                print(f"{GOLD}Presets:{RST} " + "  ".join(f"{CYAN}[{i+1}]{RST} {p}" for i, p in enumerate(presets)))
                p_raw = input("Pick 1-6 (default 1 = bruce-fight): ").strip() or "1"
                idx = max(0, min(len(presets) - 1, int(p_raw) - 1)) if p_raw.isdigit() else 0
                callbacks["upload"](presets[idx])
                input(f"\n{SLATE}Press Enter to return to menu...{RST}")
            elif k == "c":
                callbacks["clock"]()
                input(f"\n{SLATE}Press Enter to return to menu...{RST}")
            elif k == "b":
                callbacks["mode"]("bt")
                input(f"\n{SLATE}Press Enter to return to menu...{RST}")
            elif k == "s":
                callbacks["mode"]("sd")
                input(f"\n{SLATE}Press Enter to return to menu...{RST}")
            elif k == "d":
                callbacks["doctor"]()
                input(f"\n{SLATE}Press Enter to return to menu...{RST}")
        except (ValueError, ConnectionError, RuntimeError) as exc:
            print(f"\n\033[38;2;255;46;85m❌ {exc}\033[0m")
            input(f"\n{SLATE}Press Enter to return to menu...{RST}")
