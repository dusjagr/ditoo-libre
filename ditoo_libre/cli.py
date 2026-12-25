"""Unified CLI entrypoint: `ditoo-libre explore|bruce|studio|clock|alarm|upload|mode|doctor`."""
from __future__ import annotations

import argparse
import select
import shutil
import socket
import subprocess
import sys
import threading
import time

from .config import AUDIO_DIR, SPRITES_DIR, detect_device_name, load_config
from .core.hub import DitooHub
from .core.inputs import AVRCP_KEYCODES, AvrcpWatcher, RfcommButtonParser, find_ditoo_avrcp_devices
from .core.protocol import (
    DitooConnection,
    activate_bluez_audio_sink,
    cmd_alarm,
    cmd_brightness,
    cmd_channel,
    cmd_clock,
    cmd_set_datetime,
    cmd_volume,
    connect_spp,
    ensure_classic_audio_profile,
    find_bluez_sink,
    parse_packets,
    resolve_spp_channel,
)
from .modes.bruce_game import run_bruce_game
from .modes.explorer import run_alarm_cli_menu, run_explorer
from .modes.uploader import upload_default_loop, upload_sound_reactive_loop
from .tui import run_launcher_menu


def cmd_mode(cfg, target: str) -> int:
    s, _ = connect_spp(cfg["mac"], channel=int(cfg.get("channel", 0)))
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


def cmd_audio(cfg, watch: bool = False) -> int:
    """Attach Classic BT A2DP Sink for DitooPro, or watch BlueZ for BLE-only connects."""
    target_mac = str(cfg.get("mac") or "").strip().upper()

    def _promote_audio(mac: str, retry_on_ble: bool = False) -> bool:
        existing = find_bluez_sink(mac)
        if existing:
            activate_bluez_audio_sink(mac)
            print(f"🔊 BT audio active & default sink: {existing}", flush=True)
            return True
        ok = ensure_classic_audio_profile(mac, set_default_sink=True, wait_s=3.0, retry_on_ble=retry_on_ble)
        sink = find_bluez_sink(mac)
        if ok and sink:
            print(f"🔊 Attached & activated BT audio sink: {sink}", flush=True)
            return True
        print(f"⚠️  A2DP audio not ready for {mac} (held by another host or speaker sleeping)", flush=True)
        return False

    if not watch:
        if not target_mac:
            print("❌ No Ditoo Bluetooth MAC found — pass --mac or pair DitooPro-Audio first", file=sys.stderr)
            return 1
        return 0 if _promote_audio(target_mac, retry_on_ble=True) else 1

    import dbus  # type: ignore
    import dbus.mainloop.glib  # type: ignore
    from gi.repository import GLib  # type: ignore

    dbus.mainloop.glib.threads_init()
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    cooldown_lock = threading.Lock()
    last_attempt: dict[str, float] = {}

    def _is_ditoo_device(props: dict, dev_mac: str) -> bool:
        label = f"{props.get('Name', '')} {props.get('Alias', '')}".lower()
        return ("ditoo" in label and "ditoo-light" not in label) or bool(target_mac and dev_mac == target_mac)

    def _trigger_async(dev_mac: str, delay_s: float = 0.25) -> None:
        now = time.monotonic()
        with cooldown_lock:
            if now - last_attempt.get(dev_mac, 0.0) < 4.0:
                return
            last_attempt[dev_mac] = now

        def _worker() -> None:
            if delay_s > 0:
                time.sleep(delay_s)
            _promote_audio(dev_mac, retry_on_ble=False)

        threading.Thread(target=_worker, daemon=True).start()

    def _mac_from_path(obj_path: str) -> str:
        tail = obj_path.rsplit("/", 1)[-1]
        if tail.startswith("dev_") and len(tail) == 21:
            return tail[4:].replace("_", ":").upper()
        return ""

    def _on_props_changed(interface, changed, _invalidated, path=None):
        if interface != "org.bluez.Device1" or not path:
            return
        if "Connected" in changed and not bool(changed["Connected"]):
            disc_mac = _mac_from_path(str(path))
            if disc_mac:
                with cooldown_lock:
                    last_attempt.pop(disc_mac, None)
            return
        if not bool(changed.get("Connected")) and not bool(changed.get("ServicesResolved")):
            return
        try:
            props_iface = dbus.Interface(bus.get_object("org.bluez", path), "org.freedesktop.DBus.Properties")
            props = props_iface.GetAll("org.bluez.Device1")
        except Exception:
            return
        dev_mac = str(props.get("Address", "")).strip().upper()
        if not dev_mac or not _is_ditoo_device(props, dev_mac):
            return
        if bool(changed.get("ServicesResolved")) and not bool(changed.get("Connected")) and find_bluez_sink(dev_mac):
            activate_bluez_audio_sink(dev_mac)
            return
        print(f"📡 Ditoo connected ({dev_mac}) — verifying A2DP audio sink…", flush=True)
        _trigger_async(dev_mac, delay_s=0.25)

    bus.add_signal_receiver(
        _on_props_changed,
        dbus_interface="org.freedesktop.DBus.Properties",
        signal_name="PropertiesChanged",
        bus_name="org.bluez",
        path_keyword="path",
    )

    try:
        mgr = dbus.Interface(bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager")
        for _obj_path, ifaces in mgr.GetManagedObjects().items():
            props = ifaces.get("org.bluez.Device1")
            if not props or not bool(props.get("Connected")):
                continue
            dev_mac = str(props.get("Address", "")).strip().upper()
            if dev_mac and _is_ditoo_device(props, dev_mac) and not find_bluez_sink(dev_mac):
                _trigger_async(dev_mac, delay_s=0.25)
    except Exception:
        pass

    print("🎧 Watching BlueZ for Ditoo / DitooPro BLE-only connects (auto-attaching A2DP audio)…", flush=True)
    loop = GLib.MainLoop()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_clock_sync(cfg) -> int:
    s, _ = connect_spp(cfg["mac"], channel=int(cfg.get("channel", 0)))
    try:
        pkt_t = cmd_set_datetime()
        s.sendall(pkt_t)
        time.sleep(0.1)
        s.sendall(cmd_clock(clock_type=0, show_time=True, show_temp=False))
        print(f"🕒 Synced Ditoo clock to host time! ({pkt_t.hex(' ')})", flush=True)
    finally:
        s.close()
    return 0


def cmd_buttons(cfg, duration: float = 0.0) -> int:
    """Sniff raw RFCOMM + AVRCP physical button events from Ditoo/DitooPro."""
    mac = cfg["mac"]
    s, ch = connect_spp(mac, channel=int(cfg.get("channel", 0)))
    stop_event = threading.Event()
    avrcp = None
    try:
        s.sendall(cmd_brightness(int(cfg["brightness"])))
        r_init, _, _ = select.select([s], [], [], 0.25)
        if r_init:
            init_rx = s.recv(1024)
            if init_rx:
                print(f"[INIT RX] {init_rx.hex(' ')}", flush=True)

        avrcp = AvrcpWatcher(
            mac,
            on_action=lambda _act: None,
            stop_event=stop_event,
            on_raw_key=lambda code, val: print(
                f"[AVRCP] code={code} val={val} mapped={AVRCP_KEYCODES.get(code, 'UNKNOWN')}",
                flush=True,
            ),
        )
        avrcp.start()

        parser = RfcommButtonParser()
        raw_buf = bytearray()
        print(
            f"👂 Sniffing RFCOMM Ch.{ch} + AVRCP on {mac}... Press buttons on Ditoo/DitooPro (Ctrl+C to stop).",
            flush=True,
        )
        deadline = time.monotonic() + duration if duration > 0 else None
        while not stop_event.is_set():
            if deadline is not None and time.monotonic() >= deadline:
                break
            r, _, _ = select.select([s], [], [], 0.2)
            if not r:
                continue
            chunk = s.recv(1024)
            if not chunk:
                print("🔌 RFCOMM EOF", flush=True)
                break
            print(f"[RFCOMM RAW] {chunk.hex(' ')}", flush=True)
            raw_buf.extend(chunk)
            for pkt in parse_packets(raw_buf):
                print(f"[RFCOMM PKT] payload={pkt[3:-3].hex(' ')}", flush=True)
            for ev, val in parser.feed(chunk, has_avrcp=False):
                print(f"[RFCOMM MAPPED] event={ev} val={val!r}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        if avrcp is not None:
            avrcp.reopen_all()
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
        check(
            "Bluetooth Device",
            False,
            "No paired Ditoo found — pair 'Ditoo-audio' or 'DitooPro-Audio' via bluetoothctl or set DITOO_MAC / --mac",
        )
    else:
        dev_name = detect_device_name(cfg["mac"])
        spp_ch = resolve_spp_channel(cfg["mac"], int(cfg.get("channel", 0)), device_name=dev_name)
        bt_detail = f"{cfg['mac']} ({dev_name or 'unknown'})"
        if shutil.which("bluetoothctl"):
            res = subprocess.run(["bluetoothctl", "info", cfg["mac"]], capture_output=True, text=True, timeout=3)
            conn_line = [ln.strip() for ln in res.stdout.splitlines() if "Connected:" in ln or "Name:" in ln]
            if conn_line:
                bt_detail = f"{cfg['mac']} | " + " | ".join(conn_line)
            else:
                bt_detail = f"{cfg['mac']} not paired/visible"
        print(f"ℹ️  {'Bluetooth Device':<24} {bt_detail}")
        print(f"ℹ️  {'RFCOMM SPP Channel':<24} Channel {spp_ch} ({'explicit' if int(cfg.get('channel', 0)) > 0 else 'auto/SDP'})")
        if shutil.which("pactl"):
            cards = subprocess.run(["pactl", "list", "cards", "short"], capture_output=True, text=True, timeout=3).stdout
            card_id = f"bluez_card.{cfg['mac'].upper().replace(':', '_')}"
            if card_id in cards:
                print(f"✅ {'Bluetooth Audio Sink':<24} {card_id}")
            elif "Connected: yes" in bt_detail:
                print(f"ℹ️  {'Bluetooth Audio Sink':<24} Not attached yet (may be BLE-only; ditoo-libre auto-attaches A2DP on connect)")

    return 0 if ok_all else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ditoo-libre", description="Open-source Linux RFCOMM & 16x16 Pixel Interface for Divoom Ditoo")
    parser.add_argument("--config", default=None, help="Optional path to custom config.json")
    parser.add_argument("--mac", default=None, help="Override Ditoo Bluetooth MAC address")
    parser.add_argument("--channel", type=int, default=None, help="Override RFCOMM SPP channel (0=auto via SDP; Ditoo=1, DitooPro=2)")
    parser.add_argument("--host", default=None, help="Override web server bind host (e.g. 0.0.0.0 for LAN/phone access)")
    sub = parser.add_subparsers(dest="cmd", required=False)

    sub.add_parser("menu", help="Open interactive TrueColor TUI launcher (default)")
    sub.add_parser("explore", help="Interactive RFCOMM Protocol Explorer (Clock, Lamp, Viz, Scoreboard, Weather, Hex)")

    p_bruce = sub.add_parser("bruce", help="Play interactive 16x16 C64 Bruce Lee game with Ditoo buttons & 1984 SID music")
    p_bruce.add_argument("--no-music", action="store_true", help="Start with C64 SID music muted")

    sub.add_parser("studio", help="Start 16x16 Pixel Studio & Live Simple Mirror web server (:5004)")
    sub.add_parser("vj", help="Start live microphone FFT & generative VJ Deck (:5004/vj)")
    sub.add_parser("xmas", help="Start cozy audio-reactive Xmas Deck (:5004/xmas)")

    p_kitt = sub.add_parser("kitt", help="Start live audio-reactive Knight Rider K.I.T.T. Voice Box (:5004/kitt)")
    p_kitt.add_argument("--source", default="bt", choices=["bt", "mic", "demo"], help="Audio source (default: bt)")
    p_kitt.add_argument("--mode", default="dynamic", choices=["dynamic", "normal", "auto", "pursuit"], help="Cruise indicator mode")
    p_kitt.add_argument("--gain", type=float, default=1.35, help="Audio sensitivity gain (default: 1.35)")

    sub.add_parser("clock", help="One-shot sync Ditoo RTC to host time (0x18) and display Clock")

    p_alarm = sub.add_parser("alarm", help="Open interactive 10-slot Alarm Manager or set HH:MM / 'off'")
    p_alarm.add_argument("time", nargs="?", default=None, help="HH:MM (24h), 'off', or omit for interactive menu")
    p_alarm.add_argument("--slot", type=int, default=0, choices=range(0, 10), metavar="0-9")
    p_alarm.add_argument("--once", action="store_true")
    p_alarm.add_argument("--mode", type=int, default=2, help="2=Built-in Sound, 0=Visual Only, 3=MicroSD")
    p_alarm.add_argument("--tone", type=int, default=1, help="Built-in ROM tone 1..15")
    p_alarm.add_argument("--vol", type=int, default=80, help="Alarm volume 0..100")

    p_up = sub.add_parser("upload", help="Upload standalone multi-frame 0x49 or 0xB7 sound-reactive animation to Ditoo")
    p_up.add_argument(
        "--preset",
        default="bruce-fight",
        choices=[
            "dingir", "bruce", "bruce-fight", "bruce-run", "bruce-climb", "ninja", "yamo",
            "starfield", "kawaii-slugs", "reactive-pulse", "kitt",
            "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
            "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
        ],
    )
    p_up.add_argument(
        "--sound-reactive",
        action="store_true",
        help="Upload as standalone 0xB7 sound-reactive visualizer (default slot 2 -> viz #13)",
    )
    p_up.add_argument(
        "--slot",
        type=int,
        default=2,
        help="Custom 0xB7 slot 1..16 (viz #12..#27, default: 2 -> viz #13)",
    )

    p_mode = sub.add_parser("mode", help="Switch Ditoo audio source over RFCOMM")
    p_mode.add_argument("target", choices=["bt", "sd", "sd5"])

    p_audio = sub.add_parser(
        "audio",
        help="Attach Classic BT A2DP Sink for DitooPro & set default PipeWire sink",
    )
    p_audio.add_argument(
        "--watch",
        action="store_true",
        help="Run D-Bus watcher that auto-attaches A2DP audio whenever DitooPro connects over BLE-only",
    )

    p_btn = sub.add_parser(
        "buttons",
        help="Sniff raw RFCOMM + AVRCP physical button events (press Ditoo/DitooPro keys to inspect)",
    )
    p_btn.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="Optional auto-stop duration in seconds (0 = until Ctrl+C)",
    )

    sub.add_parser("doctor", help="Verify Python AF_BLUETOOTH, Pillow, audio player & Bluetooth")

    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    if args.mac:
        cfg["mac"] = args.mac
    if args.channel is not None:
        cfg["channel"] = int(args.channel)
    if args.host:
        cfg["web_host"] = args.host.strip()

    def _start_studio() -> None:
        conn = DitooConnection(cfg["mac"], brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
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
    if args.cmd == "vj":
        print(f"⚡ Live VJ Deck ready at http://{cfg['web_host']}:{cfg['web_port']}/vj", flush=True)
        _start_studio()
        return 0
    if args.cmd == "xmas":
        print(f"🎄 Cozy Xmas Deck ready at http://{cfg['web_host']}:{cfg['web_port']}/xmas", flush=True)
        _start_studio()
        return 0
    if args.cmd == "kitt":
        conn = DitooConnection(cfg["mac"], brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
        hub = DitooHub(conn, host=cfg["web_host"], port=int(cfg["web_port"]), mode_name="kitt")
        hub.kitt_mode = args.mode
        hub.audio_meter.set_config(source_mode=args.source, gain=args.gain)
        hub.start_preset("kitt")
        print(f"🚗 K.I.T.T. Voice Box live at http://{cfg['web_host']}:{cfg['web_port']}/kitt", flush=True)
        hub.serve_forever()
        conn.close()
        return 0
    if args.cmd == "clock":
        return cmd_clock_sync(cfg)
    if args.cmd == "alarm":
        if args.time is None:
            run_alarm_cli_menu(cfg)
            return 0
        s, _ = connect_spp(cfg["mac"], channel=int(cfg.get("channel", 0)))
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
        if args.sound_reactive or args.preset == "reactive-pulse":
            upload_sound_reactive_loop(cfg, preset=args.preset, slot=args.slot)
        else:
            upload_default_loop(cfg, preset=args.preset)
        return 0
    if args.cmd == "mode":
        return cmd_mode(cfg, args.target)
    if args.cmd == "audio":
        return cmd_audio(cfg, watch=args.watch)
    if args.cmd == "buttons":
        return cmd_buttons(cfg, duration=args.duration)
    if args.cmd == "doctor":
        return cmd_doctor(cfg)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
