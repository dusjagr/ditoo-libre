"""Portable configuration loader for ditoo-libre.

Resolution order (highest priority first):
1. Explicit --config /path/to/config.json
2. Environment variables: DITOO_MAC, DITOO_CHANNEL, DITOO_BRIGHTNESS, DITOO_WEB_PORT
3. Local ./config.json (in repo root) or ~/.config/ditoo-libre/config.json
4. Auto-detect connected/paired 'Ditoo' / 'DitooPro' Bluetooth MAC via bluetoothctl
5. Built-in defaults
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Dict, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"
SPRITES_DIR = ASSETS_DIR / "sprites"
AUDIO_DIR = ASSETS_DIR / "audio"
JINGLES_DIR = AUDIO_DIR  # backwards-compatible alias
ALBUM_DIR = AUDIO_DIR    # backwards-compatible alias
WEB_DIR = REPO_ROOT / "web"

DEFAULT_CONFIG: Dict[str, Any] = {
    "mac": "",
    "channel": 0,
    "brightness": 95,
    "web_host": "127.0.0.1",
    "web_port": 5004,
}


def list_ditoo_candidates_from_lines(lines: Sequence[str]) -> list[str]:
    """Return ordered candidate Ditoo/DitooPro MACs (audio-named first, Ditoo-light excluded)."""
    audio: list[str] = []
    other: list[str] = []
    for line in lines:
        m = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", line.strip())
        if not m:
            continue
        mac, name = m.group(1), m.group(2)
        low = name.lower()
        # Classic Ditoo exposes a separate BLE-only 'Ditoo-light' beacon;
        # DitooPro shares one dual-mode MAC across 'DitooPro-Audio' and 'DitooPro-Light'.
        if "ditoo-light" in low:
            continue
        if "ditoo-audio" in low or "ditoopro-audio" in low:
            if mac not in audio:
                audio.append(mac)
        elif "ditoo" in low and mac not in other:
            other.append(mac)
    return audio + other


def parse_ditoo_mac_from_lines(lines: Sequence[str]) -> str:
    """Pick the best Ditoo/DitooPro audio MAC from `bluetoothctl devices` output lines."""
    candidates = list_ditoo_candidates_from_lines(lines)
    return candidates[0] if candidates else ""


def _is_bt_connected(mac: str) -> bool:
    try:
        res = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True, timeout=2.0)
        return "Connected: yes" in res.stdout
    except Exception:
        return False


def detect_paired_ditoo_mac() -> str:
    """Return MAC of a connected (preferred) or paired Ditoo/DitooPro via bluetoothctl."""
    if not shutil.which("bluetoothctl"):
        return ""
    candidates: list[str] = []
    for args in (
        ["bluetoothctl", "paired-devices"],
        ["bluetoothctl", "devices"],
    ):
        try:
            res = subprocess.run(args, capture_output=True, text=True, timeout=2.0)
            if res.returncode != 0 or not res.stdout.strip():
                continue
            for mac in list_ditoo_candidates_from_lines(res.stdout.splitlines()):
                if mac not in candidates:
                    candidates.append(mac)
        except Exception:
            continue
    if not candidates:
        return ""
    for mac in candidates:
        if _is_bt_connected(mac):
            return mac
    return candidates[0]


def detect_device_name(mac: str) -> str:
    """Return Bluetooth Name for `mac` via `bluetoothctl info`, or '' on failure."""
    if not mac or not shutil.which("bluetoothctl"):
        return ""
    try:
        res = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True, timeout=2.0)
        for line in res.stdout.splitlines():
            stripped = line.strip()
            if stripped.startswith("Name:"):
                return stripped.split("Name:", 1)[1].strip()
    except Exception:
        pass
    return ""


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)

    candidates = []
    if config_path:
        candidates.append(Path(config_path))
    else:
        candidates.append(REPO_ROOT / "config.json")
        candidates.append(Path.home() / ".config" / "ditoo-libre" / "config.json")

    for p in candidates:
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    cfg.update(data)
                break
            except Exception:
                pass

    if os.environ.get("DITOO_MAC"):
        cfg["mac"] = os.environ["DITOO_MAC"].strip()
    if os.environ.get("DITOO_CHANNEL"):
        cfg["channel"] = int(os.environ["DITOO_CHANNEL"])
    if os.environ.get("DITOO_BRIGHTNESS"):
        cfg["brightness"] = int(os.environ["DITOO_BRIGHTNESS"])
    if os.environ.get("DITOO_WEB_HOST"):
        cfg["web_host"] = os.environ["DITOO_WEB_HOST"].strip()
    if os.environ.get("DITOO_WEB_PORT"):
        cfg["web_port"] = int(os.environ["DITOO_WEB_PORT"])

    if not cfg["mac"]:
        cfg["mac"] = detect_paired_ditoo_mac()

    return cfg


CUSTOM_VIZ_STATE_PATH = Path.home() / ".config" / "ditoo-libre" / "custom_viz_slots.json"


def load_custom_viz_slots(path: Optional[Path] = None) -> Dict[int, Dict[str, Any]]:
    """Load persisted custom 0xB7 visualizer slot labels & 16x16 preview frames."""
    target = Path(path) if path is not None else CUSTOM_VIZ_STATE_PATH
    if not target.is_file():
        return {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        out: Dict[int, Dict[str, Any]] = {}
        for k, v in raw.items():
            if isinstance(v, dict):
                out[int(k)] = v
        return out
    except Exception:
        return {}


def save_custom_viz_slot(
    viz_id: int,
    slot: int,
    label: str,
    pixels: Sequence[Sequence[int]],
    path: Optional[Path] = None,
) -> Dict[int, Dict[str, Any]]:
    """Persist custom 0xB7 visualizer slot metadata & preview frame to JSON."""
    target = Path(path) if path is not None else CUSTOM_VIZ_STATE_PATH
    slots = load_custom_viz_slots(target)
    slots[int(viz_id)] = {
        "slot": int(slot),
        "viz_id": int(viz_id),
        "label": str(label),
        "pixels": [[int(r), int(g), int(b)] for r, g, b in pixels],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({str(k): v for k, v in slots.items()}), encoding="utf-8")
    return slots
