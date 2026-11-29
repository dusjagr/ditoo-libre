"""Portable configuration loader for ditoo-libre.

Resolution order (highest priority first):
1. Explicit --config /path/to/config.json
2. Environment variables: DITOO_MAC, DITOO_BRIGHTNESS, DITOO_WEB_PORT
3. Local ./config.json (in repo root) or ~/.config/ditoo-libre/config.json
4. Auto-detect paired 'Ditoo' Bluetooth MAC via bluetoothctl (if available)
5. Built-in defaults
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"
SPRITES_DIR = ASSETS_DIR / "sprites"
AUDIO_DIR = ASSETS_DIR / "audio"
JINGLES_DIR = AUDIO_DIR  # backwards-compatible alias
ALBUM_DIR = AUDIO_DIR    # backwards-compatible alias
WEB_DIR = REPO_ROOT / "web"

DEFAULT_CONFIG: Dict[str, Any] = {
    "mac": "",
    "brightness": 95,
    "web_host": "127.0.0.1",
    "web_port": 5004,
}


def detect_paired_ditoo_mac() -> str:
    """Return MAC of the first paired Bluetooth device named 'Ditoo*' via bluetoothctl."""
    if not shutil.which("bluetoothctl"):
        return ""
    for args in (
        ["bluetoothctl", "devices", "Paired"],
        ["bluetoothctl", "paired-devices"],
        ["bluetoothctl", "devices"],
    ):
        try:
            res = subprocess.run(args, capture_output=True, text=True, timeout=2.0)
            if res.returncode != 0 or not res.stdout.strip():
                continue
            # Prefer Ditoo-audio over Ditoo-light BLE beacon
            fallback = ""
            for line in res.stdout.splitlines():
                m = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", line.strip())
                if not m:
                    continue
                mac, name = m.group(1), m.group(2)
                low = name.lower()
                if "ditoo-audio" in low:
                    return mac
                if "ditoo" in low and not fallback:
                    fallback = mac
            if fallback:
                return fallback
        except Exception:
            continue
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
    if os.environ.get("DITOO_BRIGHTNESS"):
        cfg["brightness"] = int(os.environ["DITOO_BRIGHTNESS"])
    if os.environ.get("DITOO_WEB_PORT"):
        cfg["web_port"] = int(os.environ["DITOO_WEB_PORT"])

    if not cfg["mac"]:
        cfg["mac"] = detect_paired_ditoo_mac()

    return cfg
