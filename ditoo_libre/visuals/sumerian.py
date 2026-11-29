"""Sumerian 16x16 visual rituals: DINGIR, Thunderstorm DINGIR, Enki Clay Tablet, Star of Inanna."""
from __future__ import annotations

import math
import random
from typing import List, Tuple

from .retro import frame_plasma_palette

Pixel = Tuple[int, int, int]

_RAIN_Y = [random.uniform(0, 16) for _ in range(16)]
_FLASH_DECAY = [0.0]


def frame_dingir(t: float) -> List[Pixel]:
    """Razor-sharp golden Sumerian DINGIR (𒀭) floating over a dim swirling cosmic plasma."""
    bg_raw = frame_plasma_palette(t * 0.65, "plasma_cosmic")
    pixels: List[Pixel] = [(int(r * 0.22), int(g * 0.22), int(b * 0.24)) for (r, g, b) in bg_raw]

    def put(x: int, y: int, c: Pixel) -> None:
        if 0 <= x < 16 and 0 <= y < 16:
            pixels[y * 16 + x] = c

    glow = 0.80 + 0.20 * math.sin(t * 2.6)
    shaft = (int(240 * glow), int(165 * glow), int(25 * glow))
    head = (255, int(225 * glow), int(75 * glow))

    for y in range(1, 15):
        put(7, y, shaft)
    for x, y in ((6, 1), (7, 1), (8, 1), (7, 2)):
        put(x, y, head)
    for x in range(1, 15):
        put(x, 7, shaft)
    for x, y in ((1, 6), (1, 7), (1, 8), (2, 7)):
        put(x, y, head)
    for d in range(-5, 6):
        put(7 + d, 7 + d, shaft)
        put(7 + d, 7 - d, shaft)
    for x, y in ((2, 2), (2, 3), (3, 2), (2, 12), (2, 11), (3, 12)):
        put(x, y, head)
    put(7, 7, (255, 250, 190))
    return pixels


def frame_storm_dingir(t: float) -> List[Pixel]:
    """Indigo rain streaks with sudden lightning flashes illuminating Sumerian DINGIR."""
    if random.random() < 0.06:
        _FLASH_DECAY[0] = 1.0
    else:
        _FLASH_DECAY[0] = max(0.0, _FLASH_DECAY[0] - 0.22)
    fl = _FLASH_DECAY[0]

    pixels: List[Pixel] = [(int(6 + 70 * fl), int(10 + 85 * fl), int(26 + 110 * fl))] * 256
    for x in range(16):
        _RAIN_Y[x] = (_RAIN_Y[x] + 0.9 + (x % 3) * 0.25) % 16.0
        ry = int(_RAIN_Y[x])
        pixels[ry * 16 + x] = (40, 100, 185)
        pixels[((ry - 1) % 16) * 16 + x] = (16, 40, 85)

    ding = frame_dingir(t)
    vis = 0.22 + 0.78 * fl
    for i, (r, g, b) in enumerate(ding):
        if r > 150:
            pr, pg, pb = pixels[i]
            pixels[i] = (
                min(255, int(pr + r * vis + 80 * fl)),
                min(255, int(pg + g * vis + 80 * fl)),
                min(255, int(pb + b * vis + 120 * fl)),
            )
    return pixels


def frame_enki_tablet(t: float) -> List[Pixel]:
    """Sumerian clay tablet of ENKI: cuneiform wedges in terracotta + glowing Abzu waters."""
    pixels: List[Pixel] = [(52, 26, 12)] * 256

    def put(x: int, y: int, c: Pixel) -> None:
        if 0 <= x < 16 and 0 <= y < 16:
            pixels[y * 16 + x] = c

    for i in range(16):
        put(i, 0, (92, 48, 22))
        put(i, 15, (92, 48, 22))
        put(0, i, (92, 48, 22))
        put(15, i, (92, 48, 22))

    pulse = 0.75 + 0.25 * math.sin(t * 2.8)
    glyph = (int(255 * pulse), int(185 * pulse), 45)
    for x, y in ((2, 2), (3, 2), (4, 2), (3, 3), (3, 4), (3, 5), (3, 6),
                 (6, 4), (7, 3), (7, 5), (8, 2), (8, 6), (9, 4),
                 (11, 2), (11, 3), (12, 3), (13, 3), (11, 5), (11, 6), (12, 6), (13, 6)):
        put(x, y, glyph)
    for x in range(2, 14):
        put(x, 8, (22, 10, 4))
    for x in range(1, 15):
        put(x, 10 + int(round(math.sin(x * 0.65 - t * 3.5))), (0, 225, 255))
        put(x, 13 + int(round(math.cos(x * 0.65 - t * 3.0))), (20, 140, 210))
    return pixels


def frame_inanna_star(t: float) -> List[Pixel]:
    """8-Pointed Star of Inanna / Ishtar pulsing in crimson & gold on temple night."""
    pixels: List[Pixel] = [(16, 4, 24)] * 256
    rot = t * 0.7
    pulse = 0.75 + 0.25 * math.sin(t * 4.0)
    for y in range(16):
        for x in range(16):
            dx = x - 7.5
            dy = y - 7.5
            r = math.hypot(dx, dy)
            ang = math.atan2(dy, dx) + rot
            star_r = 4.2 + 2.6 * math.cos(8.0 * ang)
            if r < 1.8:
                pixels[y * 16 + x] = (255, 245, 160)
            elif r <= star_r:
                pixels[y * 16 + x] = (255, int(175 * pulse), 20) if r < 3.6 else (int(235 * pulse), 25, 65)
            elif abs(r - 7.1) < 0.55:
                pixels[y * 16 + x] = (120, 85, 20)
    return pixels
