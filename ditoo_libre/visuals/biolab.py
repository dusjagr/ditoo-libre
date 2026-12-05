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


_SLUG_PINK = {
    "body": (255, 128, 192),
    "shine": (255, 232, 244),
    "belly": (255, 200, 225),
    "blush": (255, 42, 124),
    "eye": (18, 10, 32),
    "tip": (255, 240, 165),
}

_SLUG_MINT = {
    "body": (96, 238, 192),
    "shine": (222, 255, 245),
    "belly": (186, 255, 228),
    "blush": (255, 86, 162),
    "eye": (16, 20, 38),
    "tip": (255, 212, 242),
}


def _set_px(buf: List[Pixel], x: int, y: int, c: Pixel) -> None:
    if 0 <= x < 16 and 0 <= y < 16:
        buf[y * 16 + x] = c


def _blend_px(buf: List[Pixel], x: int, y: int, c: Pixel, alpha: float) -> None:
    if 0 <= x < 16 and 0 <= y < 16:
        a = max(0.0, min(1.0, alpha))
        br, bg, bb = buf[y * 16 + x]
        buf[y * 16 + x] = (
            min(255, int(round(br * (1.0 - a) + c[0] * a))),
            min(255, int(round(bg * (1.0 - a) + c[1] * a))),
            min(255, int(round(bb * (1.0 - a) + c[2] * a))),
        )


def _draw_kawaii_slug(
    buf: List[Pixel],
    x0: int,
    base_y: int,
    facing_right: bool,
    squish: bool,
    happy: bool,
    pal: dict,
    wiggle: int,
) -> None:
    """Draw a plump 6x5 kawaii slug resting on base_y (y=9..13)."""
    def put(dx: int, dy: int, c: Pixel) -> None:
        wx = x0 + dx if facing_right else x0 + (5 - dx)
        _set_px(buf, wx, base_y + dy, c)

    # Twin eye-stalk antennae (connected stems, open sky at dx=4)
    tip_dy_l = -5 if wiggle == 1 else -4
    tip_dy_r = -5 if wiggle == 2 else -4
    put(3, -3, pal["body"])
    if tip_dy_l == -5:
        put(3, -4, pal["body"])
    put(3, tip_dy_l, pal["tip"])
    put(5, -3, pal["body"])
    if tip_dy_r == -5:
        put(5, -4, pal["body"])
    put(5, tip_dy_r, pal["tip"])

    # Plump rounded forehead & shiny back (dy = -2 -> y=11)
    if squish:
        put(2, -3, pal["shine"])
        put(1, -2, pal["body"])
        put(2, -2, pal["body"])
    else:
        put(1, -2, pal["body"])
        put(2, -2, pal["shine"])
    put(3, -2, pal["body"])
    put(4, -2, pal["body"])
    put(5, -2, pal["body"])

    # Kawaii face row (dy = -1 -> y=12): rosy blush at dx=3, crisp enclosed eye at dx=4
    if not squish:
        put(0, -1, pal["body"])
    put(1, -1, pal["body"])
    put(2, -1, pal["body"])
    put(3, -1, (255, 25, 115) if happy else pal["blush"])
    put(4, -1, pal["eye"])
    put(5, -1, pal["body"])

    # Creamy underside belly row (dy = 0 -> y=13)
    if not squish:
        put(0, 0, pal["body"])
    for dx in (1, 2, 3, 4):
        put(dx, 0, pal["belly"])
    put(5, 0, pal["body"])


def frame_kawaii_slugs(t: float) -> List[Pixel]:
    """Kawaii Slugs: two pastel bioluminescent meadow slugs inching in for a boop ♥."""
    period = 4.8
    u = (t % period) / period
    step = int(u * 24.0) % 24  # 24 crisp keyframes across 4.8 s

    buf: List[Pixel] = [(10, 8, 28)] * 256

    # Cozy twilight meadow sky gradient (y=0..13)
    for y in range(14):
        sky = (10 + (y * 6) // 13, 8 + (y * 5) // 13, 26 + (y * 12) // 13)
        for x in range(16):
            buf[y * 16 + x] = sky

    # Soft crescent moon in top-left corner
    for mx, my in ((1, 1), (2, 1), (1, 2), (1, 3), (2, 3)):
        buf[my * 16 + mx] = (255, 240, 175)
    buf[2 * 16 + 2] = (46, 40, 68)

    # Twinkling pastel night stars
    stars = (
        (13, 1, (255, 236, 130), 0.0),
        (10, 2, (150, 232, 255), 1.6),
        (14, 4, (218, 170, 255), 3.1),
        (5, 1, (255, 205, 236), 4.5),
    )
    for sx, sy, sc, ph in stars:
        tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(2.0 * math.pi * u + ph))
        _blend_px(buf, sx, sy, sc, tw)

    # Lush mossy meadow floor (y=14..15)
    for x in range(16):
        buf[14 * 16 + x] = (64, 178, 86) if x % 2 == 0 else (36, 132, 62)
        buf[15 * 16 + x] = (26, 86, 42) if x % 3 == 1 else (18, 64, 30)
    # Tiny meadow dew-blossom dots
    buf[14 * 16 + 5] = (255, 215, 110)
    buf[14 * 16 + 12] = (255, 160, 225)

    # Choreography over 24 steps:
    # 0..7: inch inward toward center; 8..15: kawaii boop + rising heart + sparkle burst;
    # 16..21: turn & inch back outward; 22..23: cozy wiggle facing inward to loop seamlessly
    if step <= 7:
        if step <= 2:
            x_pink, x_mint = 0, 10
        elif step <= 5:
            x_pink, x_mint = 1, 9
        else:
            x_pink, x_mint = 2, 8
        face_pink, face_mint = True, False
        squish = step in (1, 2, 4, 5)
        happy = False
        wiggle = step % 3
    elif step <= 15:
        x_pink, x_mint = 2, 8
        face_pink, face_mint = True, False
        squish = step in (9, 12)
        happy = True
        wiggle = 1 if step % 2 == 0 else 2
    elif step <= 21:
        if step <= 17:
            x_pink, x_mint = 2, 8
        elif step <= 19:
            x_pink, x_mint = 1, 9
        else:
            x_pink, x_mint = 0, 10
        face_pink, face_mint = False, True
        squish = step in (17, 19, 21)
        happy = False
        wiggle = step % 3
    else:
        x_pink, x_mint = 0, 10
        face_pink, face_mint = True, False
        squish = step == 22
        happy = False
        wiggle = step % 2 + 1

    # Shimmering pastel slime trail glints behind each slug on y=13
    if 1 <= step <= 9:
        for tx in range(x_pink):
            fade = max(0.25, 1.0 - (x_pink - tx) * 0.3)
            _blend_px(buf, tx, 13, (255, 195, 240), fade * 0.75)
        for tx in range(x_mint + 6, 16):
            fade = max(0.25, 1.0 - (tx - (x_mint + 5)) * 0.3)
            _blend_px(buf, tx, 13, (165, 250, 235), fade * 0.75)
    elif 17 <= step <= 22:
        for tx in range(x_pink + 6, 8):
            _blend_px(buf, tx, 13, (255, 195, 240), 0.5)
        for tx in range(8, x_mint):
            _blend_px(buf, tx, 13, (165, 250, 235), 0.5)

    # Draw Mochi (pink) & Matcha (mint)
    _draw_kawaii_slug(buf, x_pink, 13, face_pink, squish, happy, _SLUG_PINK, wiggle)
    _draw_kawaii_slug(buf, x_mint, 13, face_mint, squish, happy, _SLUG_MINT, 3 - wiggle if wiggle else 0)

    # Floating pixel heart ♥ & pastel sparkle burst during the boop (steps 8..15)
    if 8 <= step <= 13:
        hy = (4, 3, 2, 2, 1, 1)[step - 8]
        hx = 5 if step % 2 == 0 else 6
        heart_rows = (
            (1, 3),
            (0, 1, 2, 3, 4),
            (1, 2, 3),
            (2,),
        )
        for dy, cols in enumerate(heart_rows):
            for dx in cols:
                c = (255, 235, 245) if (dy == 1 and dx == 1) else ((255, 145, 190) if (dy == 1 and dx in (2, 3)) else (255, 48, 128))
                _set_px(buf, hx + dx, hy + dy, c)
    elif step in (14, 15):
        alpha = 0.95 if step == 14 else 0.45
        for sx, sy, sc in (
            (6, 1, (255, 110, 175)),
            (10, 1, (255, 235, 140)),
            (7, 3, (140, 255, 225)),
            (9, 3, (255, 170, 230)),
        ):
            _blend_px(buf, sx, sy, sc, alpha)

    return buf
