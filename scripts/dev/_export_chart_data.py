"""Export compact day telemetry for the occupancy HTML chart."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

DB = Path.home() / ".g3x-wifi-scanner" / "sensing.db"
OUT = Path(__file__).resolve().parent / "_chart_data.json"

TRUTH = [
    ("13:18", "14:10", "No PC", "present", True),
    ("14:10", "15:35", "Fora de casa (almoco)", "empty", False),
    ("15:35", "15:45", "No PC (poucos min)", "present", True),
    ("15:45", "17:15", "Vinho na sala", "present_other", True),
    ("17:15", "19:50", "Dormindo", "present_still", True),
    ("19:50", "20:30", "Acordado na cama", "present_still", True),
    ("20:30", "21:10", "Levantou, em casa", "present", True),
    ("21:10", "21:50", "Fora de casa", "empty", False),
    ("21:50", None, "Voltou, no PC", "present", True),
]


def parse_hm(s: str, day: datetime) -> float:
    h, m = map(int, s.split(":"))
    return day.replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def hhmm(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def hhmmss(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def main() -> None:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    tmin, tmax, n_frames = con.execute(
        "SELECT MIN(recorded_at), MAX(recorded_at), COUNT(*) FROM frames"
    ).fetchone()
    day = datetime.fromtimestamp(tmin).replace(hour=0, minute=0, second=0, microsecond=0)

    buckets = []
    for r in con.execute(
        """
        SELECT CAST(recorded_at/60 AS INT)*60 AS m,
               COUNT(*) AS n,
               AVG(anomaly_score) AS a,
               AVG(baseline_distance) AS bd,
               AVG(motion_energy) AS me,
               AVG(temporal_variance) AS tv,
               AVG(rssi) AS rssi,
               AVG(threshold) AS thr,
               SUM(presence) AS pres,
               SUM(CASE WHEN room_state='occupied' THEN 1 ELSE 0 END) AS occ
        FROM frames GROUP BY 1 ORDER BY 1
        """
    ):
        n = r["n"] or 1
        buckets.append(
            {
                "t": hhmm(r["m"]),
                "ts": r["m"],
                "n": n,
                "a": round(r["a"] or 0, 3),
                "bd": round(r["bd"] or 0, 3),
                "me": round(r["me"] or 0, 3),
                "tv": round(r["tv"] or 0, 3),
                "rssi": round(r["rssi"] or 0, 2),
                "thr": round(r["thr"] or 0, 3),
                "pres": round(100.0 * (r["pres"] or 0) / n, 1),
                "occ": round(100.0 * (r["occ"] or 0) / n, 1),
            }
        )

    events = []
    for r in con.execute("SELECT * FROM events ORDER BY recorded_at"):
        events.append(
            {
                "t": hhmmss(r["recorded_at"]),
                "ts": r["recorded_at"],
                "kind": r["kind"],
                "from": r["from_state"],
                "to": r["to_state"],
                "score": round(r["anomaly_score"], 3),
            }
        )

    windows = []
    for i, (start_s, end_s, desc, kind, home) in enumerate(TRUTH):
        start = parse_hm(start_s, day)
        end = parse_hm(end_s, day) if end_s else tmax
        windows.append(
            {
                "start": start_s,
                "end": end_s or hhmm(tmax),
                "start_ts": start,
                "end_ts": end,
                "desc": desc,
                "kind": kind,
                "home": home,
            }
        )

    gaps = []
    prev = None
    for (ts,) in con.execute("SELECT recorded_at FROM frames ORDER BY recorded_at"):
        if prev is not None and ts - prev > 90:
            gaps.append({"from": hhmmss(prev), "to": hhmmss(ts), "sec": round(ts - prev)})
        prev = ts

    out = {
        "coverage": {
            "start": hhmmss(tmin),
            "end": hhmmss(tmax),
            "hours": round((tmax - tmin) / 3600, 2),
            "frames": n_frames,
            "events": len(events),
            "fps": round(n_frames / (tmax - tmin), 2) if tmax > tmin else 0,
        },
        "windows": windows,
        "events": events,
        "gaps": gaps,
        "minutes": buckets,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print("wrote", OUT, "minutes", len(buckets), "events", len(events), "end", hhmmss(tmax))
    con.close()


if __name__ == "__main__":
    main()
