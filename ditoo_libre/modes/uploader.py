"""Standalone 0x49 multi-frame animation uploader (Terminal -> Curtain -> Pulsing DINGIR)."""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config import load_config, save_custom_viz_slot
from ..core.protocol import DitooConnection, Pixel
from ..visuals import (
    frame_acid_mandala,
    frame_bass_woofer,
    frame_biolab_cell,
    frame_c64_starfield,
    frame_dingir,
    frame_glitch_skull,
    frame_hal_eye,
    frame_hypno_tunnel,
    frame_kawaii_slugs,
    frame_kitt,
    frame_oscilloscope,
    frame_outrun_sun,
    frame_rave_laser,
    frame_tape_vu,
    load_sprite_frames,
)


def build_dingir_boot_frames() -> List[Tuple[List[Pixel], int]]:
    """Build 24 crisp frames: Phosphor terminal -> Crimson velvet curtain -> Pulsing DINGIR."""
    frames: List[Tuple[List[Pixel], int]] = []
    rng = random.Random(42)

    lines = []
    for _ in range(6):
        row_mask = [False] * 16
        row_mask[1] = True
        x = 3
        while x < 14:
            w = rng.randint(2, 4)
            for dx in range(w):
                if x + dx < 15:
                    row_mask[x + dx] = True
            x += w + 1
        lines.append(row_mask)
        px: List[Pixel] = [(0, 10, 2)] * 256
        for li, mask in enumerate(lines):
            y = 1 + li * 2
            for cx, on in enumerate(mask):
                if on:
                    px[y * 16 + cx] = (200, 255, 200) if cx == 1 else (0, 225, 65)
        cy = min(14, 1 + len(lines) * 2)
        px[cy * 16 + 1] = (180, 255, 180)
        px[cy * 16 + 2] = (180, 255, 180)
        frames.append((px, 140))

    ding0 = frame_dingir(0.0)
    for open_w in range(0, 8):
        px = list(ding0)
        left_edge = 7 - open_w
        right_edge = 8 + open_w
        for y in range(16):
            for x in range(16):
                if x <= left_edge or x >= right_edge:
                    if x in (left_edge, right_edge):
                        px[y * 16 + x] = (255, 205, 45)
                    else:
                        fold = 165 if ((x + (y // 5)) % 2 == 0) else 95
                        px[y * 16 + x] = (fold, 8, 22)
        frames.append((px, 220 if open_w == 0 else 140))

    for i in range(10):
        frames.append((frame_dingir(i * 0.45), 180))
    return frames


SPRITE_PRESETS = {
    "bruce": "c64_bruce_kick.gif",
    "bruce-run": "c64_bruce_run.gif",
    "bruce-climb": "c64_bruce_climb.gif",
    "ninja": "c64_ninja_strike.gif",
    "yamo": "c64_yamo_stomp.gif",
}


def build_bruce_fight_frames() -> List[Tuple[List[Pixel], int]]:
    """Single-stage 16x16 C64 Dojo fight with clean sky and full-visibility fighters."""
    from PIL import Image
    from ..config import SPRITES_DIR

    SKY = (52, 114, 198)
    FLOOR = (165, 115, 55)
    FLOOR_DARK = (130, 84, 38)

    # All C64 GIFs share the exact same 3x C64 pixel grid — use ONE uniform scale so
    # Bruce, Ninja, and Yamo NEVER change size between poses!
    UNIFORM_SCALE = 1.0 / 6.0

    def load_rgba_frames(gif_name: str, flip_x: bool = False) -> List[Image.Image]:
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

    b_run_r = load_rgba_frames("c64_bruce_run.gif")
    b_run_l = load_rgba_frames("c64_bruce_run.gif", flip_x=True)
    # c64_bruce_kick.gif authentic 1984 Datasoft C64 poses:
    # 0/9=Guard Stance, 1=Lean Stance, 2=Stride, 3=Front Stance, 4=Duck/Horse Stance,
    # 5=Jump Tuck, 6/7=Full Flying Jump Kick, 8=Arms-Up Victory!
    b_act_r = load_rgba_frames("c64_bruce_kick.gif")
    b_act_l = load_rgba_frames("c64_bruce_kick.gif", flip_x=True)
    # Authentic straight-arm C64 Fist Punch sprite (1984 Datasoft Bruce Lee)!
    b_punch_r = load_rgba_frames("c64_bruce_punch.gif")
    b_punch_l = load_rgba_frames("c64_bruce_punch.gif", flip_x=True)
    ninja = load_rgba_frames("c64_ninja_strike.gif", flip_x=True)
    yamo = load_rgba_frames("c64_yamo_stomp.gif", flip_x=True)

    def make_bg(shake_y: int = 0) -> Image.Image:
        bg = Image.new("RGBA", (16, 16), SKY + (255,))
        for y in range(13, 16):
            sy = max(0, min(15, y + shake_y))
            for x in range(16):
                c = FLOOR if y == 13 else (FLOOR_DARK if (x + y) % 2 == 0 else FLOOR)
                bg.putpixel((x, sy), c + (255,))
        return bg

    def paste_rgba(canvas: Image.Image, spr: Image.Image, x: int, bottom_y: int) -> None:
        y = bottom_y - spr.height
        src_x0 = max(0, -x)
        src_y0 = max(0, -y)
        src_x1 = min(spr.width, 16 - x)
        src_y1 = min(spr.height, 16 - y)
        if src_x1 > src_x0 and src_y1 > src_y0:
            crop = spr.crop((src_x0, src_y0, src_x1, src_y1))
            canvas.alpha_composite(crop, (max(0, x), max(0, y)))

    def draw_spark(canvas: Image.Image, sx: int, sy: int, big: bool = False) -> None:
        pts = [(0, 0, (255, 255, 255)), (-1, 0, (255, 230, 60)), (1, 0, (255, 230, 60)),
               (0, -1, (255, 230, 60)), (0, 1, (255, 230, 60))]
        if big:
            pts += [(-1, -1, (255, 95, 30)), (1, -1, (255, 95, 30)), (-1, 1, (255, 95, 30)), (1, 1, (255, 95, 30))]
        for dx, dy, col in pts:
            xx, yy = sx + dx, sy + dy
            if 0 <= xx < 16 and 0 <= yy < 16:
                canvas.putpixel((xx, yy), col + (255,))

    # 100% authentic 1984 C64 Bruce Lee sprites:
    # Solo patrol (run, horse-stance duck, fist punch, jump tuck) + rare flying kick,
    # punctuated by Black Ninja & Green Yamo fights + authentic Arms-Up Victory (frame 8)!
    # (bruce_bank, b_idx, bx, by, foe_bank, f_idx, fx, fy, spark, shake, ms)
    script = [
        # --- SOLO TRAINING 1: Run right, authentic C64 fist punch, horse stance, run left ---
        (b_run_r,   0,  0, 14, None,  0,  0,  0, None, 0, 125),
        (b_run_r,   1,  2, 14, None,  0,  0,  0, None, 0, 125),
        (b_run_r,   2,  4, 14, None,  0,  0,  0, None, 0, 125),
        (b_act_r,   0,  3, 14, None,  0,  0,  0, None, 0, 115),
        (b_punch_r, 0,  2, 14, None,  0,  0,  0, None, 0, 200),  # Authentic straight-arm C64 fist punch!
        (b_act_r,   4,  3, 14, None,  0,  0,  0, None, 0, 150),  # Horse-stance duck!
        (b_punch_r, 0,  2, 14, None,  0,  0,  0, None, 0, 190),  # Fist punch!
        # Turn left & sprint back across dojo + left fist punch
        (b_run_l,   0,  6, 14, None,  0,  0,  0, None, 0, 125),
        (b_run_l,   1,  4, 14, None,  0,  0,  0, None, 0, 125),
        (b_run_l,   2,  2, 14, None,  0,  0,  0, None, 0, 125),
        (b_punch_l, 0,  1, 14, None,  0,  0,  0, None, 0, 200),  # Authentic left fist punch!
        (b_act_r,   3,  2, 14, None,  0,  0,  0, None, 0, 140),  # Front stance
        (b_run_r,   1,  3, 14, None,  0,  0,  0, None, 0, 130),
        (b_run_r,   2,  1, 14, None,  0,  0,  0, None, 0, 130),
        # --- FIGHT 1: Black Ninja ambushes from right! (Duck -> Fist Punch -> Flying Kick KO!) ---
        (b_run_r,   0,  0, 14, ninja, 0, 11, 14, None, 0, 130),
        (b_run_r,   1,  0, 14, ninja, 1,  8, 14, None, 0, 130),
        (b_act_r,   4,  0, 14, ninja, 2,  6, 14, None, 0, 150),  # Bruce ducks under Ninja strike!
        (b_punch_r, 0,  0, 14, ninja, 3,  7, 14, (11, 6, True), 1, 190),  # Authentic C64 fist smash!
        (b_act_r,   0,  0, 14, ninja, 2,  7, 14, None, 0, 120),
        (b_act_r,   5,  0, 12, ninja, 1,  7, 14, None, 0, 120),  # Jump tuck takeoff!
        (b_act_r,   6,  0, 11, ninja, 2,  8, 13, (11, 7, True), 1, 180),  # Full flying kick!
        (b_act_r,   7,  1, 12, ninja, 3, 11, 13, (12, 8, False), 0, 160),
        (b_act_r,   3,  2, 14, ninja, 1, 14, 13, None, 0, 140),
        # --- SOLO TRAINING 2: Victory arms-up (f8), patrol left & right, 1 rare solo kick ---
        (b_act_r,   8,  3, 14, None,  0,  0,  0, None, 0, 220),  # Arms-Up Victory!
        (b_run_r,   1,  5, 14, None,  0,  0,  0, None, 0, 130),
        (b_punch_l, 0,  2, 14, None,  0,  0,  0, None, 0, 190),  # Left fist punch
        (b_run_l,   0,  4, 14, None,  0,  0,  0, None, 0, 130),
        (b_run_l,   1,  2, 14, None,  0,  0,  0, None, 0, 130),
        (b_act_l,   4,  1, 14, None,  0,  0,  0, None, 0, 150),  # Horse stance
        (b_run_r,   0,  1, 14, None,  0,  0,  0, None, 0, 130),
        (b_run_r,   1,  3, 14, None,  0,  0,  0, None, 0, 130),
        (b_act_r,   5,  2, 12, None,  0,  0,  0, None, 0, 120),  # Jump tuck
        (b_act_r,   6,  1, 11, None,  0,  0,  0, None, 0, 180),  # One rare solo flying kick!
        (b_run_l,   0,  4, 14, None,  0,  0,  0, None, 0, 130),
        (b_run_l,   1,  1, 14, None,  0,  0,  0, None, 0, 130),
        (b_run_r,   0,  0, 14, None,  0,  0,  0, None, 0, 140),
        # --- FIGHT 2: Green Yamo boss stomps in! (Fist combo -> Jump Tuck -> Flying Kick KO!) ---
        (b_run_r,   1,  0, 14, yamo,  0, 11, 14, None, 0, 140),
        (b_run_r,   2,  0, 14, yamo,  1,  8, 14, None, 1, 150),
        (b_punch_r, 0,  0, 14, yamo,  2,  7, 14, (11, 6, False), 0, 180),  # Authentic fist jab!
        (b_act_r,   4,  0, 14, yamo,  3,  6, 14, None, 1, 150),  # Duck Yamo stomp!
        (b_punch_r, 0,  0, 14, yamo,  2,  7, 14, (11, 6, True), 1, 180),   # 2nd fist jab!
        (b_act_r,   5,  0, 12, yamo,  2,  7, 14, None, 0, 120),  # Jump tuck takeoff!
        (b_act_r,   6,  0, 11, yamo,  2,  8, 13, (11, 7, True), 1, 180),  # Full flying kick!
        (b_act_r,   7,  1, 12, yamo,  3, 11, 13, (12, 8, True), 1, 160),
        (b_act_r,   3,  2, 14, yamo,  1, 14, 13, None, 0, 140),
        # --- SOLO COOL-DOWN: Authentic Victory Pose (f8) & jog back to start ---
        (b_act_r,   8,  4, 14, None,  0,  0,  0, None, 0, 220),  # Victory!
        (b_act_r,   3,  4, 14, None,  0,  0,  0, None, 0, 160),
        (b_act_r,   8,  4, 14, None,  0,  0,  0, None, 0, 220),  # Victory!
        (b_run_l,   0,  3, 14, None,  0,  0,  0, None, 0, 140),
        (b_run_l,   1,  1, 14, None,  0,  0,  0, None, 0, 140),
    ]

    frames: List[Tuple[List[Pixel], int]] = []
    for bbank, bi, bx, by, fbank, fi, fx, fy, spark, shake, ms in script:
        cv = make_bg(shake_y=shake)
        if fbank is not None:
            paste_rgba(cv, fbank[fi % len(fbank)], fx, fy)
        paste_rgba(cv, bbank[bi % len(bbank)], bx, by)
        if spark:
            draw_spark(cv, spark[0], spark[1], big=spark[2])
        frames.append((list(cv.convert("RGB").getdata()), ms))
    return frames


def build_sound_reactive_test_frames() -> List[Tuple[List[Pixel], int]]:
    """Build 16 vivid audio-level frames (0..15) for 0xB7 standalone sound-reactive mode.

    Each frame renders a rising neon volcano/EQ pyramid plus a top-row level bar (x=0..level)
    so it is immediately obvious which frame index (0..15) the DitooPro selects with music.
    """
    frames: List[Tuple[List[Pixel], int]] = []
    for level in range(16):
        px: List[Pixel] = [(2, 2, 10)] * 256
        # Top-row frame index ruler: dim cyan trail 0..level with bright white tip at x=level
        for x in range(level + 1):
            px[x] = (255, 255, 255) if x == level else (0, 95, 130)

        for x in range(16):
            dist = abs(x - 7.5) / 7.5
            wave = 1.0 - 0.55 * (dist ** 1.35) + 0.12 * math.sin(x * 1.15 + level * 0.55)
            col_h = max(1, min(14, int(round(1 + level * 0.88 * wave))))
            for step in range(col_h):
                y = 15 - step
                if y <= 1:
                    continue
                ratio = step / 13.0
                if level >= 11 and step >= col_h - 2 and dist < 0.35:
                    color = (255, 245, 190)  # supernova core at high peaks
                elif ratio < 0.28:
                    color = (255, 35, 65)    # crimson base
                elif ratio < 0.56:
                    color = (255, 155, 20)   # amber/gold mid
                elif ratio < 0.80:
                    color = (35, 245, 130)   # neon green
                else:
                    color = (0, 235, 255)    # electric cyan peak
                px[y * 16 + x] = color
        frames.append((px, 500))
    return frames


def build_kitt_reactive_frames() -> List[Tuple[List[Pixel], int]]:
    """Build 16 Knight Rider K.I.T.T. audio-level frames (0..15) for 0xB7 standalone mode.

    Uses a balanced power curve so quiet/mid listening volumes sweep smoothly through
    NORMAL -> AUTO -> PURSUIT while reserving overdrive highlights for frames 14..15.
    """
    frames: List[Tuple[List[Pixel], int]] = []
    frames.append((frame_kitt(0.0, level=0.0, left=0.0, right=0.0, cruise_mode="normal"), 500))
    for i in range(1, 16):
        lv = min(1.0, (i / 14.5) ** 0.80)
        side = min(1.0, lv * 0.96)
        px = frame_kitt(i * 0.25, level=lv, left=side, right=side, cruise_mode="dynamic")
        if i == 14:
            for y in (4, 5, 6):
                for x in (7, 8):
                    px[y * 16 + x] = (255, 110, 60)
        elif i == 15:
            for y in (4, 5, 6):
                for x in (7, 8):
                    px[y * 16 + x] = (255, 140, 80)
            for y in (7, 8, 10, 11, 13, 14):
                for x in (1, 2, 13, 14):
                    px[y * 16 + x] = (255, 50, 42)
        frames.append((px, 500))
    return frames


def build_level_reactive_frames(render_fn: Callable[[float, Optional[float]], List[Pixel]]) -> List[Tuple[List[Pixel], int]]:
    """Build 16 balanced 0xB7 audio-level frames from any frame_<name>(t, level=...) renderer."""
    out: List[Tuple[List[Pixel], int]] = []
    for i in range(16):
        lv = 0.0 if i == 0 else min(1.0, (i / 14.5) ** 0.80)
        out.append((render_fn(0.0, level=lv), 500))
    return out


SOUND_REACTIVE_PRESETS: Dict[str, Tuple[str, Callable[[], List[Tuple[List[Pixel], int]]]]] = {
    "reactive-pulse": ("Reactive Pulse", build_sound_reactive_test_frames),
    "kitt": ("K.I.T.T.", build_kitt_reactive_frames),
    "oscilloscope": ("CRT Oscilloscope", lambda: build_level_reactive_frames(frame_oscilloscope)),
    "hal_eye": ("HAL 9000 Iris", lambda: build_level_reactive_frames(frame_hal_eye)),
    "biolab_cell": ("Biolab Mitosis", lambda: build_level_reactive_frames(frame_biolab_cell)),
    "tape_vu": ("Analog Tape VU", lambda: build_level_reactive_frames(frame_tape_vu)),
    "outrun_sun": ("Outrun Horizon", lambda: build_level_reactive_frames(frame_outrun_sun)),
    "rave_laser": ("Techno Laser X", lambda: build_level_reactive_frames(frame_rave_laser)),
    "acid_mandala": ("Acid Mandala", lambda: build_level_reactive_frames(frame_acid_mandala)),
    "glitch_skull": ("Glitch Skull", lambda: build_level_reactive_frames(frame_glitch_skull)),
    "bass_woofer": ("Dub Subwoofer", lambda: build_level_reactive_frames(frame_bass_woofer)),
    "hypno_tunnel": ("Op-Art Tunnel", lambda: build_level_reactive_frames(frame_hypno_tunnel)),
}


def build_kawaii_slugs_frames() -> List[Tuple[List[Pixel], int]]:
    """Build 32 crisp standalone 0x49 frames of a wandering kawaii meadow slug (6.4 s loop)."""
    return [(frame_kawaii_slugs(i * 0.2 + 0.01), 170) for i in range(32)]


def build_preset_frames(preset: str = "dingir") -> List[Tuple[List[Pixel], int]]:
    """Build standalone 0x49 / 0xB7 animation frames for a named preset."""
    p = preset.lower()
    if p == "dingir":
        return build_dingir_boot_frames()
    if p == "bruce-fight":
        return build_bruce_fight_frames()
    if p in ("kawaii-slugs", "kawaii_slugs"):
        return build_kawaii_slugs_frames()
    if p in SOUND_REACTIVE_PRESETS:
        return SOUND_REACTIVE_PRESETS[p][1]()
    if p == "starfield":
        return [(frame_c64_starfield(i * 0.14), 100) for i in range(24)]
    if p in SPRITE_PRESETS:
        raw = load_sprite_frames(SPRITE_PRESETS[p], (64, 128, 210), (165, 115, 55))
        return [(px, max(80, int(dur * 1000))) for px, dur in raw]
    raise ValueError(f"Unknown preset '{preset}'")


def upload_default_loop(cfg: Optional[Dict[str, Any]] = None, preset: str = "dingir") -> None:
    cfg = cfg or load_config()
    frames = build_preset_frames(preset)
    conn = DitooConnection(cfg["mac"], brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
    try:
        total = conn.upload_anim(frames)
        print(f"✅ Uploaded '{preset}' ({len(frames)} frames, {total} bytes) via 0x49 — Ditoo now loops standalone!", flush=True)
    finally:
        conn.close()


def upload_sound_reactive_loop(
    cfg: Optional[Dict[str, Any]] = None,
    preset: str = "reactive-pulse",
    slot: int = 2,
) -> None:
    cfg = cfg or load_config()
    p_low = preset.lower()
    raw_frames = build_preset_frames(preset)
    if len(raw_frames) != 16:
        frames = [(raw_frames[(i * len(raw_frames)) // 16][0], 500) for i in range(16)]
    else:
        frames = raw_frames
    viz_id = 11 + slot
    conn = DitooConnection(cfg["mac"], brightness=int(cfg["brightness"]), channel=int(cfg.get("channel", 0)))
    try:
        total = conn.upload_sound_reactive(frames, slot=slot, activate_viz_id=viz_id)
        label = SOUND_REACTIVE_PRESETS[p_low][0] if p_low in SOUND_REACTIVE_PRESETS else preset
        save_custom_viz_slot(viz_id, slot, label, frames[min(len(frames) - 1, 10)][0])
        print(
            f"✅ Uploaded sound-reactive '{preset}' ({len(frames)} frames, {total} bytes) via 0xB7 (viz #{viz_id})!",
            flush=True,
        )
    finally:
        conn.close()
