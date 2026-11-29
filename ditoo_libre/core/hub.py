"""Unified HTTP bridge (:5004) sharing the single RFCOMM Channel 1 DitooConnection."""
from __future__ import annotations

import http.server
import json
import mimetypes
import threading
import time
from pathlib import Path
from typing import Callable, Optional
import urllib.parse

from ..config import ALBUM_DIR, JINGLES_DIR, SPRITES_DIR, WEB_DIR
from ..visuals import (
    frame_c64_starfield,
    frame_cancel,
    frame_checkmark,
    frame_dingir,
    frame_enki_tablet,
    frame_fire_pit,
    frame_hal9000,
    frame_inanna_star,
    frame_petri_life,
    frame_plankton,
    frame_plasma_palette,
    frame_rec_hal,
    frame_scroll,
    frame_storm_dingir,
    load_sprite_frames,
)
from .protocol import DitooConnection, encode_16x16_frame

_BRUCE_CACHE = None


def _get_bruce_frames():
    global _BRUCE_CACHE
    if _BRUCE_CACHE is None:
        _BRUCE_CACHE = load_sprite_frames("c64_bruce_kick.gif", (64, 128, 210), (165, 115, 55))
    return _BRUCE_CACHE


def _render_exact_kind(kind: str, t: float):
    if kind == "dingir":
        px = frame_dingir(t)
    elif kind == "storm_dingir":
        px = frame_storm_dingir(t)
    elif kind == "petri":
        px = frame_petri_life(t)
    elif kind == "fire":
        px = frame_fire_pit(t)
    elif kind == "plankton":
        px = frame_plankton(t)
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
    "dingir", "storm_dingir", "petri", "fire", "plankton",
    "enki", "inanna", "plasma_cosmic", "plasma_copper", "hal9000", "bruce", "starfield",
)


class DitooHub:
    """Serves web UI (/ and /studio), static audio/sprites, and live /api/frame + /api/anim."""

    def __init__(
        self,
        conn: DitooConnection,
        host: str = "127.0.0.1",
        port: int = 5004,
        mode_name: str = "studio",
        on_override: Optional[Callable[[bool], None]] = None,
    ) -> None:
        self.conn = conn
        self.host = host
        self.port = port
        self.mode_name = mode_name
        self.on_override = on_override
        self.override_active = False
        self.live_pixels: Optional[list] = None
        self.live_state: str = "IDLE"
        self.live_label: str = ""
        self.httpd: Optional[http.server.ThreadingHTTPServer] = None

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
                if any(p in msg for p in ("/api/live", "/api/modes_preview", "/api/preview", "/api/ping")):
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
                if path.startswith("/sprites/"):
                    self._send_file(SPRITES_DIR, path[len("/sprites/"):], "image/gif")
                    return
                if path == "/api/ping":
                    self._send_json(200, {
                        "ok": True,
                        "connected": hub.conn.connected,
                        "mode": hub.mode_name,
                        "override": hub.override_active,
                    })
                    return
                if path == "/api/live":
                    self._send_json(200, {
                        "ok": True,
                        "connected": hub.conn.connected,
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
                    hub.set_override(False)
                    self._send_json(200, {"ok": True, "override": False})
                    return

                if path == "/api/frame":
                    pixels = [tuple(p) for p in data.get("pixels", [])]
                    if len(pixels) != 256:
                        self._send_json(400, {"ok": False, "error": "Expected 256 RGB pixels"})
                        return
                    hub.set_override(True)
                    hub.update_live_frame(pixels, state="STUDIO", label="Pixel Studio")
                    pkt = encode_16x16_frame(pixels)
                    if not hub.conn.connected:
                        try:
                            hub.conn.connect()
                        except Exception as exc:
                            self._send_json(500, {"ok": False, "error": str(exc)})
                            return
                    if hub.conn.send_packet(pkt):
                        self._send_json(200, {"ok": True})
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
                    hub.set_override(True)
                    frames = [([tuple(p) for p in fr], dur_ms) for fr in frames_in]
                    try:
                        total_len = hub.conn.upload_anim(frames)
                        self._send_json(200, {"ok": True, "frames": len(frames_in), "bytes": total_len})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                self.send_error(404)

        return HubHandler

    def start_background(self) -> threading.Thread:
        class _Server(http.server.ThreadingHTTPServer):
            allow_reuse_address = True

        self.httpd = _Server((self.host, self.port), self._make_handler())
        print(f"🎨 Ditoo Hub running at http://{self.host}:{self.port}/ (Studio: /studio)", flush=True)
        th = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        th.start()
        return th

    def serve_forever(self) -> None:
        class _Server(http.server.ThreadingHTTPServer):
            allow_reuse_address = True

        self.httpd = _Server((self.host, self.port), self._make_handler())
        print(f"🎨 Ditoo Studio & Guide Hub running at http://{self.host}:{self.port}/ (Studio: /studio)", flush=True)
        try:
            self.httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def stop(self) -> None:
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None
