"""Hackteria bio-lab 16x16 visuals: Bioluminescent Petri Dish & Dark-Field Plankton."""
from __future__ import annotations

import math
import random
from typing import List, Tuple

Pixel = Tuple[int, int, int]

_LIFE_GRID = [[random.random() < 0.32 for _ in range(16)] for _ in range(16)]
_LIFE_AGE = [[0 for _ in range(16)] for _ in range(16)]
_LIFE_PREV_HASH = [0, 0]

_MICROBES = [
    [random.uniform(1, 14), random.uniform(1, 14), random.uniform(-0.35, 0.35), random.uniform(-0.35, 0.35), c]
    for c in (
        (0, 255, 220), (255, 60, 200), (255, 210, 40),
        (60, 255, 110), (80, 170, 255), (255, 110, 40),
    )
]


def frame_petri_life(t: float) -> List[Pixel]:
    """Bioluminescent Petri Dish (Conway's Game of Life with glowing cyan/amber trails)."""
    global _LIFE_GRID
    new_grid = [[False] * 16 for _ in range(16)]
    alive_count = 0
    for y in range(16):
        for x in range(16):
            n = 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if (dx or dy) and _LIFE_GRID[(y + dy) % 16][(x + dx) % 16]:
                        n += 1
            nxt = (n in (2, 3)) if _LIFE_GRID[y][x] else (n == 3)
            new_grid[y][x] = nxt
            if nxt:
                alive_count += 1
                _LIFE_AGE[y][x] = min(12, _LIFE_AGE[y][x] + 1)
            else:
                _LIFE_AGE[y][x] = max(0, _LIFE_AGE[y][x] - 2)

    h = hash(tuple(tuple(row) for row in new_grid))
    if alive_count < 6 or h in _LIFE_PREV_HASH:
        new_grid = [[random.random() < 0.34 for _ in range(16)] for _ in range(16)]
    _LIFE_PREV_HASH[0], _LIFE_PREV_HASH[1] = _LIFE_PREV_HASH[1], h
    _LIFE_GRID = new_grid

    pixels: List[Pixel] = []
    for y in range(16):
        for x in range(16):
            if _LIFE_GRID[y][x]:
                a = _LIFE_AGE[y][x]
                c: Pixel = (180, 255, 255) if a <= 2 else ((0, 230, 180) if a <= 5 else (255, 175, 25))
            elif _LIFE_AGE[y][x] > 0:
                c = (0, 45, 55)
            else:
                c = (2, 6, 14)
            pixels.append(c)
    return pixels


def frame_plankton(t: float) -> List[Pixel]:
    """Hackteria dark-field microscope: glowing microbes & diatoms drifting in pond water."""
    pixels: List[Pixel] = [(2, 5, 12)] * 256
    for m in _MICROBES:
        m[0] = (m[0] + m[2] + 0.12 * math.sin(t * 2.0 + m[1])) % 16.0
        m[1] = (m[1] + m[3] + 0.12 * math.cos(t * 1.7 + m[0])) % 16.0
        mx, my, _, _, (cr, cg, cb) = m
        for y in range(16):
            for x in range(16):
                dx = min(abs(x - mx), 16 - abs(x - mx))
                dy = min(abs(y - my), 16 - abs(y - my))
                d = math.hypot(dx, dy)
                if d < 2.2:
                    fall = max(0.0, 1.0 - d / 2.2) ** 1.6
                    pr, pg, pb = pixels[y * 16 + x]
                    pixels[y * 16 + x] = (
                        min(255, pr + int(cr * fall)),
                        min(255, pg + int(cg * fall)),
                        min(255, pb + int(cb * fall)),
                    )
    return pixels
