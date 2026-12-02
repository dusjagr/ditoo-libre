"""Zero-dependency real-time PipeWire audio envelope monitor using `parec`."""
from __future__ import annotations

import math
import shutil
import struct
import subprocess
import threading
import time
from typing import Optional, Tuple


def compute_pcm_levels(pcm_bytes: bytes, gain: float = 1.0) -> Tuple[float, float, float]:
    """Compute (center, left, right) audio envelope in [0.0, 1.0] from stereo s16le PCM."""
    n_samples = len(pcm_bytes) // 2
    if n_samples < 2:
        return 0.0, 0.0, 0.0
    n_pairs = n_samples // 2
    if n_pairs == 0:
        return 0.0, 0.0, 0.0

    samples = struct.unpack(f"<{n_pairs * 2}h", pcm_bytes[: n_pairs * 4])
    sum_l2 = 0.0
    sum_r2 = 0.0
    diff_sum = 0.0
    prev_m = 0.0
    for i in range(0, len(samples), 2):
        lf = samples[i] / 32768.0
        rf = samples[i + 1] / 32768.0
        sum_l2 += lf * lf
        sum_r2 += rf * rf
        m = 0.5 * (lf + rf)
        if i > 0:
            diff_sum += abs(m - prev_m)
        prev_m = m

    rms_l = math.sqrt(sum_l2 / n_pairs)
    rms_r = math.sqrt(sum_r2 / n_pairs)
    rms_m = 0.5 * (rms_l + rms_r)
    punch = diff_sum / max(1, n_pairs - 1)

    def _map(val: float) -> float:
        scaled = max(0.0, (val * 2.4 + punch * 0.85) * gain)
        if scaled <= 1e-4:
            return 0.0
        return min(1.0, math.pow(scaled, 0.58))

    center = _map(rms_m)
    left = _map(rms_l)
    right = _map(rms_r)
    return center, left, right


def demo_kitt_levels(t: float) -> Tuple[float, float, float]:
    """Synthesize a crisp Knight Rider K.I.T.T. speech cadence when no live audio is active."""
    syllable = abs(math.sin(t * 7.8) * 0.65 + math.sin(t * 13.4) * 0.35)
    phrase_gate = 0.25 + 0.75 * max(0.0, math.sin(t * 1.9 + 0.4 * math.sin(t * 0.7)))
    center = max(0.05, min(1.0, syllable * phrase_gate))
    left = max(0.03, min(1.0, center * (0.64 + 0.16 * math.sin(t * 9.5))))
    right = max(0.03, min(1.0, center * (0.64 + 0.16 * math.cos(t * 8.9))))
    return center, left, right


def resolve_monitor_source(mac: str = "", mode: str = "bt") -> str:
    """Resolve PipeWire/PulseAudio source string for 'bt', 'mic', or 'demo'."""
    m = (mode or "bt").strip().lower()
    if m == "demo":
        return ""
    if m == "mic":
        return "@DEFAULT_SOURCE@"

    if shutil.which("pactl"):
        try:
            res = subprocess.run(["pactl", "list", "sources", "short"], capture_output=True, text=True, timeout=2.0)
            lines = [ln.split()[1] for ln in res.stdout.splitlines() if len(ln.split()) >= 2]
            if mac:
                card_key = mac.strip().upper().replace(":", "_")
                for src in lines:
                    if f"bluez_output.{card_key}" in src and src.endswith(".monitor"):
                        return src
            for src in lines:
                if src.startswith("bluez_output.") and src.endswith(".monitor"):
                    return src
            def_res = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=2.0)
            sink = def_res.stdout.strip()
            if sink:
                return f"{sink}.monitor"
        except Exception:
            pass
    return "@DEFAULT_MONITOR@"


class AudioLevelMonitor:
    """Background PipeWire `parec` RMS envelope tracker with automatic fallback."""

    def __init__(self, mac: str = "", source_mode: str = "bt", gain: float = 1.35) -> None:
        self.mac = mac
        self.source_mode = source_mode
        self.gain = float(gain)
        self.active_source = ""
        self._lock = threading.Lock()
        self._levels: Tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._last_sample_at = 0.0
        self._stop = threading.Event()
        self._restart = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._proc: Optional[subprocess.Popen] = None

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._restart.clear()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._terminate_proc()
        th = self._thread
        if th is not None and th.is_alive():
            th.join(timeout=1.0)
        self._thread = None

    def set_config(self, source_mode: Optional[str] = None, gain: Optional[float] = None) -> None:
        restart_needed = False
        with self._lock:
            if source_mode is not None:
                m = source_mode.strip().lower()
                if m in ("bt", "mic", "demo") and m != self.source_mode:
                    self.source_mode = m
                    self._levels = (0.0, 0.0, 0.0)
                    self._last_sample_at = 0.0
                    restart_needed = True
            if gain is not None:
                self.gain = max(0.2, min(4.0, float(gain)))
        if restart_needed:
            self._restart.set()
            self._terminate_proc()

    def _terminate_proc(self) -> None:
        proc = self._proc
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            self._proc = None

    def _run(self) -> None:
        parec_bin = shutil.which("parec")
        while not self._stop.is_set():
            self._restart.clear()
            mode = self.source_mode
            if mode == "demo" or not parec_bin:
                self.active_source = "demo"
                self._stop.wait(0.2)
                continue

            src = resolve_monitor_source(self.mac, mode)
            self.active_source = src
            cmd = [
                parec_bin,
                "--format=s16le",
                "--rate=16000",
                "--channels=2",
                "--latency-msec=30",
            ]
            if src:
                cmd.extend(["-d", src])

            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                self._proc = proc
                assert proc.stdout is not None
                while not self._stop.is_set() and not self._restart.is_set():
                    chunk = proc.stdout.read(1280)
                    if not chunk:
                        break
                    c, l, r = compute_pcm_levels(chunk, gain=self.gain)
                    with self._lock:
                        oc, ol, or_ = self._levels
                        sc = oc + (c - oc) * (0.68 if c >= oc else 0.24)
                        sl = ol + (l - ol) * (0.68 if l >= ol else 0.24)
                        sr = or_ + (r - or_) * (0.68 if r >= or_ else 0.24)
                        self._levels = (sc, sl, sr)
                        self._last_sample_at = time.monotonic()
            except Exception:
                pass
            finally:
                self._terminate_proc()

            if not self._stop.is_set() and not self._restart.is_set():
                self._stop.wait(0.6)

    def get_levels(self, t: float) -> Tuple[float, float, float]:
        if self.source_mode == "demo" or not shutil.which("parec"):
            c, l, r = demo_kitt_levels(t)
            with self._lock:
                self._levels = (c, l, r)
            return c, l, r
        with self._lock:
            if time.monotonic() - self._last_sample_at > 1.0:
                return 0.0, 0.0, 0.0
            return self._levels
