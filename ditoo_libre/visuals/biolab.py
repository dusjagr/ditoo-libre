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
    "body": (255, 132, 196),
    "shine": (255, 235, 246),
    "belly": (255, 205, 230),
    "blush": (255, 42, 126),
    "eye": (18, 10, 32),
    "blink": (148, 56, 108),
    "tip": (255, 242, 155),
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


def _draw_hero_slug(
    buf: List[Pixel],
    x0: int,
    base_y: int,
    facing_right: bool,
    squish: bool,
    happy: bool,
    blinking: bool,
    wiggle: int,
) -> None:
    """Draw a plump 7x5 hero kawaii slug resting on base_y."""
    pal = _SLUG_PINK

    def put(dx: int, dy: int, c: Pixel) -> None:
        wx = x0 + dx if facing_right else x0 + (6 - dx)
        _set_px(buf, wx, base_y + dy, c)

    # Twin connected eye-stalk antennae (open sky at dx=5)
    tip_dy_l = -5 if wiggle == 1 else -4
    tip_dy_r = -5 if wiggle == 2 else -4
    put(4, -3, pal["body"])
    if tip_dy_l == -5:
        put(4, -4, pal["body"])
    put(4, tip_dy_l, pal["tip"])
    put(6, -3, pal["body"])
    if tip_dy_r == -5:
        put(6, -4, pal["body"])
    put(6, tip_dy_r, pal["tip"])

    # Arched squishy back & glossy highlight (dy = -3 / -2)
    if squish:
        put(2, -3, pal["shine"])
        put(3, -3, pal["shine"])
        for dx in range(1, 7):
            put(dx, -2, pal["body"])
    else:
        put(2, -2, pal["body"])
        put(3, -2, pal["shine"])
        for dx in range(4, 7):
            put(dx, -2, pal["body"])

    # Kawaii face & chubby body row (dy = -1)
    if not squish:
        put(0, -1, pal["body"])
    for dx in (1, 2, 3):
        put(dx, -1, pal["body"])
    put(4, -1, (255, 22, 110) if happy else pal["blush"])
    put(5, -1, pal["blink"] if blinking else pal["eye"])
    put(6, -1, pal["body"])

    # Creamy belly & trailing tail tip (dy = 0)
    if not squish:
        put(0, 0, pal["body"])
    for dx in range(1, 6):
        put(dx, 0, pal["belly"])
    put(6, 0, pal["body"])


def frame_kawaii_slugs(t: float) -> List[Pixel]:
    """Kawaii Slug: a plump pastel meadow slug wandering over a mossy hill under a firefly sky."""
    period = 6.4
    u = (t % period) / period
    step = int(u * 32.0) % 32  # 32 crisp keyframes across 6.4 s

    buf: List[Pixel] = [(10, 8, 28)] * 256

    # Cozy twilight meadow sky gradient (y=0..13)
    for y in range(14):
        sky = (10 + (y * 6) // 13, 8 + (y * 5) // 13, 26 + (y * 10) // 13)
        for x in range(16):
            buf[y * 16 + x] = sky

    # Soft crescent moon in top-left corner
    for mx, my in ((1, 1), (2, 1), (1, 2), (1, 3), (2, 3)):
        buf[my * 16 + mx] = (255, 240, 175)
    buf[2 * 16 + 2] = (46, 40, 68)

    # Subtle twinkling pastel night stars
    for sx, sy, sc, ph in (
        (9, 1, (255, 236, 140), 0.2),
        (13, 2, (150, 232, 255), 2.1),
        (5, 2, (225, 175, 255), 4.0),
    ):
        tw = 0.40 + 0.60 * (0.5 + 0.5 * math.sin(2.0 * math.pi * u + ph))
        _blend_px(buf, sx, sy, sc, tw)

    # Drifting golden firefly orbiting lazily in upper sky (stays cleanly above antennae & heart)
    fx = int(round(7.0 + 3.5 * math.sin(2.0 * math.pi * (u + 0.38))))
    fy = int(round(3.8 + 1.0 * math.sin(4.0 * math.pi * (u + 0.38))))
    ff_pulse = 0.65 + 0.35 * math.sin(2.0 * math.pi * u * 3.0)
    _blend_px(buf, fx + 1, fy, (190, 175, 70), 0.30 * ff_pulse)
    _blend_px(buf, fx, fy + 1, (190, 175, 70), 0.25 * ff_pulse)
    _blend_px(buf, fx, fy, (255, 246, 135), 0.55 + 0.45 * ff_pulse)

    # Rolling mossy meadow ground (y=14..15) + gentle hill across x=5..9 (y=13)
    for x in range(16):
        buf[14 * 16 + x] = (64, 178, 86) if x % 2 == 0 else (36, 132, 62)
        buf[15 * 16 + x] = (26, 86, 42) if x % 3 == 1 else (18, 64, 30)
    for x in range(5, 10):
        buf[13 * 16 + x] = (76, 194, 96) if 6 <= x <= 8 else (46, 154, 72)
    # Tiny meadow blossom dot on the left flat
    buf[14 * 16 + 2] = (255, 215, 110)

    # Tiny kawaii red-and-white spotted toadstool mushroom on far right (x=13..15)
    buf[13 * 16 + 14] = (245, 232, 200)  # cream stem
    buf[12 * 16 + 13] = (238, 56, 88)    # red cap left
    buf[12 * 16 + 14] = (255, 248, 242)  # white spot
    buf[12 * 16 + 15] = (238, 56, 88)    # red cap right
    buf[11 * 16 + 14] = (238, 56, 88)    # red cap top

    # 32-step wandering choreography:
    # 0..11: inch left -> right (x0=0..6), climbing over the mossy hill
    # 12..16: curious mushroom sniff at x0=6 with cute blink & tiny heart ♥
    # 17..28: turn & inch right -> left (x0=6..0), climbing back over the hill
    # 29..31: cozy pause & turn right at x0=0 to loop seamlessly
    if step <= 11:
        x0 = step // 2
        facing_right = True
        squish = step % 2 == 1
        happy = False
        blinking = step == 7
        wiggle = (step % 2) + 1
    elif step <= 16:
        x0 = 6
        facing_right = True
        squish = step in (13, 15)
        happy = True
        blinking = step == 14
        wiggle = 1 if step % 2 == 0 else 2
    elif step <= 28:
        x0 = 6 - (step - 17) // 2
        facing_right = False
        squish = (step - 17) % 2 == 1
        happy = False
        blinking = step == 24
        wiggle = (step % 2) + 1
    else:
        x0 = 0
        facing_right = step >= 30
        squish = step == 30
        happy = False
        blinking = step == 29
        wiggle = 1 if step == 31 else 2

    # Follow mossy hill contour cleanly so the slug climbs up & down (x=5..9 is raised hill)
    base_y = 12 if 2 <= x0 <= 5 else 13

    # Shimmering iridescent pastel slime trail behind the tail
    if 1 <= step <= 15:
        tail_edge = x0 + (1 if squish else 0)
        for tx in range(max(0, tail_edge - 4), tail_edge):
            dist = tail_edge - tx
            fade = max(0.22, 0.85 - dist * 0.18)
            ty = 12 if 5 <= tx <= 9 else 13
            tint = (165, 248, 255) if tx % 2 == 0 else (255, 190, 238)
            _blend_px(buf, tx, ty, tint, fade)
    elif 18 <= step <= 30:
        tail_right = x0 + (5 if squish else 6)
        for tx in range(tail_right + 1, min(13, tail_right + 5)):
            dist = tx - tail_right
            fade = max(0.22, 0.85 - dist * 0.18)
            ty = 12 if 5 <= tx <= 9 else 13
            tint = (165, 248, 255) if tx % 2 == 0 else (255, 190, 238)
            _blend_px(buf, tx, ty, tint, fade)

    # Draw Mochi the wandering kawaii slug
    _draw_hero_slug(buf, x0, base_y, facing_right, squish, happy, blinking, wiggle)

    # Cute tiny 3x3 heart / sparkle over Mochi & the toadstool during mushroom sniff (steps 13..16)
    if step in (13, 14, 15):
        hy = 6 - (step - 13)
        hx = 11
        heart_c = (255, 68, 142)
        hi_c = (255, 210, 230)
        _set_px(buf, hx, hy, heart_c)
        _set_px(buf, hx + 2, hy, heart_c)
        _set_px(buf, hx, hy + 1, hi_c)
        _set_px(buf, hx + 1, hy + 1, heart_c)
        _set_px(buf, hx + 2, hy + 1, heart_c)
        _set_px(buf, hx + 1, hy + 2, heart_c)
    elif step == 16:
        _blend_px(buf, 11, 3, (255, 145, 200), 0.7)
        _blend_px(buf, 13, 3, (255, 235, 150), 0.7)

    return buf
