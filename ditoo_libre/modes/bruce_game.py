"""Playable 16x16 C64 Bruce Lee Ditoo Game with Classic 1984 SID Music & SFX.

Ditoo Hardware Controls:
  ◀ Left  (prev)      -> Run Left
  ▶ Right (next)      -> Run Right
  + Up    (vol_up)    -> Jump!
  − Down  (vol_down)  -> Duck / Horse Stance (dodge high Ninja strikes!)
  Lever   (lever)     -> Straight-Arm Fist Punch (ground) / Flying Jump Kick (mid-air!)
  ☼ Sun   (sun)       -> Toggle C64 SID Music ON/OFF (or Restart on Game Over)

Terminal Keyboard Controls (simultaneous fallback):
  ← / a, → / d, ↑ / w, ↓ / s, Space / f (Punch/Kick), m (Mute SID), r (Restart), q (Quit)
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import random
import select
import shutil
import struct
import subprocess
import sys
import termios
import threading
import time
import tty
from typing import Any, Dict, List, Optional, Tuple
import wave

from PIL import Image

from ..config import AUDIO_DIR, SPRITES_DIR, load_config
from ..core.inputs import AvrcpWatcher, RfcommButtonParser, find_ditoo_avrcp_devices
from ..core.protocol import DitooConnection, cmd_volume, encode_16x16_frame

Pixel = Tuple[int, int, int]
UNIFORM_SCALE = 1.0 / 6.0
SKY = (58, 118, 210)
FLOOR = (165, 115, 55)
FLOOR_DARK = (125, 82, 36)
GROUND_Y = 14


def _ensure_sfx_wavs(sfx_dir: Path) -> Dict[str, Path]:
    """Synthesize tiny authentic C64 SID sound-effect WAVs into a cache directory."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    sr = 22050
    specs = {
        "punch": 0.11,
        "kick": 0.18,
        "hit": 0.16,
        "jump": 0.14,
        "hurt": 0.24,
        "ko": 0.34,
        "victory": 0.42,
    }
    paths: Dict[str, Path] = {}
    rng = random.Random(1984)

    for name, dur in specs.items():
        p = sfx_dir / f"{name}.wav"
        paths[name] = p
        if p.exists() and p.stat().st_size > 100:
            continue
        n = int(sr * dur)
        out = bytearray()
        phase = 0.0
        for i in range(n):
            t = i / sr
            u = t / dur
            env = max(0.0, 1.0 - u)
            if name == "punch":
                freq = 520.0 - 380.0 * u
                phase = (phase + freq / sr) % 1.0
                val = (0.55 * (1.0 if phase < 0.3 else -1.0) + 0.45 * rng.uniform(-1.0, 1.0)) * (env ** 1.4)
            elif name == "kick":
                freq = 260.0 + 480.0 * math.sin(math.pi * u)
                phase = (phase + freq / sr) % 1.0
                val = (0.65 * (1.0 if phase < 0.25 else -1.0) + 0.35 * rng.uniform(-1.0, 1.0)) * env
            elif name == "hit":
                freq = 190.0 * (1.0 - 0.7 * u)
                phase = (phase + freq / sr) % 1.0
                val = (0.45 * (2.0 * phase - 1.0) + 0.55 * rng.uniform(-1.0, 1.0)) * (env ** 1.1)
            elif name == "jump":
                freq = 280.0 + 520.0 * u
                phase = (phase + freq / sr) % 1.0
                val = (1.0 if phase < 0.35 else -1.0) * env * 0.7
            elif name == "hurt":
                freq = 220.0 - 150.0 * u + 28.0 * math.sin(2.0 * math.pi * 24.0 * t)
                phase = (phase + max(40.0, freq) / sr) % 1.0
                val = (0.7 * (2.0 * phase - 1.0) + 0.3 * rng.uniform(-1.0, 1.0)) * env
            elif name == "ko":
                freq = 320.0 * (0.25 ** u)
                phase = (phase + freq / sr) % 1.0
                val = (0.5 * (1.0 if phase < 0.4 else -1.0) + 0.5 * rng.uniform(-1.0, 1.0)) * env
            else:  # victory arpeggio
                notes = [523.25, 659.25, 783.99, 1046.5]
                freq = notes[min(len(notes) - 1, int(u * len(notes)))]
                phase = (phase + freq / sr) % 1.0
                val = (1.0 if phase < 0.3 else -1.0) * min(1.0, (1.0 - u) * 2.2) * 0.75
            out += struct.pack("<h", int(max(-32767, min(32767, val * 26000))))
        with wave.open(str(p), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(out)
    return paths


class SidAudioEngine:
    """Loops the C64 Bruce Lee SID WAV via pw-play and mixes short SID SFX."""

    def __init__(self, music_wav: Path, enabled: bool = True) -> None:
        self.music_wav = music_wav
        self.enabled = enabled
        self._player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
        self._sfx = _ensure_sfx_wavs(Path("/tmp/ditoo_bruce_sfx"))
        self._stop = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if not self._player or not self.music_wav.exists():
            return
        self._thread = threading.Thread(target=self._music_loop, daemon=True)
        self._thread.start()

    def _music_loop(self) -> None:
        while not self._stop.is_set():
            if not self.enabled:
                time.sleep(0.15)
                continue
            try:
                cmd = [self._player]
                if self._player.endswith("pw-play"):
                    cmd += ["--volume", "0.52"]
                cmd.append(str(self.music_wav))
                with self._lock:
                    if self._stop.is_set() or not self.enabled:
                        continue
                    self._proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                while self._proc.poll() is None:
                    if self._stop.is_set() or not self.enabled:
                        self._kill_music()
                        break
                    time.sleep(0.08)
            except Exception:
                time.sleep(0.5)

    def _kill_music(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=0.5)
                except Exception:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass
            self._proc = None

    def toggle_music(self) -> bool:
        self.enabled = not self.enabled
        if not self.enabled:
            self._kill_music()
        return self.enabled

    def play_sfx(self, name: str) -> None:
        if not self._player:
            return
        p = self._sfx.get(name)
        if not p or not p.exists():
            return
        try:
            cmd = [self._player]
            if self._player.endswith("pw-play"):
                cmd += ["--volume", "0.85"]
            cmd.append(str(p))
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def stop(self) -> None:
        self._stop.set()
        self._kill_music()


def _load_rgba_bank(gif_name: str, flip_x: bool = False) -> List[Image.Image]:
    im = Image.open(SPRITES_DIR / gif_name)
    raw: List[Image.Image] = []
    try:
        while True:
            raw.append(im.convert("RGBA"))
            im.seek(im.tell() + 1)
    except EOFError:
        pass
    out: List[Image.Image] = []
    for f in raw:
        bb = f.getbbox()
        if bb:
            f = f.crop(bb)
        w, h = f.size
        nw = max(1, int(round(w * UNIFORM_SCALE)))
        nh = max(1, int(round(h * UNIFORM_SCALE)))
        r = f.resize((nw, nh), Image.NEAREST)
        if flip_x:
            r = r.transpose(Image.FLIP_LEFT_RIGHT)
        out.append(r)
    return out


class BruceLeeGame:
    """16x16 C64 Bruce Lee interactive arcade state machine."""

    def __init__(self, audio: SidAudioEngine) -> None:
        self.audio = audio
        self.lock = threading.Lock()

        # Pre-load authentic 1984 C64 sprites at uniform 1/6.0 scale
        self.b_run_r = _load_rgba_bank("c64_bruce_run.gif", flip_x=False)
        self.b_run_l = _load_rgba_bank("c64_bruce_run.gif", flip_x=True)
        self.b_act_r = _load_rgba_bank("c64_bruce_kick.gif", flip_x=False)
        self.b_act_l = _load_rgba_bank("c64_bruce_kick.gif", flip_x=True)
        self.b_punch_r = _load_rgba_bank("c64_bruce_punch.gif", flip_x=False)
        self.b_punch_l = _load_rgba_bank("c64_bruce_punch.gif", flip_x=True)
        self.ninja_r = _load_rgba_bank("c64_ninja_strike.gif", flip_x=False)
        self.ninja_l = _load_rgba_bank("c64_ninja_strike.gif", flip_x=True)
        self.yamo_r = _load_rgba_bank("c64_yamo_stomp.gif", flip_x=False)
        self.yamo_l = _load_rgba_bank("c64_yamo_stomp.gif", flip_x=True)

        self.reset()

    def reset(self) -> None:
        self.bx: float = 3.0
        self.by: float = float(GROUND_Y)
        self.vy: float = 0.0
        self.facing: int = 1  # +1 right, -1 left
        self.run_step: int = 0
        self.run_anim_until: float = 0.0
        self.duck_until: float = 0.0
        self.attack_type: Optional[str] = None  # "punch" | "kick"
        self.attack_until: float = 0.0
        self.attack_hit_done: bool = False
        self.victory_until: float = 0.0
        self.hurt_until: float = 0.0
        self.invuln_until: float = 0.0

        self.hp: int = 3
        self.score: int = 0
        self.kos: int = 0
        self.game_over: bool = False
        self.shake_until: float = 0.0
        self.spark: Optional[Tuple[int, int, bool, float]] = None  # x, y, big, until

        self.enemy: Optional[Dict[str, Any]] = None
        self.next_spawn_at: float = time.monotonic() + 1.4
        self.last_event: str = "READY! FIGHT!"

    def _spawn_enemy(self, now: float) -> None:
        kind = "yamo" if (self.kos % 2 == 1) else "ninja"
        from_right = (self.bx < 5.0) or (random.random() < 0.65)
        self.enemy = {
            "kind": kind,
            "x": 14.0 if from_right else -4.0,
            "y": float(GROUND_Y),
            "facing": -1 if from_right else 1,
            "hp": 2 if kind == "yamo" else 1,
            "frame": 0,
            "state": "approach",  # approach | windup | strike | stagger
            "state_until": now + 0.5,
            "next_step": now + 0.24,
            "struck": False,
        }
        self.last_event = f"{'GREEN YAMO' if kind == 'yamo' else 'BLACK NINJA'} APPEARS!"

    def on_input(self, action: str) -> None:
        now = time.monotonic()
        with self.lock:
            if action == "sun":
                if self.game_over:
                    self.reset()
                    self.audio.play_sfx("victory")
                    return
                on = self.audio.toggle_music()
                self.last_event = f"SID MUSIC: {'ON' if on else 'MUTED'}"
                return

            if action == "restart":
                self.reset()
                self.audio.play_sfx("victory")
                return

            if self.game_over:
                if action == "lever":
                    self.reset()
                    self.audio.play_sfx("victory")
                return

            if action == "prev":  # Left
                self.facing = -1
                self.bx = max(-1.0, self.bx - 2.0)
                self.run_step = (self.run_step + 1) % 3
                self.run_anim_until = now + 0.22
                self.duck_until = 0.0
                self.last_event = "◀ RUN LEFT"
            elif action == "next":  # Right
                self.facing = 1
                self.bx = min(10.0, self.bx + 2.0)
                self.run_step = (self.run_step + 1) % 3
                self.run_anim_until = now + 0.22
                self.duck_until = 0.0
                self.last_event = "▶ RUN RIGHT"
            elif action == "vol_up":  # Up -> Jump!
                if self.by >= GROUND_Y - 0.1:
                    self.vy = -9.8
                    self.duck_until = 0.0
                    self.audio.play_sfx("jump")
                    self.last_event = "▲ JUMP!"
            elif action == "vol_down":  # Down -> Duck / Horse Stance!
                if self.by >= GROUND_Y - 0.1:
                    self.duck_until = now + 0.50
                    self.attack_type = None
                    self.last_event = "▼ DUCK (HORSE STANCE)"
            elif action == "lever":  # Lever -> Fist Punch (or Flying Jump Kick in mid-air!)
                in_air = self.by < GROUND_Y - 0.4
                self.duck_until = 0.0
                self.attack_hit_done = False
                if in_air:
                    self.attack_type = "kick"
                    self.attack_until = now + 0.34
                    self.bx = max(-1.0, min(10.0, self.bx + self.facing * 1.5))
                    self.audio.play_sfx("kick")
                    self.last_event = "⚡ FLYING JUMP KICK!"
                else:
                    self.attack_type = "punch"
                    self.attack_until = now + 0.26
                    self.audio.play_sfx("punch")
                    self.last_event = "👊 FIST PUNCH!"

    def step(self, dt: float) -> Tuple[List[Pixel], str]:
        now = time.monotonic()
        with self.lock:
            # 1. Bruce vertical jump physics
            if self.by < GROUND_Y or self.vy < 0.0:
                self.by += self.vy * dt
                self.vy += 26.0 * dt
                if self.by >= GROUND_Y:
                    self.by = float(GROUND_Y)
                    self.vy = 0.0
                    if self.attack_type == "kick":
                        self.attack_type = None

            if self.attack_type and now >= self.attack_until:
                self.attack_type = None

            # 2. Enemy AI & spawn
            if not self.game_over:
                if self.enemy is None:
                    if now >= self.next_spawn_at:
                        self._spawn_enemy(now)
                else:
                    self._update_enemy(now)

            # 3. Check Bruce attack hit detection
            if not self.game_over and self.attack_type and not self.attack_hit_done and self.enemy is not None:
                e = self.enemy
                b_center = self.bx + 3.5
                e_center = e["x"] + 3.5
                dx = (e_center - b_center) * self.facing
                reach = 10.0 if self.attack_type == "kick" else 9.0
                if -1.0 <= dx <= reach and abs(self.by - e["y"]) <= 4.5:
                    self.attack_hit_done = True
                    dmg = 2 if self.attack_type == "kick" else 1
                    e["hp"] -= dmg
                    sx = max(1, min(14, int(round(e_center))))
                    sy = max(2, min(11, int(round(self.by - 6))))
                    self.spark = (sx, sy, self.attack_type == "kick", now + 0.20)
                    self.shake_until = now + 0.16
                    if e["hp"] <= 0:
                        pts = 200 if e["kind"] == "yamo" else 100
                        self.score += pts
                        self.kos += 1
                        self.audio.play_sfx("ko")
                        self.enemy = None
                        self.victory_until = now + 0.55
                        self.next_spawn_at = now + 1.55
                        self.last_event = f"💥 KO! +{pts} (SCORE {self.score})"
                    else:
                        e["state"] = "stagger"
                        e["state_until"] = now + 0.42
                        e["x"] = max(-2.0, min(13.0, e["x"] + self.facing * 3.0))
                        self.audio.play_sfx("hit")
                        self.last_event = "💥 DIRECT HIT!"

            pixels = self._render(now)
            status = (
                f"HP: {'♥'*self.hp}{'·'*(3-self.hp)} | "
                f"SCORE: {self.score:<5} | KOs: {self.kos:<2} | "
                f"SID: {'ON ' if self.audio.enabled else 'OFF'} | {self.last_event}"
            )
            return pixels, status

    def _update_enemy(self, now: float) -> None:
        e = self.enemy
        assert e is not None
        speed_step = 0.26 if e["kind"] == "ninja" else 0.34
        b_center = self.bx + 3.5
        e_center = e["x"] + 3.5
        e["facing"] = -1 if e_center > b_center else 1
        dist = abs(e_center - b_center)

        if e["state"] == "stagger":
            if now >= e["state_until"]:
                e["state"] = "approach"
            return

        if e["state"] == "approach":
            if dist <= 6.2:
                e["state"] = "windup"
                e["frame"] = 1
                e["state_until"] = now + (0.48 if e["kind"] == "ninja" else 0.58)
                e["struck"] = False
            elif now >= e["next_step"]:
                e["x"] += e["facing"] * 1.4
                e["frame"] = (e["frame"] + 1) % 2
                e["next_step"] = now + speed_step
        elif e["state"] == "windup":
            if now >= e["state_until"]:
                e["state"] = "strike"
                e["frame"] = 2
                e["state_until"] = now + 0.28
        elif e["state"] == "strike":
            if not e["struck"]:
                e["struck"] = True
                if e["kind"] == "yamo":
                    self.shake_until = now + 0.14
                # Check if Bruce gets hit (unless ducking Ninja or jumping over!)
                dodged_duck = (e["kind"] == "ninja" and now < self.duck_until)
                dodged_jump = (self.by < GROUND_Y - 2.0)
                if dist <= 7.0 and not dodged_duck and not dodged_jump and now >= self.invuln_until:
                    self.hp = max(0, self.hp - 1)
                    self.hurt_until = now + 0.30
                    self.invuln_until = now + 1.10
                    self.shake_until = now + 0.20
                    self.bx = max(-1.0, min(10.0, self.bx + e["facing"] * 2.0))
                    self.audio.play_sfx("hurt")
                    if self.hp <= 0:
                        self.game_over = True
                        self.last_event = f"💀 GAME OVER! SCORE {self.score} (PULL LEVER TO RETRY)"
                    else:
                        self.last_event = f"💢 HIT! HP {self.hp}/3"
                elif dodged_duck:
                    self.last_event = "✨ DUCKED NINJA STRIKE!"
            if now >= e["state_until"]:
                e["state"] = "approach"
                e["frame"] = 0
                e["next_step"] = now + 0.35

    def _paste_rgba(self, canvas: Image.Image, spr: Image.Image, x: int, bottom_y: int) -> None:
        y = bottom_y - spr.height
        sx0 = max(0, -x)
        sy0 = max(0, -y)
        sx1 = min(spr.width, 16 - x)
        sy1 = min(spr.height, 16 - y)
        if sx1 > sx0 and sy1 > sy0:
            crop = spr.crop((sx0, sy0, sx1, sy1))
            canvas.alpha_composite(crop, (max(0, x), max(0, y)))

    def _render(self, now: float) -> List[Pixel]:
        shake_y = 1 if (now < self.shake_until and int(now * 30) % 2 == 0) else 0
        sky = (120, 24, 24) if (self.game_over or now < self.hurt_until) else SKY
        cv = Image.new("RGBA", (16, 16), sky + (255,))

        # Brown C64 dojo floor
        for y in range(13, 16):
            sy = max(0, min(15, y + shake_y))
            for x in range(16):
                c = FLOOR if y == 13 else (FLOOR_DARK if (x + y) % 2 == 0 else FLOOR)
                cv.putpixel((x, sy), c + (255,))

        # Top HUD row (y=0): HP pips left, KO pips right
        for i in range(3):
            col = (80, 245, 95) if i < self.hp else (70, 35, 35)
            cv.putpixel((i * 2, 0), col + (255,))
        ko_pips = min(5, self.kos)
        for i in range(ko_pips):
            cv.putpixel((15 - i, 0), (255, 220, 50, 255))

        # Draw enemy
        if self.enemy is not None:
            e = self.enemy
            bank = (
                (self.ninja_r if e["facing"] > 0 else self.ninja_l)
                if e["kind"] == "ninja"
                else (self.yamo_r if e["facing"] > 0 else self.yamo_l)
            )
            spr = bank[e["frame"] % len(bank)]
            self._paste_rgba(cv, spr, int(round(e["x"])), int(round(e["y"])) + shake_y)

        # Choose Bruce sprite
        blink_hide = (now < self.invuln_until and not self.game_over and int(now * 16) % 2 == 0)
        if not blink_hide:
            r_dir = self.facing >= 0
            if self.attack_type == "punch":
                spr = self.b_punch_r[0] if r_dir else self.b_punch_l[0]
                px = int(round(self.bx)) if r_dir else int(round(self.bx - 5))
            elif self.attack_type == "kick":
                spr = self.b_act_r[6] if r_dir else self.b_act_l[6]
                px = int(round(self.bx)) if r_dir else int(round(self.bx - 6))
            elif now < self.victory_until:
                spr = self.b_act_r[8] if r_dir else self.b_act_l[8]
                px = int(round(self.bx))
            elif self.by < GROUND_Y - 0.4:
                spr = self.b_act_r[5] if r_dir else self.b_act_l[5]
                px = int(round(self.bx))
            elif now < self.duck_until:
                spr = self.b_act_r[4] if r_dir else self.b_act_l[4]
                px = int(round(self.bx))
            elif now < self.run_anim_until:
                bank = self.b_run_r if r_dir else self.b_run_l
                spr = bank[self.run_step % len(bank)]
                px = int(round(self.bx))
            else:
                spr = self.b_act_r[0] if r_dir else self.b_act_l[0]
                px = int(round(self.bx))
            self._paste_rgba(cv, spr, px, int(round(self.by)) + shake_y)

        # Impact spark
        if self.spark and now < self.spark[3]:
            sx, sy, big, _ = self.spark
            pts = [
                (0, 0, (255, 255, 255)),
                (-1, 0, (255, 230, 60)),
                (1, 0, (255, 230, 60)),
                (0, -1, (255, 230, 60)),
                (0, 1, (255, 230, 60)),
            ]
            if big:
                pts += [
                    (-1, -1, (255, 95, 30)),
                    (1, -1, (255, 95, 30)),
                    (-1, 1, (255, 95, 30)),
                    (1, 1, (255, 95, 30)),
                ]
            for dx, dy, col in pts:
                xx, yy = sx + dx, sy + dy
                if 0 <= xx < 16 and 0 <= yy < 16:
                    cv.putpixel((xx, yy), col + (255,))

        return list(cv.convert("RGB").getdata())


def run_bruce_game(cfg: Optional[Dict[str, Any]] = None, enable_music: bool = True) -> None:
    cfg = cfg or load_config()
    mac = cfg["mac"]

    sid_wav = AUDIO_DIR / "c64_bruce_lee_sid.wav"
    audio = SidAudioEngine(sid_wav, enabled=enable_music)
    game = BruceLeeGame(audio)

    conn = DitooConnection(mac, brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
    conn.connect(ensure_bt_if_no_avrcp=True, has_avrcp_fn=lambda: bool(find_ditoo_avrcp_devices(mac)))

    # Lock Ditoo hardware volume to the middle (8/15) and auto-recenter after every +/- press
    # so Up (Jump) and Down (Duck) never hit min/max ceiling and speaker volume stays steady!
    MID_VOL = 12
    stop_event = threading.Event()
    started_at = time.monotonic()
    last_lever = [0.0]
    last_sun = [0.0]
    ignore_vol_until = [started_at + 0.5]

    avrcp = AvrcpWatcher(mac, lambda act: handle_action(act), stop_event)
    rf_parser = RfcommButtonParser()

    def recenter_volume() -> None:
        rf_parser.last_vol = MID_VOL
        ignore_vol_until[0] = time.monotonic() + 0.16
        conn.send_packet(cmd_volume(MID_VOL))

    recenter_volume()

    def handle_action(action: str, detail: str = "") -> None:
        now = time.monotonic()
        if action == "lever":
            if now - last_lever[0] < 0.18:
                return
            last_lever[0] = now
        elif action == "sun":
            if now - started_at < 1.2 or now - last_sun[0] < 0.25:
                return
            last_sun[0] = now
        game.on_input(action)

    avrcp.start()

    def rfcomm_rx() -> None:
        while not stop_event.is_set():
            try:
                chunk = conn.recv_chunk(1024)
            except BlockingIOError:
                continue
            except OSError:
                conn.reconnect_loop(stop_event, has_avrcp_fn=lambda: avrcp.has_avrcp)
                recenter_volume()
                continue
            if not chunk:
                continue
            for ev, _val in rf_parser.feed(chunk, has_avrcp=avrcp.has_avrcp):
                if ev in ("vol_up", "vol_down"):
                    if time.monotonic() < ignore_vol_until[0]:
                        rf_parser.last_vol = MID_VOL
                        continue
                    handle_action(ev)
                    recenter_volume()
                elif ev in ("sun", "lever"):
                    handle_action(ev)

    threading.Thread(target=rfcomm_rx, daemon=True).start()

    # Optional non-blocking terminal keyboard reader so you can also play/quit from terminal
    old_tty = None
    is_tty = sys.stdin.isatty()
    if is_tty:
        try:
            old_tty = termios.tcgetattr(sys.stdin.fileno())
            tty.setcbreak(sys.stdin.fileno())
        except Exception:
            old_tty = None

    def poll_keyboard() -> None:
        if not is_tty:
            return
        while select.select([sys.stdin], [], [], 0.0)[0]:
            ch = os.read(sys.stdin.fileno(), 1)
            if not ch:
                break
            if ch == b"\x1b":
                if select.select([sys.stdin], [], [], 0.02)[0]:
                    seq = os.read(sys.stdin.fileno(), 2)
                    if seq == b"[D":
                        handle_action("prev")
                    elif seq == b"[C":
                        handle_action("next")
                    elif seq == b"[A":
                        handle_action("vol_up")
                    elif seq == b"[B":
                        handle_action("vol_down")
            elif ch in (b"a", b"A"):
                handle_action("prev")
            elif ch in (b"d", b"D"):
                handle_action("next")
            elif ch in (b"w", b"W"):
                handle_action("vol_up")
            elif ch in (b"s", b"S"):
                handle_action("vol_down")
            elif ch in (b" ", b"f", b"F"):
                handle_action("lever")
            elif ch in (b"m", b"M"):
                handle_action("sun")
            elif ch in (b"r", b"R"):
                handle_action("restart")
            elif ch in (b"q", b"Q", b"\x03"):
                stop_event.set()

    audio.start()
    print("\n=== 🥋 C64 BRUCE LEE — PLAYABLE DITOO EDITION (1984 SID) ===", flush=True)
    print("  Ditoo Controls: [◀] Left | [▶] Right | [+] Jump | [−] Duck | [LEVER] Fist Punch (Flying Kick in mid-air!) | [☼] SID Mute", flush=True)
    print("  Keyboard also works: Arrows/WASD + Space (Punch) + M (Mute) + R (Restart) + Q (Quit)\n", flush=True)

    last_status = ""
    fps = 12.0
    frame_dt = 1.0 / fps
    last_t = time.monotonic()

    try:
        while not stop_event.is_set():
            poll_keyboard()
            now = time.monotonic()
            dt = min(0.15, max(0.01, now - last_t))
            last_t = now

            pixels, status = game.step(dt)
            pkt = encode_16x16_frame(pixels)
            if not conn.send_packet(pkt):
                conn.reconnect_loop(stop_event, has_avrcp_fn=lambda: avrcp.has_avrcp)
            if status != last_status:
                print(f"\r{status:<86}", end="", flush=True)
                last_status = status

            elapsed = time.monotonic() - now
            sleep_for = frame_dt - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        audio.stop()
        if old_tty is not None:
            try:
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_tty)
            except Exception:
                pass
        avrcp.reopen_all()
        conn.close()
        print("\n👋 Bruce Lee game stopped cleanly.", flush=True)
