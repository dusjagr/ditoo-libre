"""Overlay effects, flashes, REC eye, countdown bar, and C64/Sumerian curtain boot."""
from __future__ import annotations

import random
import threading
import time
from typing import Callable, List, Optional, Sequence, Tuple

from .retro import frame_hal9000
from .sumerian import frame_dingir

Pixel = Tuple[int, int, int]

_PERIMETER = (
    [(x, 0) for x in range(16)]
    + [(15, y) for y in range(1, 16)]
    + [(x, 15) for x in range(14, -1, -1)]
    + [(0, y) for y in range(14, 0, -1)]
)


def frame_rec_hal(t: float) -> List[Pixel]:
    """Pulsing HAL 9000 lens with bright red REC corner dots while microphone is live."""
    px = frame_hal9000(t, talking=True)
    on = (int(t * 4.0) % 2) == 0
    dot: Pixel = (255, 10, 10) if on else (60, 0, 0)
    for x, y in ((0, 0), (1, 0), (0, 1), (15, 0), (14, 0), (15, 1), (0, 15), (15, 15)):
        px[y * 16 + x] = dot
    return px


def apply_subtle_thinking_fx(base_pixels: Sequence[Pixel], t: float) -> List[Pixel]:
    """CRT horizontal glitch, thought sparks, and twin orbiting border comets."""
    px = list(base_pixels)
    if random.random() < 0.60:
        for _ in range(random.randint(1, 2)):
            row = random.randint(1, 14)
            shift = random.choice((-2, -1, 1, 2))
            orig_row = px[row * 16 : (row + 1) * 16]
            for x in range(16):
                px[row * 16 + x] = orig_row[(x - shift) % 16]

    for _ in range(random.randint(5, 8)):
        px[random.randint(0, 255)] = random.choice([(0, 255, 240), (255, 230, 80), (255, 50, 220), (255, 255, 255)])

    n_p = len(_PERIMETER)
    head = int(t * 28.0) % n_p
    for offset, col in ((0, (255, 255, 255)), (-1, (0, 255, 230)), (-2, (0, 120, 180))):
        x, y = _PERIMETER[(head + offset) % n_p]
        px[y * 16 + x] = col
    head2 = (head + n_p // 2) % n_p
    for offset, col in ((0, (255, 240, 120)), (-1, (255, 110, 220)), (-2, (120, 20, 140))):
        x, y = _PERIMETER[(head2 + offset) % n_p]
        px[y * 16 + x] = col
    return px


def frame_checkmark(color: Pixel = (0, 255, 120)) -> List[Pixel]:
    """Bold 16x16 checkmark flash (SENT / ENTER)."""
    px: List[Pixel] = [(0, 14, 8)] * 256
    pts = (
        (3, 8), (4, 9), (5, 10), (6, 11), (7, 10), (8, 9), (9, 8), (10, 7), (11, 6), (12, 5),
        (3, 9), (4, 10), (5, 11), (6, 12), (7, 11), (8, 10), (9, 9), (10, 8), (11, 7), (12, 6),
    )
    for x, y in pts:
        px[y * 16 + x] = color
    return px


def frame_cancel(color: Pixel = (255, 120, 0)) -> List[Pixel]:
    """Bold 16x16 X flash (ESC / CANCEL)."""
    px: List[Pixel] = [(20, 6, 0)] * 256
    for i in range(3, 13):
        for dx in (0, 1):
            if i + dx < 16:
                px[i * 16 + (i + dx)] = color
                px[i * 16 + (15 - i)] = color
    return px


def frame_scroll(up: bool) -> List[Pixel]:
    """Subtle vertical scroll arrow flash."""
    px: List[Pixel] = [(4, 8, 22)] * 256
    c: Pixel = (0, 220, 255) if up else (255, 190, 0)
    for y in range(4, 12):
        w = (y - 3) if up else (12 - y)
        for x in range(max(2, 8 - w), min(14, 8 + w)):
            px[y * 16 + x] = c
    return px


def frame_countdown(frac: float) -> List[Pixel]:
    """Review/cancel countdown screen: green checkmark + draining amber bar at bottom."""
    px = frame_checkmark((0, 210, 100))
    cols = max(1, min(16, int(round(frac * 16))))
    for y in (13, 14):
        for x in range(16):
            px[y * 16 + x] = (255, 185, 20) if x < cols else (25, 20, 10)
    return px


def play_boot_sequence(conn, play_audio_fn: Optional[Callable[[], None]] = None) -> None:
    """Retro green phosphor terminal boot -> crimson velvet curtain parting to reveal DINGIR."""
    if play_audio_fn:
        threading.Thread(target=play_audio_fn, daemon=True).start()

    lines = []
    for step in range(14):
        if step % 2 == 0:
            row_mask = [False] * 16
            row_mask[1] = True
            x = 3
            while x < 14:
                w = random.randint(2, 4)
                for dx in range(w):
                    if x + dx < 15:
                        row_mask[x + dx] = True
                x += w + 1
            lines.append(row_mask)
            if len(lines) > 6:
                lines.pop(0)

        px: List[Pixel] = [(0, 10, 2)] * 256
        for li, mask in enumerate(lines):
            y = 1 + li * 2
            for x, on in enumerate(mask):
                if on:
                    px[y * 16 + x] = (200, 255, 200) if x == 1 else (0, 225, 65)
        cy = min(14, 1 + len(lines) * 2)
        if step % 2 == 0:
            px[cy * 16 + 1] = (180, 255, 180)
            px[cy * 16 + 2] = (180, 255, 180)
        conn.send_frame(px)
        time.sleep(0.10)

    ding = frame_dingir(0.0)
    for open_w in range(0, 9):
        px = list(ding)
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
        conn.send_frame(px)
        time.sleep(0.13 if open_w > 0 else 0.25)
