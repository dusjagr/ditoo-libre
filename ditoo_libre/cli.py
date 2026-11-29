"""Unified CLI entrypoint: `ditoo-libre explore|bruce|studio|clock|alarm|upload|mode|doctor`."""
from __future__ import annotations

import argparse
import select
import shutil
import socket
import subprocess
import sys
import time

from .config import AUDIO_DIR, SPRITES_DIR, load_config
from .core.hub import DitooHub
from .core.inputs import find_ditoo_avrcp_devices
from .core.protocol import (
    DitooConnection,
    cmd_alarm,
    cmd_channel,
    cmd_clock,
    cmd_set_datetime,
    cmd_volume,
    connect_channel_1,
)
from .modes.bruce_game import run_bruce_game
from .modes.explorer import run_alarm_cli_menu, run_explorer
from .modes.uploader import upload_default_loop
from .tui import run_launcher_menu


def cmd_mode(cfg, target: str) -> int:
    s = connect_channel_1(cfg["mac"])
    try:
        if target.lower() in ("sd", "tf", "sd5"):
            s.sendall(cmd_volume(12))
            time.sleep(0.12)
        pkt = cmd_channel(target)
        print(f"Sending mode switch '{target}' -> {pkt.hex(' ')}", flush=True)
        s.sendall(pkt)
        r, _, _ = select.select([s], [], [], 1.0)
        if r:
            print(f"Ditoo replied: {s.recv(256).hex(' ')}", flush=True)
    finally:
        s.close()
    return 0


def cmd_clock_sync(cfg) -> int:
    s = connect_channel_1(cfg["mac"])
    try:
        pkt_t = cmd_set_datetime()
        s.sendall(pkt_t)
        time.sleep(0.1)
        s.sendall(cmd_clock(clock_type=0, show_time=True, show_temp=False))
        print(f"🕒 Synced Ditoo clock to host time! ({pkt_t.hex(' ')})", flush=True)
    finally:
        s.close()
    return 0


def cmd_doctor(cfg) -> int:
    ok_all = True

    def check(label: str, passed: bool, detail: str) -> None:
        nonlocal ok_all
        if not passed:
            ok_all = False
        print(f"{'✅' if passed else '❌'} {label:<24} {detail}")

    print("=== 🩺 ditoo-libre System Doctor ===")
    check("Python AF_BLUETOOTH", hasattr(socket, "AF_BLUETOOTH"), f"{sys.executable} ({sys.version.split()[0]})")
    try:
        import PIL  # type: ignore  # noqa: F401
        check("Pillow (PIL)", True, "Installed")
    except Exception:
        check("Pillow (PIL)", False, "Missing — install python3-pil")

    s_cnt = len(list(SPRITES_DIR.glob("*.gif")))
    sid_ok = (AUDIO_DIR / "c64_bruce_lee_sid.wav").exists()
    check("Bundled Assets", s_cnt >= 7 and sid_ok, f"{s_cnt} C64 sprite GIFs, SID WAV={'OK' if sid_ok else 'missing'}")

    player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
    check("Linux Audio Player", bool(player), player or "None found (install pipewire-audio / pulseaudio-utils)")

    avrcp = find_ditoo_avrcp_devices(cfg["mac"])
    print(f"ℹ️  {'AVRCP Input Devices':<24} {avrcp if avrcp else '(not attached — optional, needed for ◀/▶/Lever)'}")

    if not cfg["mac"]:
        check("Bluetooth Device", False, "No paired Ditoo found — pair 'Ditoo-audio' via bluetoothctl or set DITOO_MAC / --mac")
    elif shutil.which("bluetoothctl"):
        res = subprocess.run(["bluetoothctl", "info", cfg["mac"]], capture_output=True, text=True, timeout=3)
        conn_line = [ln.strip() for ln in res.stdout.splitlines() if "Connected:" in ln or "Name:" in ln]
        bt_detail = " | ".join(conn_line) if conn_line else f"{cfg['mac']} not paired/visible"
        print(f"ℹ️  {'Bluetooth Device':<24} {bt_detail}")

    return 0 if ok_all else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ditoo-libre", description="Open-source Linux RFCOMM & 16x16 Pixel Interface for Divoom Ditoo")
    parser.add_argument("--config", default=None, help="Optional path to custom config.json")
    parser.add_argument("--mac", default=None, help="Override Ditoo Bluetooth MAC address")
    sub = parser.add_subparsers(dest="cmd", required=False)

    sub.add_parser("menu", help="Open interactive TrueColor TUI launcher (default)")
    sub.add_parser("explore", help="Interactive RFCOMM Protocol Explorer (Clock, Lamp, Viz, Scoreboard, Weather, Hex)")

    p_bruce = sub.add_parser("bruce", help="Play interactive 16x16 C64 Bruce Lee game with Ditoo buttons & 1984 SID music")
    p_bruce.add_argument("--no-music", action="store_true", help="Start with C64 SID music muted")

    sub.add_parser("studio", help="Start 16x16 Pixel Studio & Live Simple Mirror web server (:5004)")
    sub.add_parser("clock", help="One-shot sync Ditoo RTC to host time (0x18) and display Clock")

    p_alarm = sub.add_parser("alarm", help="Open interactive 10-slot Alarm Manager or set HH:MM / 'off'")
    p_alarm.add_argument("time", nargs="?", default=None, help="HH:MM (24h), 'off', or omit for interactive menu")
    p_alarm.add_argument("--slot", type=int, default=0, choices=range(0, 10), metavar="0-9")
    p_alarm.add_argument("--once", action="store_true")
    p_alarm.add_argument("--mode", type=int, default=2, help="2=Built-in Sound, 0=Visual Only, 3=MicroSD")
    p_alarm.add_argument("--tone", type=int, default=1, help="Built-in ROM tone 1..15")
    p_alarm.add_argument("--vol", type=int, default=80, help="Alarm volume 0..100")

    p_up = sub.add_parser("upload", help="Upload standalone multi-frame 0x49 animation loop to Ditoo")
    p_up.add_argument(
        "--preset",
        default="bruce-fight",
        choices=["dingir", "bruce", "bruce-fight", "bruce-run", "bruce-climb", "ninja", "yamo", "starfield"],
    )

    p_mode = sub.add_parser("mode", help="Switch Ditoo audio source over RFCOMM")
    p_mode.add_argument("target", choices=["bt", "sd", "sd5"])

    sub.add_parser("doctor", help="Verify Python AF_BLUETOOTH, Pillow, audio player & Bluetooth")

    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    if args.mac:
        cfg["mac"] = args.mac

    def _start_studio() -> None:
        conn = DitooConnection(cfg["mac"], brightness=int(cfg["brightness"]))
        hub = DitooHub(conn, host=cfg["web_host"], port=int(cfg["web_port"]), mode_name="studio")
        hub.serve_forever()
        conn.close()

    if args.cmd in (None, "menu"):
        return run_launcher_menu(cfg, {
            "explore": lambda: run_explorer(cfg),
            "bruce": lambda: run_bruce_game(cfg, enable_music=True),
            "studio": _start_studio,
            "alarm": lambda: run_alarm_cli_menu(cfg),
            "upload": lambda preset: upload_default_loop(cfg, preset=preset),
            "clock": lambda: cmd_clock_sync(cfg),
            "mode": lambda target: cmd_mode(cfg, target),
            "doctor": lambda: cmd_doctor(cfg),
        })

    if args.cmd == "explore":
        run_explorer(cfg)
        return 0
    if args.cmd == "bruce":
        run_bruce_game(cfg, enable_music=not args.no_music)
        return 0
    if args.cmd == "studio":
        _start_studio()
        return 0
    if args.cmd == "clock":
        return cmd_clock_sync(cfg)
    if args.cmd == "alarm":
        if args.time is None:
            run_alarm_cli_menu(cfg)
            return 0
        s = connect_channel_1(cfg["mac"])
        try:
            if args.time.lower() == "off":
                pkt = cmd_alarm(0, 0, enabled=False, slot=args.slot)
                s.sendall(pkt)
                print(f"⏰ Disabled Ditoo alarm slot #{args.slot} ({pkt.hex(' ')})", flush=True)
            else:
                hh, mm = (int(x) for x in args.time.split(":"))
                pkt = cmd_alarm(
                    hh, mm,
                    enabled=True,
                    slot=args.slot,
                    week_bits=0x00 if args.once else 0x7F,
                    mode=args.mode,
                    tone=args.tone,
                    volume=args.vol,
                )
                s.sendall(pkt)
                print(f"⏰ Set alarm slot #{args.slot} -> {hh:02d}:{mm:02d} (mode={args.mode}, tone={args.tone}, vol={args.vol})", flush=True)
        finally:
            s.close()
        return 0
    if args.cmd == "upload":
        upload_default_loop(cfg, preset=args.preset)
        return 0
    if args.cmd == "mode":
        return cmd_mode(cfg, args.target)
    if args.cmd == "doctor":
        return cmd_doctor(cfg)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
