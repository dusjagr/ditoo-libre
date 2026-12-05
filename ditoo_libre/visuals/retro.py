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


def _clamp8(v: float) -> int:
    return max(0, min(255, int(round(v))))


def _demo_level(t: float) -> float:
    return max(0.0, min(1.0, 0.5 + 0.45 * math.sin(t * 2.4)))


def frame_oscilloscope(t: float, level: Optional[float] = None) -> List[Pixel]:
    """CRT Phosphor Oscilloscope: graticule, flowing multi-harmonic waveform & Overload LED."""
    lv = _demo_level(t) if level is None else max(0.0, min(1.0, float(level)))
    buf: List[Pixel] = []
    for y in range(16):
        for x in range(16):
            r, g, b = 2, 11, 5
            if x == 7 or y == 7:
                r, g, b = 6, 36, 14
                if (x == 7 and y % 4 == 3) or (y == 7 and x % 4 == 3):
                    r, g, b = 12, 58, 22
            buf.append((r, g, b))

    amp = lv * 6.3
    phase = lv * 2.6 + t * 2.4
    ys: List[float] = []
    for x in range(16):
        if lv <= 0.02:
            ys.append(7.5)
        else:
            w = math.sin(x * 0.62 + phase) + (0.45 * lv) * math.sin(x * 1.45 - phase * 1.55)
            norm = max(-1.0, min(1.0, w / (1.0 + 0.35 * lv)))
            ys.append(max(1.0, min(14.0, 7.5 + amp * norm)))

    def put_blend(x: int, y: int, col: Pixel) -> None:
        if 0 <= x < 16 and 0 <= y < 16:
            idx = y * 16 + x
            pr, pg, pb = buf[idx]
            buf[idx] = (max(pr, col[0]), max(pg, col[1]), max(pb, col[2]))

    for x in range(16):
        y_cur = ys[x]
        y_prev = ys[x - 1] if x > 0 else y_cur
        y_lo = int(round(min(y_cur, y_prev)))
        y_hi = int(round(max(y_cur, y_prev)))
        y_center = int(round(y_cur))
        for y in range(y_lo, y_hi + 1):
            if lv >= 0.72 and (y <= 2 or y >= 13):
                col = (255, 200, 50)
            elif lv >= 0.72 and y == y_center:
                col = (210, 255, 175)
            elif y == y_center:
                col = (55, 255, 115) if lv > 0.02 else (40, 205, 85)
            else:
                col = (20, 195, 75)
            put_blend(x, y, col)
        halo = (10, 82, 34) if lv > 0.1 else (8, 48, 22)
        put_blend(x, y_center - 1, halo)
        put_blend(x, y_center + 1, halo)

    if lv >= 0.85:
        buf[13], buf[14] = (255, 55, 30), (255, 95, 55)
    elif lv >= 0.60:
        buf[13], buf[14] = (210, 130, 18), (255, 185, 30)
    else:
        buf[13], buf[14] = (24, 10, 5), (34, 12, 6)
    return buf


def frame_hal_eye(t: float, level: Optional[float] = None) -> List[Pixel]:
    """HAL 9000 Voice Iris: metallic bezel + expanding crimson-to-white reactive eye."""
    lv = _demo_level(t) if level is None else max(0.0, min(1.0, float(level)))
    buf: List[Pixel] = []
    iris_r = 1.3 + lv * 4.25
    power = 0.28 + 0.92 * lv

    for y in range(16):
        for x in range(16):
            dx = x - 7.5
            dy = y - 7.5
            r = math.hypot(dx, dy)
            if r > 7.55:
                rc, gc, bc = 3, 3, 6
            elif r > 5.85:
                shine = max(0.0, (-dx - dy) / 10.2)
                v = int(62 + 125 * shine)
                glare = int(65 * max(0.0, lv - 0.65) / 0.35) if r < 6.45 else 0
                rc = min(255, v + glare)
                gc = v
                bc = min(255, v + 14)
            elif r > 5.35:
                glare = int(50 * max(0.0, lv - 0.65) / 0.35)
                rc, gc, bc = 16 + glare, 4, 5
            else:
                if lv <= 0.02:
                    if r < 1.15:
                        rc, gc, bc = 140, 8, 10
                    elif r < 2.2:
                        rc, gc, bc = 42, 2, 4
                    else:
                        rc, gc, bc = 8, 2, 3
                elif r <= iris_r:
                    norm = r / max(0.5, iris_r)
                    core_r = 0.8 + lv * 1.15
                    if r < core_r:
                        rc = 255
                        gc = _clamp8(120 + 125 * (lv ** 1.1))
                        bc = _clamp8(35 + 150 * max(0.0, (lv - 0.45) / 0.55))
                    elif norm < 0.55:
                        rc = 255
                        gc = _clamp8(40 + 115 * power * (1.0 - norm))
                        bc = _clamp8(12 * lv)
                    else:
                        fall = max(0.15, 1.0 - (norm - 0.55) / 0.45)
                        rc = _clamp8(255 * fall * (0.65 + 0.35 * lv))
                        gc = _clamp8(15 * lv * fall)
                        bc = 4
                else:
                    edge_dist = r - iris_r
                    bloom = max(0.0, 1.0 - edge_dist / 1.4) * (0.25 + 0.5 * lv)
                    rc, gc, bc = _clamp8(10 + 90 * bloom), 2, 4

                if -3.6 <= dx <= -1.5 and -3.6 <= dy <= -1.5 and abs(r - 3.2) < 0.72:
                    rc = min(255, rc + 68)
                    gc = min(255, gc + 62)
                    bc = min(255, bc + 68)
            buf.append((rc, gc, bc))
    return buf


def frame_biolab_cell(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Hackteria Bioluminescent Mitosis: single microbe -> pinch -> twin daughter cells + spores."""
    lv = _demo_level(t) if level is None else max(0.0, min(1.0, float(level)))
    buf: List[Pixel] = []
    if lv < 0.48:
        sep = 0.0
        radius = 2.4 + lv * 3.1
        stretch_x = 1.0 + lv * 0.75
    else:
        sep = ((lv - 0.48) / 0.52) * 3.9
        radius = 3.6 - 0.55 * ((lv - 0.48) / 0.52)
        stretch_x = 1.15 - 0.15 * ((lv - 0.48) / 0.52)

    cx1, cx2 = 7.5 - sep, 7.5 + sep
    cy = 7.5
    centers = (cx1,) if sep == 0.0 else (cx1, cx2)

    for y in range(16):
        for x in range(16):
            rc, gc, bc = 2, 5, 14
            if lv >= 0.78:
                if (x in (2, 13) and y in (2, 13)) or (lv > 0.92 and x in (7, 8) and y in (1, 14)):
                    rc, gc, bc = 90, 235, 190

            for cx in centers:
                dx = (x - cx) / stretch_x
                dy = y - cy
                d = math.hypot(dx, dy)
                if d <= radius + 1.0:
                    ring_d = abs(d - radius)
                    if ring_d < 0.78:
                        m_int = (1.0 - ring_d / 0.78) * (0.45 + 0.55 * lv)
                        rc = max(rc, _clamp8(20 * m_int + (90 if lv >= 0.85 else 0)))
                        gc = max(gc, _clamp8(255 * m_int))
                        bc = max(bc, _clamp8(215 * m_int))
                    if d < radius:
                        cyto = max(0.0, 1.0 - d / radius)
                        rc = max(rc, _clamp8(12 + 35 * lv * cyto))
                        gc = max(gc, _clamp8((45 + 115 * lv) * cyto))
                        bc = max(bc, _clamp8((65 + 110 * lv) * cyto))
                    nuc_r = 1.15 + 0.55 * lv
                    if d <= nuc_r:
                        nf = max(0.25, 1.0 - d / max(0.5, nuc_r))
                        rc = max(rc, _clamp8(165 + 90 * lv))
                        gc = max(gc, _clamp8(25 + (175 * nf if lv >= 0.82 else 25 * lv)))
                        bc = max(bc, _clamp8(145 + 95 * lv))
            buf.append((rc, gc, bc))
    return buf


def frame_tape_vu(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Analog Tape-Deck VU Meter: warm backlit dial, +3 dB red arc, needle sweep & Peak LED."""
    lv = _demo_level(t) if level is None else max(0.0, min(1.0, float(level)))
    buf: List[List[int]] = [[12, 11, 18] for _ in range(256)]

    dial_bright = 0.72 + 0.28 * lv
    for y in range(1, 11):
        for x in range(1, 15):
            vign = 1.0 - 0.18 * (abs(x - 7.5) / 7.0)
            buf[y * 16 + x] = [
                _clamp8(72 * dial_bright * vign),
                _clamp8(48 * dial_bright * vign),
                _clamp8(14 * dial_bright * vign),
            ]

    px0, py0 = 7.5, 13.0
    for step in range(45):
        ang = math.radians(-42.0 + (step / 44.0) * 84.0)
        sx = int(round(px0 + 9.2 * math.sin(ang)))
        sy = int(round(py0 - 9.2 * math.cos(ang)))
        if 1 <= sx <= 14 and 1 <= sy <= 10:
            buf[sy * 16 + sx] = [235, 28, 34] if ang >= math.radians(14.0) else [215, 150, 35]

    needle_ang = math.radians(-42.0 + lv * 84.0)
    dx = math.sin(needle_ang)
    dy = -math.cos(needle_ang)
    for s in range(20, 88, 4):
        rr = s / 10.0
        nx = int(round(px0 + rr * dx))
        ny = int(round(py0 + rr * dy))
        if 1 <= nx <= 14 and 1 <= ny <= 10:
            buf[ny * 16 + nx] = [255, 250, 225] if rr >= 6.8 else [255, 95, 35]

    for y in range(11, 15):
        for x in range(1, 15):
            buf[y * 16 + x] = [18, 17, 26]
    for y in (12, 13):
        for x in (7, 8):
            buf[y * 16 + x] = [175, 180, 195]

    buf[13 * 16 + 2] = [95, 70, 28]
    buf[13 * 16 + 3] = [95, 70, 28]
    if lv >= 0.78:
        buf[13 * 16 + 13] = [255, 30, 35]
        buf[13 * 16 + 12] = [190, 20, 25]
        buf[12 * 16 + 13] = [140, 16, 20]
    else:
        buf[13 * 16 + 13] = [42, 8, 12]

    return [(r, g, b) for r, g, b in buf]


def frame_outrun_sun(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Synthwave Outrun Horizon: striped rising sunset orb over neon laser perspective grid."""
    lv = _demo_level(t) if level is None else max(0.0, min(1.0, float(level)))
    buf: List[Pixel] = []
    sun_cy = 11.2 - lv * 5.6
    sun_r = 3.25 + lv * 1.35
    horizon_y = 10
    stars = {(2, 1), (13, 2), (4, 3), (11, 1), (1, 5), (14, 5)}

    for y in range(16):
        for x in range(16):
            if y < horizon_y:
                sky_t = y / float(horizon_y)
                rc = _clamp8(8 + 38 * (sky_t ** 1.6) * (0.4 + 0.6 * lv))
                gc = _clamp8(3 + 8 * sky_t)
                bc = _clamp8(26 + 48 * sky_t * (0.5 + 0.5 * lv))

                if (x, y) in stars:
                    tw = 0.35 + 0.65 * lv
                    rc = max(rc, _clamp8(120 * tw))
                    gc = max(gc, _clamp8(210 * tw))
                    bc = max(bc, _clamp8(255 * tw))

                d = math.hypot(x - 7.5, y - sun_cy)
                if d <= sun_r:
                    stripe_cut = y > sun_cy + 0.2 and y in (6, 8, 9)
                    if not stripe_cut:
                        frac = max(0.0, min(1.0, (y - (sun_cy - sun_r)) / max(1.0, 2.0 * sun_r)))
                        if frac < 0.32 and lv > 0.45:
                            rc, gc, bc = 255, _clamp8(215 + 35 * lv), _clamp8(95 + 115 * lv)
                        elif frac < 0.65:
                            rc = 255
                            gc = _clamp8((165 - 110 * ((frac - 0.32) / 0.33)) * (0.45 + 0.55 * lv))
                            bc = _clamp8(18 + 35 * frac)
                        else:
                            rc = _clamp8(245 * (0.4 + 0.6 * lv))
                            gc = _clamp8(18 * lv)
                            bc = _clamp8(135 * (0.45 + 0.55 * lv))
            elif y == horizon_y:
                if lv >= 0.82:
                    rc, gc, bc = 40, 245, 255
                elif lv >= 0.42:
                    rc, gc, bc = 255, 65, 200
                else:
                    rc, gc, bc = 125, 22, 115
            else:
                depth = (y - horizon_y) / 5.0
                grid_bright = 0.25 + 0.75 * lv
                is_h = y in (11, 13, 15)
                ray_offset = (x - 7.5) / (0.65 + depth * 1.45)
                is_v = abs(ray_offset - round(ray_offset / 2.2) * 2.2) < 0.38
                if is_h or is_v:
                    rc = _clamp8((165 + 90 * lv) * grid_bright)
                    gc = _clamp8((20 + 125 * (1.0 - depth) * lv) * grid_bright)
                    bc = _clamp8((215 + 40 * lv) * grid_bright)
                else:
                    rc, gc, bc = 12, 3, 24
            buf.append((rc, gc, bc))
    return buf


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def frame_rave_laser(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Techno Laser X: breathing center diode -> lime/cyan X + cross beams -> white strobe peak."""
    lv = _demo_level(t) if level is None else _clamp01(level)
    reach = 2.0 + 9.2 * lv
    th = 0.62 + 0.82 * lv
    px: List[Pixel] = []
    for y in range(16):
        for x in range(16):
            dx = x - 7.5
            dy = y - 7.5
            r = math.hypot(dx, dy)
            manh = abs(dx) + abs(dy)
            d_diag = min(abs(dx - dy), abs(dx + dy)) * 0.7071
            d_axis = min(abs(dx), abs(dy))

            rc, gc, bc = 2, 4, 3

            if d_diag <= th and r <= reach:
                intens = (1.0 - d_diag / th) * (0.45 + 0.55 * lv)
                tip = _clamp01(r / max(1.0, reach))
                lr = 184 * (1.0 - tip)
                lg = 255 * (1.0 - tip) + 245 * tip
                lb = 255 * tip
                rc = max(rc, _clamp8(lr * intens))
                gc = max(gc, _clamp8(lg * intens))
                bc = max(bc, _clamp8(lb * intens))

            if lv >= 0.42:
                cross_th = 0.55 + 0.45 * ((lv - 0.42) / 0.58)
                cross_r = reach * 0.94
                if d_axis <= cross_th and r <= cross_r:
                    c_int = (1.0 - d_axis / cross_th) * _clamp01((lv - 0.35) / 0.65)
                    rc = max(rc, _clamp8(40 * c_int))
                    gc = max(gc, _clamp8(245 * c_int))
                    bc = max(bc, _clamp8(255 * c_int))

            if r <= 1.25:
                dot = (1.0 - r / 1.25) * (0.4 + 0.6 * lv)
                rc = max(rc, _clamp8(184 * dot))
                gc = max(gc, _clamp8(255 * dot))
                bc = max(bc, _clamp8(70 * dot))

            if lv >= 0.80:
                p_frac = _clamp01((lv - 0.80) / 0.20)
                if manh <= 2.3 + 0.7 * p_frac:
                    hot = 1.0 - manh / 3.2
                    rc = max(rc, _clamp8(255 * (0.7 + 0.3 * hot)))
                    gc = 255
                    bc = max(bc, _clamp8(225 + 30 * p_frac))
                if (x in (0, 15) and y in (0, 15)) or (p_frac > 0.5 and x in (1, 14) and y in (1, 14)):
                    rc = 255 if x in (0, 15) else 184
                    gc = 255
                    bc = 255 if x in (0, 15) else 20
            elif x in (0, 15) and y in (0, 15):
                rc = max(rc, 22)
                gc = max(gc, 42)
                bc = max(bc, 10)

            px.append((rc, gc, bc))
    return px


def frame_acid_mandala(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Acid Mandala: 8-fold UV/magenta/turquoise geometric petal bloom & gold core star."""
    lv = _demo_level(t) if level is None else _clamp01(level)
    max_r = 2.3 + 8.5 * lv
    px: List[Pixel] = []
    for y in range(16):
        for x in range(16):
            ax = abs(x - 7.5)
            ay = abs(y - 7.5)
            u = max(ax, ay)
            v = min(ax, ay)
            r = math.hypot(ax, ay)
            ang = math.atan2(v, u) if u > 0 else 0.0

            rc, gc, bc = 8, 2, 18
            if r <= max_r + 0.9:
                gate = _clamp01(1.0 - max(0.0, r - max_r) / 0.9)
                wave = math.sin(r * (1.25 - 0.32 * lv) - lv * 4.5 + math.cos(ang * 8.0) * (1.1 + 1.45 * lv))
                petal = _clamp01((wave + 0.65) / 1.65) ** 1.05
                e = min(1.0, petal * gate * (0.62 + 0.58 * lv))
                radial = _clamp01(r / 10.5)
                if radial < 0.45:
                    m = radial / 0.45
                    br = 255 * (1.0 - m) + 125 * m
                    bg = 25.0
                    bb = 175 * (1.0 - m) + 235 * m
                else:
                    m = (radial - 0.45) / 0.55
                    br = 125 * (1.0 - m)
                    bg = 25 * (1.0 - m) + 245 * m
                    bb = 235 * (1.0 - m) + 210 * m
                rc = max(rc, _clamp8(br * e))
                gc = max(gc, _clamp8(bg * e))
                bc = max(bc, _clamp8(bb * e))

            manh = ax + ay
            if manh <= 2.1:
                seed = (1.0 - manh / 2.2) * (0.45 + 0.55 * lv)
                if lv >= 0.68:
                    rc = max(rc, _clamp8(255 * seed))
                    gc = max(gc, _clamp8(225 * seed))
                    bc = max(bc, _clamp8(55 * seed))
                else:
                    rc = max(rc, _clamp8(190 * seed))
                    gc = max(gc, _clamp8(45 * seed))
                    bc = max(bc, _clamp8(255 * seed))
            px.append((rc, gc, bc))
    return px


def frame_glitch_skull(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Glitch Skull: pixel cranium with glowing eyes, jaw-drop mouth EQ, and RGB chromatic glitch."""
    lv = _demo_level(t) if level is None else _clamp01(level)
    drop = int(round(lv * 3))
    base: List[Pixel] = [(4, 3, 12)] * 256

    skull_col = (_clamp8(38 + 198 * lv), _clamp8(42 + 200 * lv), _clamp8(88 + 167 * lv))

    for y in range(1, 9):
        if y == 1:
            xs = range(5, 11)
        elif y in (2, 7, 8):
            xs = range(4, 12)
        else:
            xs = range(3, 13)
        for x in xs:
            base[y * 16 + x] = skull_col

    for x in (4, 5, 7, 8, 10, 11):
        base[9 * 16 + x] = skull_col

    for y in range(4, 7):
        for x in (4, 5, 6, 9, 10, 11):
            base[y * 16 + x] = (2, 2, 6)

    if lv >= 0.22:
        eye_col = (0, 245, 255) if lv < 0.72 else (255, 30, 165)
        base[5 * 16 + 5] = eye_col
        base[5 * 16 + 10] = eye_col
        if lv >= 0.50:
            side_col = (0, 180, 220) if lv < 0.72 else (0, 245, 255)
            for ex in (4, 6, 9, 11):
                base[5 * 16 + ex] = side_col
        if lv >= 0.85:
            base[5 * 16 + 5] = (255, 255, 255)
            base[5 * 16 + 10] = (255, 255, 255)

    for y in (7, 8):
        base[y * 16 + 7] = (3, 2, 10)
        base[y * 16 + 8] = (3, 2, 10)

    jaw_top = 10 + drop
    for dy, xs in ((0, (4, 6, 9, 11)), (1, range(5, 11)), (2, range(6, 10))):
        yy = jaw_top + dy
        if 0 <= yy < 16:
            for x in xs:
                base[yy * 16 + x] = skull_col

    if drop >= 1:
        for my in range(10, min(15, jaw_top + 1)):
            for x in (5, 6, 7, 8, 9, 10):
                if base[my * 16 + x] == (4, 3, 12) or (my == jaw_top and x in (5, 7, 8, 10)):
                    base[my * 16 + x] = (255, 35, 165) if x in (7, 8) else (0, 240, 255)

    if lv < 0.70:
        return base

    shift = 1 if lv < 0.90 else 2
    out: List[Pixel] = list(base)
    glitch_rows = (3, 4, 9, 10, 13, 14)
    for y in glitch_rows:
        dir_sign = 1 if (y % 2 == 0) else -1
        dx_r = dir_sign * shift
        dx_b = -dir_sign * shift
        for x in range(16):
            xr = max(0, min(15, x + dx_r))
            xb = max(0, min(15, x + dx_b))
            rr = base[y * 16 + xr][0]
            gg = base[y * 16 + x][1]
            bb = base[y * 16 + xb][2]
            if dir_sign > 0 and rr > 60:
                rr = min(255, rr + 35)
            out[y * 16 + x] = (rr, gg, bb)
    return out


def frame_bass_woofer(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Dub Subwoofer: pumping cobalt-chrome cone, moving dust cap specular, molten surround."""
    lv = _demo_level(t) if level is None else _clamp01(level)
    dust_r = 2.45 + 0.65 * lv
    surround_glow = _clamp01((lv - 0.38) / 0.62)
    spec_x = 6.3 - 0.35 * lv
    spec_y = 6.3 - 0.35 * lv
    px: List[Pixel] = []
    for y in range(16):
        for x in range(16):
            r = math.hypot(x - 7.5, y - 7.5)
            if r > 7.4:
                if x in (1, 14) and y in (1, 14):
                    b = 75 + 140 * lv
                    rc, gc, bc = _clamp8(b), _clamp8(b * 0.95), _clamp8(b * 1.05)
                else:
                    rc, gc, bc = 12, 14, 20
            elif r >= 6.05:
                base_c = 28 + 22 * lv
                rc = _clamp8(base_c + 227 * surround_glow)
                gc = _clamp8(base_c + 68 * surround_glow)
                bc = _clamp8(base_c + 12 * (1.0 - surround_glow))
            elif r >= dust_r:
                rib = 0.5 + 0.5 * math.cos((r - lv * 1.85) * 2.75)
                shine = 0.25 + 0.75 * rib * (0.45 + 0.55 * lv)
                rc = _clamp8(38 * shine + 145 * surround_glow * (r / 6.1) * rib)
                gc = _clamp8(95 * shine + 55 * surround_glow * rib)
                bc = _clamp8(195 * shine)
            else:
                dome = 1.0 - 0.45 * (r / max(0.5, dust_r))
                spec = math.exp(-((x - spec_x) ** 2 + (y - spec_y) ** 2) / 1.45)
                rc = _clamp8(28 * dome + (185 + 70 * lv) * spec)
                gc = _clamp8(32 * dome + (195 + 45 * lv) * spec)
                bc = _clamp8(46 * dome + (220 - 80 * max(0.0, lv - 0.75)) * spec)
            px.append((rc, gc, bc))
    return px


def frame_hypno_tunnel(t: float, level: Optional[float] = None) -> List[Pixel]:
    """Op-Art Hypno Tunnel: high-contrast monochrome zoom corridor with inverted strobe peaks."""
    lv = _demo_level(t) if level is None else _clamp01(level)
    invert = lv >= 0.78
    morph = _clamp01((lv - 0.22) / 0.58) * 0.48
    px: List[Pixel] = []
    for y in range(16):
        for x in range(16):
            ax = abs(x - 7.5)
            ay = abs(y - 7.5)
            d_sq = max(ax, ay)
            d_dia = (ax + ay) * 0.72
            d = d_sq * (1.0 - morph) + d_dia * morph

            if lv < 0.22:
                if abs(d_sq - 4.5) <= 0.55:
                    c = _clamp8(135 + 100 * (lv / 0.22))
                    px.append((c, c, min(255, c + 15)))
                elif d_sq <= 0.8:
                    px.append((70, 90, 110))
                else:
                    px.append((0, 0, 0))
                continue

            band = (d - lv * 3.4) % 2.4
            lit = band < 1.15
            if not invert:
                if lit:
                    px.append((120, 230, 255) if d <= 2.3 else (245, 248, 255))
                else:
                    px.append((4, 5, 8))
            else:
                border = x in (0, 15) or y in (0, 15)
                if border:
                    px.append((255, 25, 65) if (x + y) % 2 == 0 else (0, 240, 255))
                elif not lit:
                    px.append((250, 250, 255))
                elif d <= 2.2:
                    px.append((255, 25, 65))
                else:
                    px.append((6, 6, 10))
    return px
