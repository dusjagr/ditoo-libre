"""Unified HTTP bridge (:5004) sharing the single RFCOMM SPP DitooConnection."""
from __future__ import annotations

import collections
import http.server
import json
import mimetypes
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
import urllib.parse

from ..config import ALBUM_DIR, AUDIO_DIR, JINGLES_DIR, SPRITES_DIR, WEB_DIR, load_custom_viz_slots, save_custom_viz_slot
from .audio_meter import AudioLevelMonitor
from .inputs import AvrcpWatcher, RfcommButtonParser
from ..modes.uploader import SOUND_REACTIVE_PRESETS
from ..visuals import (
    frame_acid_mandala,
    frame_bass_woofer,
    frame_biolab_cell,
    frame_c64_starfield,
    frame_cancel,
    frame_checkmark,
    frame_dingir,
    frame_enki_tablet,
    frame_fire_pit,
    frame_glitch_skull,
    frame_hal9000,
    frame_hal_eye,
    frame_hypno_tunnel,
    frame_inanna_star,
    frame_kawaii_slugs,
    frame_kitt,
    frame_oscilloscope,
    frame_outrun_sun,
    frame_petri_life,
    frame_plankton,
    frame_plasma_palette,
    frame_rave_laser,
    frame_rec_hal,
    frame_scroll,
    frame_storm_dingir,
    frame_tape_vu,
    load_sprite_frames,
)
from .protocol import (
    DitooConnection,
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
    cmd_time_mode,
    cmd_visualizer,
    cmd_visualizer_ext,
    cmd_vj_effect,
    cmd_volume,
    cmd_weather,
    encode_16x16_frame,
    ensure_classic_audio_profile,
    parse_alarms_response,
)

_BRUCE_CACHE = None


def _get_bruce_frames():
    global _BRUCE_CACHE
    if _BRUCE_CACHE is None:
        _BRUCE_CACHE = load_sprite_frames("c64_bruce_kick.gif", (64, 128, 210), (165, 115, 55))
    return _BRUCE_CACHE


_LEVEL_AUDIO_RENDERERS = {
    "oscilloscope": frame_oscilloscope,
    "hal_eye": frame_hal_eye,
    "biolab_cell": frame_biolab_cell,
    "tape_vu": frame_tape_vu,
    "outrun_sun": frame_outrun_sun,
    "rave_laser": frame_rave_laser,
    "acid_mandala": frame_acid_mandala,
    "glitch_skull": frame_glitch_skull,
    "bass_woofer": frame_bass_woofer,
    "hypno_tunnel": frame_hypno_tunnel,
}
LIVE_AUDIO_KINDS = (
    "kitt", "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
    "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
)


def _render_exact_kind(kind: str, t: float):
    if kind in _LEVEL_AUDIO_RENDERERS:
        px = _LEVEL_AUDIO_RENDERERS[kind](t)
    elif kind == "dingir":
        px = frame_dingir(t)
    elif kind == "storm_dingir":
        px = frame_storm_dingir(t)
    elif kind == "petri":
        px = frame_petri_life(t)
    elif kind == "fire":
        px = frame_fire_pit(t)
    elif kind == "plankton":
        px = frame_plankton(t)
    elif kind == "kawaii_slugs":
        px = frame_kawaii_slugs(t)
    elif kind == "enki":
        px = frame_enki_tablet(t)
    elif kind == "inanna":
        px = frame_inanna_star(t)
    elif kind == "plasma_cosmic":
        px = frame_plasma_palette(t, "plasma_cosmic")
    elif kind == "plasma_copper":
        px = frame_plasma_palette(t, "plasma_copper")
    elif kind == "hal9000":
        px = frame_hal9000(t, talking=False)
    elif kind == "bruce":
        frames = _get_bruce_frames()
        px = frames[int(t * 7) % len(frames)][0]
    elif kind == "starfield":
        px = frame_c64_starfield(t)
    elif kind == "kitt":
        px = frame_kitt(t)
    elif kind == "rec":
        px = frame_rec_hal(t)
    elif kind == "check":
        px = frame_checkmark((0, 255, 120))
    elif kind == "cancel":
        px = frame_cancel()
    elif kind == "up":
        px = frame_scroll(True)
    elif kind == "down":
        px = frame_scroll(False)
    else:
        px = frame_dingir(t)
    return [[int(r), int(g), int(b)] for r, g, b in px]


_ALL_PREVIEW_KINDS = (
    "dingir", "storm_dingir", "petri", "fire", "plankton", "kawaii_slugs",
    "enki", "inanna", "plasma_cosmic", "plasma_copper", "hal9000", "bruce", "starfield",
    "kitt", "oscilloscope", "hal_eye", "biolab_cell", "tape_vu", "outrun_sun",
    "rave_laser", "acid_mandala", "glitch_skull", "bass_woofer", "hypno_tunnel",
)


CUSTOM_VIZ_MAX_SLOT = 16


class DitooHub:
    """Serves web UI (/ and /studio), static audio/sprites, and live /api/frame + /api/anim."""

    def __init__(
        self,
        conn: DitooConnection,
        host: str = "127.0.0.1",
        port: int = 5004,
        mode_name: str = "studio",
        on_override: Optional[Callable[[bool], None]] = None,
        manage_inputs: bool = True,
    ) -> None:
        self.conn = conn
        self.host = host
        self.port = port
        self.mode_name = mode_name
        self.on_override = on_override
        self.manage_inputs = bool(manage_inputs)
        self.override_active = False
        self.live_pixels: Optional[list] = None
        self.live_state: str = "IDLE"
        self.live_label: str = ""
        self.active_preset: Optional[str] = None
        self.last_preset: Optional[str] = None
        self._stream_stop = threading.Event()
        self._stream_thread: Optional[threading.Thread] = None
        self._events_lock = threading.Lock()
        self._button_events: collections.deque[str] = collections.deque(maxlen=64)
        self._avrcp_stop = threading.Event()
        self._avrcp: Optional[AvrcpWatcher] = None
        self._rx_stop = threading.Event()
        self._rx_pause = threading.Event()
        self._rx_thread: Optional[threading.Thread] = None
        self.audio_meter = AudioLevelMonitor(mac=getattr(conn, "mac", ""))
        self.kitt_mode: str = "dynamic"
        self.custom_viz_slots: Dict[int, Dict[str, Any]] = load_custom_viz_slots()
        self.httpd: Optional[http.server.ThreadingHTTPServer] = None

    def push_button_event(self, ev: str) -> None:
        print(f"🕹️  [Ditoo Button] {ev}", flush=True)
        with self._events_lock:
            self._button_events.append(ev)

    def drain_button_events(self) -> list[str]:
        with self._events_lock:
            out = list(self._button_events)
            self._button_events.clear()
            return out

    def _ensure_audio_async(self, wait_s: float = 2.5) -> None:
        mac = getattr(self.conn, "mac", "") or ""
        if mac:
            threading.Thread(
                target=ensure_classic_audio_profile,
                kwargs={"mac": mac, "set_default_sink": True, "wait_s": wait_s},
                daemon=True,
            ).start()

    def _start_avrcp(self) -> None:
        if self._avrcp is None:
            mac = getattr(self.conn, "mac", "") or ""
            if mac:
                self._avrcp_stop.clear()
                self._avrcp = AvrcpWatcher(mac, self.push_button_event, self._avrcp_stop)
                self._avrcp.start()
        self._start_rfcomm_rx()

    def _start_rfcomm_rx(self) -> None:
        if self._rx_thread is not None and self._rx_thread.is_alive():
            return
        self._rx_stop.clear()
        parser = RfcommButtonParser()

        def _rx_loop() -> None:
            while not self._rx_stop.is_set():
                if self._rx_pause.is_set() or not self.conn.connected:
                    self._rx_stop.wait(0.1)
                    continue
                try:
                    chunk = self.conn.recv_chunk(1024)
                except OSError:
                    self._rx_stop.wait(0.3)
                    continue
                if not chunk:
                    continue
                has_avrcp = bool(self._avrcp and self._avrcp.has_avrcp)
                for ev, _val in parser.feed(chunk, has_avrcp=has_avrcp):
                    if ev == "sun":
                        self.push_button_event(ev)
                        # Firmware briefly switches to clock on ☼ Sun; immediately re-push live frame
                        # when streaming /fire or /bruce (override_active) to suppress the watch flicker.
                        if self.override_active and self.live_pixels:
                            px = [(p[0], p[1], p[2]) for p in self.live_pixels]
                            self.conn.send_frame(px)
                            def _repunch(frame=px) -> None:
                                time.sleep(0.055)
                                if self.override_active and self.conn.connected:
                                    self.conn.send_frame(frame)
                            threading.Thread(target=_repunch, daemon=True).start()
                    elif ev in ("lever", "vol_up", "vol_down") and not has_avrcp:
                        self.push_button_event(ev)

        self._rx_thread = threading.Thread(target=_rx_loop, daemon=True)
        self._rx_thread.start()

    def _ensure_stream_thread(self) -> None:
        if self._stream_thread is not None and self._stream_thread.is_alive():
            return
        self._stream_stop.clear()

        def _loop() -> None:
            while not self._stream_stop.is_set():
                kind = self.active_preset
                if not kind or self.override_active:
                    self._stream_stop.wait(0.1)
                    continue
                t = time.monotonic()
                if kind in LIVE_AUDIO_KINDS:
                    c, l, r = self.audio_meter.get_levels(t)
                    if kind == "kitt":
                        px_raw = frame_kitt(t, level=c, left=l, right=r, cruise_mode=self.kitt_mode)
                    else:
                        px_raw = _LEVEL_AUDIO_RENDERERS[kind](t, level=c)
                    px_list = [[int(r0), int(g0), int(b0)] for r0, g0, b0 in px_raw]
                    wait_s = 0.06
                else:
                    px_list = _render_exact_kind(kind, t)
                    wait_s = 0.14
                self.update_live_frame(px_list, state="PLAYING", label=kind)
                if not self.conn.connected:
                    try:
                        self.conn.connect()
                    except Exception:
                        self._stream_stop.wait(1.0)
                        continue
                pixels = [(p[0], p[1], p[2]) for p in px_list]
                if not self.conn.send_frame(pixels):
                    try:
                        self.conn.connect()
                        self.conn.send_frame(pixels)
                    except Exception:
                        pass
                self._stream_stop.wait(wait_s)

        self._stream_thread = threading.Thread(target=_loop, daemon=True)
        self._stream_thread.start()

    def start_preset(self, kind: str) -> None:
        self.active_preset = kind
        self.last_preset = kind
        if kind in LIVE_AUDIO_KINDS:
            self.audio_meter.start()
        else:
            self.audio_meter.stop()
        self.override_active = False
        self._ensure_stream_thread()
        if self.on_override:
            self.on_override(True)

    def stop_preset(self, notify: bool = False) -> None:
        self.active_preset = None
        self.audio_meter.stop()
        if notify and not self.override_active and self.on_override:
            self.on_override(False)

    @property
    def is_controlling_display(self) -> bool:
        return bool(self.override_active or self.active_preset is not None)

    def release_display(self) -> None:
        self.active_preset = None
        self.audio_meter.stop()
        self.override_active = False
        if self.on_override:
            self.on_override(False)

    def send_hw_packet(self, pkt: bytes) -> None:
        """Ensure RFCOMM connection and send a hardware command packet."""
        if not self.conn.connected:
            self.conn.connect()
        if not self.conn.send_packet(pkt):
            self.conn.connect()
            if not self.conn.send_packet(pkt):
                raise ConnectionError("Failed to send packet to Ditoo")

    def query_alarms(self, timeout_s: float = 1.2) -> list:
        """Query all 10 hardware alarm slots (0x42) from Ditoo."""
        self._rx_pause.set()
        try:
            time.sleep(0.16)
            self.send_hw_packet(cmd_get_alarms())
            deadline = time.monotonic() + timeout_s
            raw = bytearray()
            while time.monotonic() < deadline:
                chunk = self.conn.recv_chunk(1024)
                if chunk:
                    raw.extend(chunk)
                    alarms = parse_alarms_response(bytes(raw))
                    if alarms:
                        return alarms
                else:
                    time.sleep(0.05)
            return parse_alarms_response(bytes(raw))
        finally:
            self._rx_pause.clear()

    def update_live_frame(self, pixels, state: str = "IDLE", label: str = "") -> None:
        if pixels is not None and len(pixels) == 256:
            self.live_pixels = [[int(r), int(g), int(b)] for r, g, b in pixels]
        self.live_state = state
        if label:
            self.live_label = label

    def set_override(self, active: bool) -> None:
        self.override_active = active
        if self.on_override:
            self.on_override(active)

    def _make_handler(self):
        hub = self

        class HubHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                msg = fmt % args
                if any(p in msg for p in ("/api/live", "/api/modes_preview", "/api/preview", "/api/ping", "/api/events", "/api/kitt", "/api/custom_viz")):
                    return
                print(f"[Hub] {msg}", flush=True)

            def _send_json(self, code: int, obj: dict):
                body = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_file(self, base_dir: Path, rel_name: str, default_ct: str = "application/octet-stream"):
                clean_name = Path(urllib.parse.unquote(rel_name)).name
                target = (base_dir / clean_name).resolve()
                if not str(target).startswith(str(base_dir.resolve())) or not target.is_file():
                    self.send_error(404)
                    return
                data = target.read_bytes()
                ct, _ = mimetypes.guess_type(str(target))
                self.send_response(200)
                self.send_header("Content-Type", ct or default_ct)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()

            def do_GET(self):
                path = urllib.parse.urlparse(self.path).path
                if path in ("/", "/index.html", "/guide"):
                    self._send_file(WEB_DIR, "index.html", "text/html; charset=utf-8")
                    return
                if path in ("/simple", "/simple.html"):
                    self._send_file(WEB_DIR, "simple.html", "text/html; charset=utf-8")
                    return
                if path in ("/studio", "/studio.html", "/ditoo_pixel_studio.html"):
                    self._send_file(WEB_DIR, "studio.html", "text/html; charset=utf-8")
                    return
                if path in ("/controls", "/controls.html", "/alarms"):
                    self._send_file(WEB_DIR, "controls.html", "text/html; charset=utf-8")
                    return
                if path in ("/bruce", "/bruce.html"):
                    self._send_file(WEB_DIR, "bruce.html", "text/html; charset=utf-8")
                    return
                if path in ("/fire", "/fire.html"):
                    self._send_file(WEB_DIR, "fire.html", "text/html; charset=utf-8")
                    return
                if path in ("/kitt", "/kitt.html"):
                    self._send_file(WEB_DIR, "kitt.html", "text/html; charset=utf-8")
                    return
                if path in ("/23q", "/23q.html"):
                    self._send_file(WEB_DIR, "23q.html", "text/html; charset=utf-8")
                    return
                if path in ("/vj", "/vj.html"):
                    self._send_file(WEB_DIR, "vj.html", "text/html; charset=utf-8")
                    return
                if path in ("/xmas", "/xmas.html"):
                    self._send_file(WEB_DIR, "xmas.html", "text/html; charset=utf-8")
                    return
                if path == "/favicon.ico":
                    self.send_response(204)
                    self.end_headers()
                    return
                if path.startswith("/audio/jingles/"):
                    self._send_file(JINGLES_DIR, path[len("/audio/jingles/"):], "audio/wav")
                    return
                if path.startswith("/audio/album/"):
                    self._send_file(ALBUM_DIR, path[len("/audio/album/"):], "audio/mpeg")
                    return
                if path.startswith("/audio/"):
                    self._send_file(AUDIO_DIR, path[len("/audio/"):], "audio/wav")
                    return
                if path.startswith("/sprites/"):
                    self._send_file(SPRITES_DIR, path[len("/sprites/"):], "image/gif")
                    return
                if path == "/api/ping":
                    self._send_json(200, {
                        "ok": True,
                        "connected": hub.conn.connected,
                        "mode": hub.mode_name,
                        "override": hub.override_active,
                        "controlling": hub.is_controlling_display,
                    })
                    return
                if path == "/api/events":
                    self._send_json(200, {"ok": True, "events": hub.drain_button_events()})
                    return
                if path == "/api/kitt":
                    c, l, r = hub.audio_meter.get_levels(time.monotonic())
                    self._send_json(200, {
                        "ok": True,
                        "active": hub.active_preset == "kitt" and not hub.override_active,
                        "source_mode": hub.audio_meter.source_mode,
                        "active_source": hub.audio_meter.active_source,
                        "cruise_mode": hub.kitt_mode,
                        "gain": hub.audio_meter.gain,
                        "levels": [round(c, 3), round(l, 3), round(r, 3)],
                    })
                    return
                if path == "/api/custom_viz":
                    self._send_json(200, {
                        "ok": True,
                        "max_slot": CUSTOM_VIZ_MAX_SLOT,
                        "slots": hub.custom_viz_slots,
                    })
                    return
                if path == "/api/live":
                    self._send_json(200, {
                        "ok": True,
                        "connected": hub.conn.connected,
                        "channel": hub.conn.active_channel,
                        "mode": hub.mode_name,
                        "state": hub.live_state,
                        "label": hub.live_label,
                        "override": hub.override_active,
                        "pixels": hub.live_pixels,
                    })
                    return
                if path == "/api/modes_preview":
                    t = time.monotonic()
                    self._send_json(200, {
                        "ok": True,
                        "frames": {k: _render_exact_kind(k, t) for k in _ALL_PREVIEW_KINDS},
                    })
                    return
                if path == "/api/preview":
                    qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    kind = qs.get("kind", ["dingir"])[0]
                    self._send_json(200, {
                        "ok": True,
                        "kind": kind,
                        "pixels": _render_exact_kind(kind, time.monotonic()),
                    })
                    return
                if path == "/api/alarms":
                    try:
                        alarms = hub.query_alarms()
                        self._send_json(200, {"ok": True, "alarms": alarms})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return
                self.send_error(404)

            def do_POST(self):
                path = urllib.parse.urlparse(self.path).path
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                if path == "/api/resume":
                    if hub.mode_name != "studio":
                        hub.release_display()
                    elif hub.last_preset:
                        hub.start_preset(hub.last_preset)
                    else:
                        hub.set_override(False)
                    self._send_json(200, {"ok": True, "override": False, "preset": hub.active_preset})
                    return

                if path == "/api/play":
                    kind = str(data.get("kind", "dingir")).strip() or "dingir"
                    hub.start_preset(kind)
                    self._send_json(200, {"ok": True, "kind": kind})
                    return

                if path == "/api/stop":
                    hub.stop_preset(notify=True)
                    self._send_json(200, {"ok": True})
                    return

                if path == "/api/alarm":
                    try:
                        pkt = cmd_alarm(
                            hour=int(data.get("hour", 7)),
                            minute=int(data.get("minute", 30)),
                            enabled=bool(data.get("enabled", True)),
                            slot=int(data.get("slot", 0)),
                            week_bits=int(data.get("week_bits", 0x7F)),
                            mode=int(data.get("mode", 2)),
                            tone=int(data.get("tone", 1)),
                            volume=int(data.get("volume", 80)),
                        )
                        hub.send_hw_packet(pkt)
                        self._send_json(200, {"ok": True})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                if path == "/api/cmd":
                    action = str(data.get("action", "")).strip().lower()
                    try:
                        if action == "sync_time":
                            pkt = cmd_set_datetime()
                        elif action == "time_mode":
                            pkt = cmd_time_mode(bool(data.get("is_24h", True)))
                        elif action == "clock":
                            hub.stop_preset()
                            hub.set_override(True)
                            rgb = tuple(int(c) for c in data.get("rgb", [255, 255, 255])[:3])
                            pkt = cmd_clock(
                                clock_type=int(data.get("clock_type", 0)),
                                show_time=bool(data.get("show_time", True)),
                                show_weather=bool(data.get("show_weather", False)),
                                show_temp=bool(data.get("show_temp", False)),
                                show_calendar=bool(data.get("show_calendar", False)),
                                rgb=rgb,
                            )
                        elif action == "lamp":
                            hub.stop_preset()
                            hub.set_override(True)
                            rgb = tuple(int(c) for c in data.get("rgb", [255, 200, 120])[:3])
                            pkt = cmd_lamp(
                                rgb=rgb,
                                brightness=int(data.get("brightness", 100)),
                                lamp_type=int(data.get("lamp_type", 0)),
                                power=bool(data.get("power", True)),
                            )
                        elif action == "vj":
                            hub.stop_preset()
                            hub.set_override(True)
                            pkt = cmd_vj_effect(int(data.get("effect_id", 0)))
                        elif action == "viz":
                            hub.stop_preset()
                            hub.set_override(True)
                            vid = int(data.get("viz_id", 0))
                            pkt = cmd_visualizer_ext(vid) if vid >= 12 else cmd_visualizer(vid)
                        elif action == "scoreboard":
                            hub.stop_preset()
                            hub.set_override(True)
                            red = int(data.get("red", 0))
                            blue = int(data.get("blue", 0))
                            hub.send_hw_packet(cmd_scoreboard(red, blue))
                            time.sleep(0.05)
                            pkt = cmd_scoreboard_tool(red, blue)
                        elif action == "keyboard":
                            pkt = cmd_keyboard(data.get("mode", "next"))
                        elif action == "weather":
                            hub.stop_preset()
                            hub.set_override(True)
                            pkt = cmd_weather(int(data.get("temp_c", 20)), int(data.get("weather_type", 1)))
                        elif action == "sleep":
                            pkt = cmd_sleep_sound(
                                tone=int(data.get("tone", 1)),
                                enabled=bool(data.get("enabled", True)),
                                volume=int(data.get("volume", 70)),
                                minutes=int(data.get("minutes", 10)),
                            )
                        elif action == "brightness":
                            pkt = cmd_brightness(int(data.get("level", 95)))
                        elif action == "volume":
                            pkt = cmd_volume(int(data.get("level", 12)))
                        elif action == "channel":
                            mode_arg = str(data.get("mode", "bt"))
                            pkt = cmd_channel(mode_arg)
                            if mode_arg.strip().lower() == "bt":
                                hub._ensure_audio_async(wait_s=2.0)
                        else:
                            self._send_json(400, {"ok": False, "error": f"Unknown action: {action}"})
                            return
                        hub.send_hw_packet(pkt)
                        self._send_json(200, {"ok": True, "action": action})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                if path == "/api/frame":
                    pixels = [tuple(p) for p in data.get("pixels", [])]
                    if len(pixels) != 256:
                        self._send_json(400, {"ok": False, "error": "Expected 256 RGB pixels"})
                        return
                    if hub.active_preset is not None:
                        hub.stop_preset()
                    hub.set_override(True)
                    f_state = str(data.get("state") or "STUDIO").strip() or "STUDIO"
                    f_label = str(data.get("label") or "Pixel Studio").strip() or "Pixel Studio"
                    hub.update_live_frame(pixels, state=f_state, label=f_label)
                    pkt = encode_16x16_frame(pixels)
                    if not hub.conn.connected:
                        try:
                            hub.conn.connect()
                        except Exception as exc:
                            self._send_json(500, {"ok": False, "error": str(exc)})
                            return
                    if hub.conn.send_packet(pkt):
                        self._send_json(200, {"ok": True})
                    elif hub.conn.connected:
                        # Socket still alive; brief RFCOMM TX backpressure — drop frame cleanly
                        self._send_json(200, {"ok": True, "dropped": True})
                    else:
                        try:
                            hub.conn.connect()
                            ok = hub.conn.send_packet(pkt)
                            self._send_json(200 if ok else 500, {"ok": ok})
                        except Exception as exc:
                            self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                if path == "/api/anim":
                    frames_in = data.get("frames", [])
                    dur_ms = int(data.get("duration_ms", 180))
                    if not frames_in:
                        self._send_json(400, {"ok": False, "error": "No frames provided"})
                        return
                    hub.stop_preset()
                    hub.set_override(True)
                    frames = [([tuple(p) for p in fr], dur_ms) for fr in frames_in]
                    try:
                        total_len = hub.conn.upload_anim(frames)
                        self._send_json(200, {"ok": True, "frames": len(frames_in), "bytes": total_len})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                if path == "/api/sound_reactive":
                    preset = str(data.get("preset", "")).strip()
                    p_low = preset.lower()
                    slot = max(1, min(CUSTOM_VIZ_MAX_SLOT, int(data.get("slot", 2))))
                    dur_ms = int(data.get("duration_ms", 500))
                    label = str(data.get("label", "")).strip()
                    if p_low in SOUND_REACTIVE_PRESETS:
                        default_lbl, builder = SOUND_REACTIVE_PRESETS[p_low]
                        frames = builder()
                        label = label or default_lbl
                    else:
                        frames_in = data.get("frames", [])
                        if not frames_in:
                            self._send_json(400, {"ok": False, "error": "No frames or preset provided"})
                            return
                        frames = [([tuple(p) for p in fr], dur_ms) for fr in frames_in]
                        label = label or "Custom"
                    hub.stop_preset()
                    hub.set_override(True)
                    viz_id = 11 + slot
                    preview_src = frames[min(len(frames) - 1, 10)][0]
                    preview_px = [[int(r), int(g), int(b)] for r, g, b in preview_src]
                    try:
                        total_len = hub.conn.upload_sound_reactive(frames, slot=slot, activate_viz_id=viz_id)
                        hub.custom_viz_slots = save_custom_viz_slot(viz_id, slot, label, preview_px)
                        self._send_json(200, {
                            "ok": True,
                            "frames": len(frames),
                            "bytes": total_len,
                            "slot": slot,
                            "viz_id": viz_id,
                            "label": label,
                            "preview": preview_px,
                        })
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                if path == "/api/kitt":
                    src = data.get("source_mode")
                    gain = data.get("gain")
                    cmode = data.get("cruise_mode")
                    if cmode is not None:
                        cm = str(cmode).strip().lower()
                        if cm in ("dynamic", "normal", "auto", "pursuit"):
                            hub.kitt_mode = cm
                    hub.audio_meter.set_config(
                        source_mode=str(src) if src is not None else None,
                        gain=float(gain) if gain is not None else None,
                    )
                    if data.get("active") is True:
                        hub.start_preset("kitt")
                    elif data.get("active") is False and hub.active_preset == "kitt":
                        hub.stop_preset()
                    c, l, r = hub.audio_meter.get_levels(time.monotonic())
                    self._send_json(200, {
                        "ok": True,
                        "active": hub.active_preset == "kitt" and not hub.override_active,
                        "source_mode": hub.audio_meter.source_mode,
                        "active_source": hub.audio_meter.active_source,
                        "cruise_mode": hub.kitt_mode,
                        "gain": hub.audio_meter.gain,
                        "levels": [round(c, 3), round(l, 3), round(r, 3)],
                    })
                    return

                self.send_error(404)

        return HubHandler

    def start_background(self) -> threading.Thread:
        class _Server(http.server.ThreadingHTTPServer):
            allow_reuse_address = True

        if self.manage_inputs:
            self._start_avrcp()
        self._ensure_audio_async(wait_s=2.5)
        self.httpd = _Server((self.host, self.port), self._make_handler())
        print(f"🎨 Ditoo Hub running at http://{self.host}:{self.port}/ (Studio: /studio)", flush=True)
        th = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        th.start()
        return th

    def serve_forever(self) -> None:
        class _Server(http.server.ThreadingHTTPServer):
            allow_reuse_address = True

        if self.manage_inputs:
            self._start_avrcp()
        self._ensure_audio_async(wait_s=2.5)
        self.httpd = _Server((self.host, self.port), self._make_handler())
        print(f"🎨 Ditoo Studio & Guide Hub running at http://{self.host}:{self.port}/ (Studio: /studio)", flush=True)
        try:
            self.httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def stop(self) -> None:
        self._stream_stop.set()
        self._avrcp_stop.set()
        self._rx_stop.set()
        self.audio_meter.stop()
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None
