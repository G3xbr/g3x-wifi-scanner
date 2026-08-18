"""Offline prototype: baseline-free stability detector, validated on today's log."""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

DB = Path.home() / ".g3x-wifi-scanner" / "sensing.db"


def load(start: float, end: float) -> tuple[np.ndarray, np.ndarray]:
    con = sqlite3.connect(DB)
    rows = con.execute(
        "SELECT recorded_at, amplitudes_json FROM frames "
        "WHERE recorded_at BETWEEN ? AND ? ORDER BY recorded_at",
        (start, end),
    ).fetchall()
    con.close()
    times, amps = [], []
    width = None
    for ts, raw in rows:
        try:
            values = np.asarray(json.loads(raw), dtype=np.float32)
        except (TypeError, ValueError):
            continue
        if values.size < 8 or not np.isfinite(values).all():
            continue
        if width is None:
            width = values.size
        if values.size != width:
            src = np.linspace(0.0, 1.0, values.size)
            dst = np.linspace(0.0, 1.0, width)
            values = np.interp(dst, src, values).astype(np.float32)
        times.append(ts)
        amps.append(values)
    return np.asarray(times), np.stack(amps) if amps else np.empty((0, 0))


def structure_ratio(matrix: np.ndarray) -> float:
    """How much slow structure exists beyond frame-to-frame measurement noise.

    An empty room only jitters at the noise floor, so the ratio sits near 1.
    A body adds slow drift that inflates the long-window spread.
    """
    if matrix.shape[0] < 8:
        return 1.0
    diffs = np.diff(matrix, axis=0)
    sigma_short = float(np.mean(np.std(diffs, axis=0))) / np.sqrt(2.0)
    sigma_long = float(np.mean(np.std(matrix, axis=0)))
    return sigma_long / max(sigma_short, 1e-6)


def rolling(times: np.ndarray, amps: np.ndarray, window_s: float) -> list[tuple[float, float]]:
    out = []
    start = 0
    for i in range(len(times)):
        while times[i] - times[start] > window_s:
            start += 1
        if i - start >= 20:
            out.append((times[i], structure_ratio(amps[start : i + 1])))
    return out


def hhmm(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def span(day: datetime, h1: int, m1: int, h2: int, m2: int) -> tuple[float, float]:
    a = day.replace(hour=h1, minute=m1, second=0, microsecond=0).timestamp()
    b = day.replace(hour=h2, minute=m2, second=0, microsecond=0).timestamp()
    return a, b


def main() -> None:
    day = datetime.now()
    labels = [
        ("PRESENTE (no PC)", span(day, 20, 39, 20, 52)),
        ("SAINDO do quarto", span(day, 20, 53, 20, 56)),
        ("em casa, outro comodo", span(day, 20, 57, 21, 9)),
        ("VAZIO (fora de casa)", span(day, 21, 13, 21, 40)),
        ("CHEGOU em casa", span(day, 21, 41, 21, 43)),
        ("em casa, outro comodo", span(day, 21, 44, 21, 50)),
        ("ENTROU no quarto", span(day, 21, 51, 21, 53)),
        ("PRESENTE (no PC)", span(day, 21, 54, 21, 58)),
    ]
    for window_s in (30.0, 60.0, 120.0):
        print(f"\n===== janela {window_s:.0f}s =====")
        for name, (a, b) in labels:
            times, amps = load(a, b)
            if amps.size == 0:
                print(f"{name:24s} sem dados")
                continue
            series = [v for _, v in rolling(times, amps, window_s)]
            if not series:
                print(f"{name:24s} curto demais")
                continue
            arr = np.asarray(series)
            print(
                f"{hhmm(a)}-{hhmm(b)} {name:24s} "
                f"ratio med={np.median(arr):5.2f} p10={np.percentile(arr,10):5.2f} "
                f"p90={np.percentile(arr,90):5.2f}"
            )


if __name__ == "__main__":
    sys.exit(main())
