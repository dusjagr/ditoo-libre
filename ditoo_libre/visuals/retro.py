"""Retro plasmas, DOOM/C64 fire, HAL 9000 lens, ATtiny85, and C64 Bruce Lee sprites."""
from __future__ import annotations

import math
from pathlib import Path
import random
import subprocess
from typing import Dict, List, Optional, Tuple

from ..config import SPRITES_DIR

Pixel = Tuple[int, int, int]

DOJO_THEMES = [
    ("C64 Sky Dojo", (64, 128, 210), (165, 115, 55)),
    ("Sunset Temple", (225, 110, 45), (120, 40, 25)),
    ("Mystic Violet", (115, 65, 185), (55, 165, 145)),
    ("Cyber Matrix", (25, 145, 95), (20, 65, 55)),
    ("Golden Palace", (215, 180, 60), (140, 70, 35)),
]

PLASMA_PALETTES: Dict[str, List[Pixel]] = {
    "plasma_cosmic": [
        (10, 0, 30), (35, 0, 80), (90, 0, 160), (180, 0, 220),
        (255, 20, 140), (255, 90, 20), (255, 210, 0), (80, 255, 160),
        (0, 220, 255), (0, 100, 255), (20, 30, 150), (0, 255, 255),
    ],
    "plasma_copper": [
        (24, 10, 4), (48, 22, 8), (78, 36, 12), (112, 52, 16),
        (148, 72, 22), (185, 96, 28), (220, 128, 38), (245, 168, 55),
        (195, 105, 32), (130, 58, 18), (85, 38, 12), (42, 18, 6),
    ],
    "plasma_lava": [
        (20, 8, 4), (45, 16, 6), (82, 26, 8), (125, 42, 10),
        (168, 62, 14), (210, 92, 18), (255, 145, 25), (255, 205, 60),
        (200, 85, 16), (135, 44, 10), (70, 22, 6), (32, 12, 4),
    ],
    "plasma_bark": [
        (28, 14, 6), (56, 28, 10), (92, 48, 16), (128, 72, 24),
        (150, 95, 32), (118, 92, 24), (72, 88, 20), (42, 68, 18),
        (68, 52, 16), (105, 58, 18), (64, 32, 10), (36, 18, 8),
    ],
}

_FIRE_BUF = [0.0] * 256
_FIRE_PAL: List[Pixel] = [
    (4, 2, 2), (24, 6, 2), (56, 14, 2), (96, 24, 4),
    (145, 40, 6), (195, 65, 8), (235, 105, 12), (255, 155, 22),
    (255, 205, 55), (255, 245, 150), (255, 255, 230),
]


def frame_plasma_palette(t: float, pal_key: str = "plasma_cosmic") -> List[Pixel]:
    """16x16 smooth organic plasma using the chosen color palette."""
    palette = PLASMA_PALETTES[pal_key]
    n = len(palette)
    pixels: List[Pixel] = []
    speed = 1.6 if pal_key != "plasma_cosmic" else 2.2
    for y in range(16):
        for x in range(16):
            v = (
                math.sin(x * 0.42 + t * speed)
                + math.sin(y * 0.42 - t * (speed * 0.8))
                + math.sin((x + y) * 0.28 + t * (speed * 0.65))
                + math.sin(math.hypot(x - 7.5, y - 7.5) * 0.55 - t * (speed * 1.2))
            )
            idx = int(((v + 4.0) / 8.0) * n) % n
            pixels.append(palette[idx])
    return pixels


def frame_fire_pit(t: float) -> List[Pixel]:
    """Classic C64 / DOOM procedural 16x16 fire rising from hot embers."""
    for x in range(16):
        _FIRE_BUF[15 * 16 + x] = random.uniform(0.65, 1.0)
    for y in range(15):
        for x in range(16):
            below = _FIRE_BUF[(y + 1) * 16 + x]
            bl = _FIRE_BUF[(y + 1) * 16 + ((x - 1) % 16)]
            br = _FIRE_BUF[(y + 1) * 16 + ((x + 1) % 16)]
            cool = random.uniform(0.04, 0.14)
            _FIRE_BUF[y * 16 + x] = max(0.0, (below * 0.55 + bl * 0.225 + br * 0.225) - cool)
    n = len(_FIRE_PAL) - 1
    return [_FIRE_PAL[min(n, int(v * n))] for v in _FIRE_BUF]


def frame_hal9000(t: float, talking: bool = False) -> List[Pixel]:
    """Iconic 16x16 HAL 9000 glowing red camera lens (pulses sharply when talking)."""
    pixels: List[Pixel] = [(2, 2, 4)] * 256
    if talking:
        voice = min(1.15, 0.55 + 0.45 * abs(math.sin(t * 15.0) * math.cos(t * 6.7) + 0.35 * math.sin(t * 23.0)))
    else:
        voice = 0.72 + 0.18 * math.sin(t * 2.4)

    for y in range(16):
        for x in range(16):
            dx = x - 7.5
            dy = y - 7.5
            r = math.hypot(dx, dy)
            if r > 7.5:
                c: Pixel = (6, 6, 10)
            elif r > 6.1:
                shine = max(0.0, (-dx - dy) / 10.0)
                v = int(75 + 115 * shine)
                c = (v, v, min(255, v + 12))
            elif r > 5.3:
                c = (12, 4, 4)
            else:
                norm = r / 5.3
                if r < 1.25:
                    c = (255, int(min(255, 220 * voice)), int(min(255, 110 * voice)))
                elif r < 2.3:
                    c = (255, int(min(170, 95 * voice)), 0)
                else:
                    red = int(min(255, max(28, (1.0 - norm * 0.82) * 255 * voice)))
                    c = (red, 0, 0)
                if -3.6 <= dx <= -1.6 and -3.6 <= dy <= -1.6 and abs(r - 3.3) < 0.75:
                    c = (min(255, c[0] + 65), min(255, c[1] + 55), min(255, c[2] + 55))
            pixels[y * 16 + x] = c
    return pixels


def frame_attiny(t: float) -> List[Pixel]:
    """16x16 glowing ATtiny85 DIP-8 chip with pulsing golden pins & electric sparks."""
    pixels: List[Pixel] = [(2, 0, 12)] * 256

    def put(x: int, y: int, c: Pixel) -> None:
        if 0 <= x < 16 and 0 <= y < 16:
            pixels[y * 16 + x] = c

    pulse = int(40 + 30 * math.sin(t * 4.0))
    border = (pulse, 180, 255)
    for y in range(3, 13):
        for x in range(4, 12):
            put(x, y, border if (x in (4, 11) or y in (3, 12)) else (24, 24, 36))
    put(5, 4, (255, 80, 0))
    for i, py in enumerate((4, 6, 9, 11)):
        glow = int(140 + 115 * math.sin(t * 6.0 + i * 1.2))
        pin_c = (255, glow, 20)
        for px in (2, 3, 12, 13):
            put(px, py, pin_c)
    core = max(0, min(255, int(135 + 120 * math.sin(t * 5.0))))
    for y in range(6, 10):
        for x in range(6, 10):
            put(x, y, (core, 20, 255))
    for _ in range(4):
        put(random.choice((0, 1, 14, 15)), random.randint(0, 15), (0, 255, 220))
    return pixels


def frame_god_eye(t: float) -> List[Pixel]:
    """16x16 Ancient Technomancy Eye looking around & pulsing."""
    pixels: List[Pixel] = [(0, 0, 0)] * 256
    px_c = 7.5 + math.sin(t * 1.7) * 2.2
    py_c = 7.5 + math.cos(t * 1.1) * 1.2
    blink = abs(math.sin(t * 0.6))
    open_h = 1.0 if blink > 0.12 else blink / 0.12
    for y in range(16):
        for x in range(16):
            dx = (x - 7.5) / 7.5
            dy = (y - 7.5) / (5.5 * max(0.15, open_h))
            d2 = dx * dx + dy * dy
            if d2 <= 1.0:
                di = math.hypot(x - px_c, y - py_c)
                if di < 1.6:
                    c: Pixel = (0, 0, 0)
                elif di < 3.4:
                    c = (255, int(120 + 120 * math.sin(t * 5.0 + di)), 0)
                else:
                    c = (220, 240, 255)
            elif d2 <= 1.25:
                c = (140, 0, 220)
            else:
                c = (6, 0, 16)
            pixels[y * 16 + x] = c
    return pixels


def load_sprite_frames(
    gif_name: str,
    sky_rgb: Pixel = (64, 128, 210),
    floor_rgb: Pixel = (165, 115, 55),
    sprites_dir: Path | None = None,
) -> List[Tuple[List[Pixel], float]]:
    """Load C64 GIF composited onto the chosen dojo sky/floor theme."""
    path = Path(gif_name)
    if not path.is_absolute():
        path = (sprites_dir or SPRITES_DIR) / gif_name
    try:
        from PIL import Image

        im = Image.open(path)
        raw_frames = []
        durations = []
        try:
            while True:
                raw_frames.append(im.convert("RGBA"))
                durations.append(max(0.08, im.info.get("duration", 140) / 1000.0))
                im.seek(im.tell() + 1)
        except EOFError:
            pass

        union_bbox = None
        for f in raw_frames:
            bb = f.getbbox()
            if bb:
                if union_bbox is None:
                    union_bbox = list(bb)
                else:
                    union_bbox[0] = min(union_bbox[0], bb[0])
                    union_bbox[1] = min(union_bbox[1], bb[1])
                    union_bbox[2] = max(union_bbox[2], bb[2])
                    union_bbox[3] = max(union_bbox[3], bb[3])

        bg = Image.new("RGBA", (16, 16), sky_rgb + (255,))
        for y in range(13, 16):
            for x in range(16):
                bg.putpixel((x, y), floor_rgb + (255,))

        out: List[Tuple[List[Pixel], float]] = []
        for f, dur in zip(raw_frames, durations):
            if union_bbox:
                f = f.crop(tuple(union_bbox))
            w, h = f.size
            scale = min(16.0 / max(1, w), 16.0 / max(1, h))
            nw = max(1, int(round(w * scale)))
            nh = max(1, int(round(h * scale)))
            resized = f.resize((nw, nh), Image.NEAREST)
            canvas = bg.copy()
            ox = (16 - nw) // 2
            oy = max(0, 14 - nh)
            canvas.alpha_composite(resized, (ox, oy))
            out.append((list(canvas.convert("RGB").getdata()), dur))
        return out
    except Exception:
        cmd = [
            "ffmpeg", "-v", "error",
            "-f", "lavfi", "-i", "color=c=#4080D2:s=16x16",
            "-i", str(path),
            "-filter_complex",
            "[1:v]scale=16:16:force_original_aspect_ratio=decrease:flags=neighbor[fg];"
            "[0:v][fg]overlay=(W-w)/2:(H-h)/2:shortest=1",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        data = res.stdout
        frame_size = 16 * 16 * 3
        out = []
        for i in range(len(data) // frame_size):
            chunk = data[i * frame_size : (i + 1) * frame_size]
            pixels = [(chunk[j], chunk[j + 1], chunk[j + 2]) for j in range(0, frame_size, 3)]
            out.append((pixels, 0.14))
        return out


def load_sprite_raw(gif_name: str, sprites_dir: Path | None = None) -> List[Tuple[List[Pixel], float]]:
    return load_sprite_frames(gif_name, (64, 128, 210), (165, 115, 55), sprites_dir=sprites_dir)


# Precomputed deterministic 3D starfield seeds (angle, radius, phase, VIC-II tint)
_C64_STAR_TINTS: List[Pixel] = [
    (255, 255, 255),
    (110, 235, 255),
    (255, 230, 110),
    (195, 140, 255),
    (140, 255, 210),
]
_C64_STARS = [
    (
        math.cos(i * 2.399963229728653) * (0.45 + 0.55 * ((i * 37) % 100) / 100.0),
        math.sin(i * 2.399963229728653) * (0.45 + 0.55 * ((i * 37) % 100) / 100.0),
        (i * 0.61803398875) % 1.0,
        _C64_STAR_TINTS[i % len(_C64_STAR_TINTS)],
    )
    for i in range(30)
]


def frame_c64_starfield(t: float) -> List[Pixel]:
    """1984 Commodore 64 3D hyper-warp starfield with perspective trails."""
    buf: List[List[int]] = [[3, 5, 18] for _ in range(256)]

    # Subtle pulsing warp-core glow at center
    core_pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    for y in range(6, 10):
        for x in range(6, 10):
            d = math.hypot(x - 7.5, y - 7.5)
            if d < 2.2:
                g = max(0.0, 1.0 - d / 2.2) * (0.28 + 0.22 * core_pulse)
                idx = y * 16 + x
                buf[idx][0] = min(255, buf[idx][0] + int(35 * g))
                buf[idx][1] = min(255, buf[idx][1] + int(65 * g))
                buf[idx][2] = min(255, buf[idx][2] + int(140 * g))

    speed = 0.52
    for sx, sy, phase, (tr, tg, tb) in _C64_STARS:
        z = 1.0 - ((t * speed + phase) % 0.94)  # 1.0 -> 0.06
        if z < 0.06:
            continue
        inv_z = 1.0 / (z * 1.15)
        px = 7.5 + sx * inv_z * 2.1
        py = 7.5 + sy * inv_z * 2.1
        ix, iy = int(round(px)), int(round(py))
        bright = max(0.08, min(1.0, (1.05 - z) ** 1.25))

        # Trailing warp streak slightly closer to center
        if z < 0.68:
            z_tail = z + 0.11
            inv_zt = 1.0 / (z_tail * 1.15)
            tx = int(round(7.5 + sx * inv_zt * 2.1))
            ty = int(round(7.5 + sy * inv_zt * 2.1))
            if 0 <= tx < 16 and 0 <= ty < 16 and (tx != ix or ty != iy):
                tb_mul = bright * 0.42
                tidx = ty * 16 + tx
                buf[tidx][0] = min(255, max(buf[tidx][0], int(tr * tb_mul)))
                buf[tidx][1] = min(255, max(buf[tidx][1], int(tg * tb_mul)))
                buf[tidx][2] = min(255, max(buf[tidx][2], int(tb * tb_mul)))

        if 0 <= ix < 16 and 0 <= iy < 16:
            idx = iy * 16 + ix
            buf[idx][0] = min(255, max(buf[idx][0], int(tr * bright)))
            buf[idx][1] = min(255, max(buf[idx][1], int(tg * bright)))
            buf[idx][2] = min(255, max(buf[idx][2], int(tb * bright)))

    return [(r, g, b) for r, g, b in buf]


def frame_kitt(
    t: float,
    level: Optional[float] = None,
    left: Optional[float] = None,
    right: Optional[float] = None,
    cruise_mode: str = "normal",
) -> List[Pixel]:
    """Knight Rider K.I.T.T. 16x16 Voice Box: 3 crimson modulator bars, side warning pods & mode lens."""
    if level is None:
        syllable = abs(math.sin(t * 7.8) * 0.65 + math.sin(t * 13.4) * 0.35)
        gate = 0.25 + 0.75 * max(0.0, math.sin(t * 1.9 + 0.4 * math.sin(t * 0.7)))
        c_lvl = max(0.05, min(1.0, syllable * gate))
    else:
        c_lvl = max(0.0, min(1.0, float(level)))

    l_lvl = c_lvl * 0.68 if left is None else max(0.0, min(1.0, float(left)))
    r_lvl = c_lvl * 0.68 if right is None else max(0.0, min(1.0, float(right)))
    # Flanking columns sit slightly narrower than center main voice bar for authentic K.I.T.T. silhouette
    if left is not None:
        l_lvl = min(1.0, l_lvl * 0.78)
    if right is not None:
        r_lvl = min(1.0, r_lvl * 0.78)

    buf: List[Pixel] = [(0, 0, 0)] * 256

    # Left (x=1..2) & Right (x=13..14) dashboard warning pods:
    # Top 2 rows amber-yellow (ALT / OIL PRESS, AUX / SAT COMM), bottom 3 red (OIL TEMP / EGT / FUEL, ACC / RADAR / MP1)
    pod_rows = (
        (1, (230, 190, 20)),
        (4, (230, 190, 20)),
        (7, (235, 22, 28)),
        (10, (235, 22, 28)),
        (13, (235, 22, 28)),
    )
    for y0, col in pod_rows:
        for dy in (0, 1):
            for x in (1, 2, 13, 14):
                buf[(y0 + dy) * 16 + x] = col

    # Center 3-column crimson Voice Modulator (y=0..10, symmetric around y=5)
    # Center column is double-wide (x=7..8); side columns are x=5 and x=10
    def _draw_voice_col(xs: Tuple[int, ...], amp: float) -> None:
        reach = int(round(amp * 5.0))
        for y in range(11):
            dist = abs(y - 5)
            if amp > 0.03 and dist <= reach:
                if dist == 0:
                    color = (255, 65, 45)
                elif dist == reach and amp < 0.92:
                    color = (165, 0, 10)
                else:
                    color = (255, 0, 10)
            else:
                color = (16, 0, 2)
            for x in xs:
                buf[y * 16 + x] = color

    _draw_voice_col((5,), l_lvl)
    _draw_voice_col((7, 8), c_lvl)
    _draw_voice_col((10,), r_lvl)

    # Bottom Mode Indicator (y=12..15): left bar (x=5) + mode lens (x=7..10)
    mode = (cruise_mode or "normal").strip().lower()
    if mode == "dynamic":
        if c_lvl >= 0.80:
            active_mode = "pursuit"
        elif c_lvl >= 0.48:
            active_mode = "auto"
        else:
            active_mode = "normal"
    else:
        active_mode = mode

    if active_mode == "pursuit":
        side_col, lens_col = (255, 45, 35), (255, 22, 24)
    elif active_mode == "auto":
        side_col, lens_col = (255, 195, 20), (255, 175, 15)
    else:
        side_col, lens_col = (185, 210, 35), (35, 230, 60)

    for y in (12, 13):
        buf[y * 16 + 5] = side_col
        for x in range(7, 11):
            buf[y * 16 + x] = lens_col
    for y in (14, 15):
        buf[y * 16 + 5] = (20, 22, 18)
        for x in range(7, 11):
            buf[y * 16 + x] = (20, 18, 20)

    return buf
