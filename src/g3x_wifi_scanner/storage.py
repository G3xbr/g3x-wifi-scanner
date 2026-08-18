from __future__ import annotations

import json
import sqlite3
import time
from collections import deque
from pathlib import Path
from typing import Any

from .models import Classification, CsiSample, FeatureFrame


class SensingStore:
    """Append-only local telemetry store with lightweight event aggregation."""

    def __init__(self, state_dir: Path, commit_interval: float = 2.0) -> None:
        state_dir.mkdir(parents=True, exist_ok=True)
        self.path = state_dir / "sensing.db"
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=NORMAL")
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS frames (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recorded_at REAL NOT NULL,
                device_timestamp REAL,
                sequence INTEGER NOT NULL,
                source TEXT NOT NULL,
                channel INTEGER NOT NULL,
                rssi REAL NOT NULL,
                noise_floor REAL NOT NULL,
                amplitudes_json TEXT NOT NULL,
                mean_amplitude REAL NOT NULL,
                amplitude_variance REAL NOT NULL,
                temporal_variance REAL NOT NULL,
                motion_energy REAL NOT NULL,
                rssi_variance REAL NOT NULL,
                baseline_distance REAL NOT NULL,
                anomaly_score REAL NOT NULL,
                threshold REAL NOT NULL,
                predicted_state TEXT NOT NULL,
                presence INTEGER NOT NULL,
                confidence REAL NOT NULL,
                room_state TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_frames_recorded_at
                ON frames(recorded_at);
            CREATE INDEX IF NOT EXISTS idx_frames_room_state
                ON frames(room_state, recorded_at);

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recorded_at REAL NOT NULL,
                kind TEXT NOT NULL,
                from_state TEXT NOT NULL,
                to_state TEXT NOT NULL,
                anomaly_score REAL NOT NULL,
                confidence REAL NOT NULL,
                details_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_recorded_at
                ON events(recorded_at);

            CREATE TABLE IF NOT EXISTS learning_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recorded_at REAL NOT NULL,
                threshold REAL NOT NULL,
                trusted_empty_samples INTEGER NOT NULL,
                baseline_updates INTEGER NOT NULL,
                baseline_scale REAL NOT NULL
            );
            """
        )
        self.connection.commit()
        self.commit_interval = commit_interval
        self.last_commit = time.monotonic()
        self.pending = 0

    def log_frame(
        self,
        sample: CsiSample,
        features: FeatureFrame,
        classification: Classification,
        threshold: float,
        room_state: str,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO frames (
                recorded_at, device_timestamp, sequence, source, channel, rssi,
                noise_floor, amplitudes_json, mean_amplitude, amplitude_variance,
                temporal_variance, motion_energy, rssi_variance, baseline_distance,
                anomaly_score, threshold, predicted_state, presence, confidence,
                room_state
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                time.time(),
                sample.timestamp,
                sample.sequence,
                sample.source,
                sample.channel,
                sample.rssi,
                sample.noise_floor,
                json.dumps(sample.amplitudes.tolist(), separators=(",", ":")),
                features.mean_amplitude,
                features.amplitude_variance,
                features.temporal_variance,
                features.motion_energy,
                features.rssi_variance,
                features.baseline_distance,
                classification.anomaly_score,
                threshold,
                classification.state,
                int(classification.presence),
                classification.confidence,
                room_state,
            ),
        )
        self.pending += 1
        if time.monotonic() - self.last_commit >= self.commit_interval:
            self.flush()

    def log_event(
        self,
        kind: str,
        from_state: str,
        to_state: str,
        classification: Classification,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        recorded_at = time.time()
        payload = details or {}
        cursor = self.connection.execute(
            """
            INSERT INTO events (
                recorded_at, kind, from_state, to_state, anomaly_score,
                confidence, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                recorded_at,
                kind,
                from_state,
                to_state,
                classification.anomaly_score,
                classification.confidence,
                json.dumps(payload, separators=(",", ":")),
            ),
        )
        self.flush()
        return {
            "id": cursor.lastrowid,
            "recorded_at": recorded_at,
            "kind": kind,
            "from_state": from_state,
            "to_state": to_state,
            "anomaly_score": classification.anomaly_score,
            "confidence": classification.confidence,
            "details": payload,
        }

    def log_learning(
        self,
        threshold: float,
        trusted_empty_samples: int,
        baseline_updates: int,
        baseline_scale: float,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO learning_snapshots (
                recorded_at, threshold, trusted_empty_samples,
                baseline_updates, baseline_scale
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                time.time(),
                threshold,
                trusted_empty_samples,
                baseline_updates,
                baseline_scale,
            ),
        )
        self.pending += 1

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT id, recorded_at, kind, from_state, to_state, anomaly_score,
                   confidence, details_json
            FROM events ORDER BY recorded_at DESC LIMIT ?
            """,
            (max(1, min(limit, 500)),),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "recorded_at": row["recorded_at"],
                "kind": row["kind"],
                "from_state": row["from_state"],
                "to_state": row["to_state"],
                "anomaly_score": row["anomaly_score"],
                "confidence": row["confidence"],
                "details": json.loads(row["details_json"]),
            }
            for row in rows
        ]

    def last_room_state(self) -> str | None:
        row = self.connection.execute(
            """
            SELECT room_state FROM frames
            WHERE room_state IN ('empty', 'occupied')
            ORDER BY recorded_at DESC LIMIT 1
            """
        ).fetchone()
        return None if row is None else str(row["room_state"])

    def summary(self, hours: float = 24.0) -> dict[str, Any]:
        since = time.time() - max(0.1, min(hours, 24 * 365)) * 3600
        row = self.connection.execute(
            """
            SELECT COUNT(*) AS frames,
                   MIN(recorded_at) AS first_at,
                   MAX(recorded_at) AS last_at,
                   AVG(anomaly_score) AS mean_score,
                   MAX(anomaly_score) AS max_score,
                   SUM(CASE WHEN room_state = 'occupied' THEN 1 ELSE 0 END)
                       AS occupied_frames
            FROM frames WHERE recorded_at >= ?
            """,
            (since,),
        ).fetchone()
        event_counts = {
            item["kind"]: item["count"]
            for item in self.connection.execute(
                """
                SELECT kind, COUNT(*) AS count
                FROM events WHERE recorded_at >= ? GROUP BY kind
                """,
                (since,),
            ).fetchall()
        }
        frames = int(row["frames"] or 0)
        occupied = int(row["occupied_frames"] or 0)
        return {
            "hours": hours,
            "frames": frames,
            "first_at": row["first_at"],
            "last_at": row["last_at"],
            "mean_anomaly_score": row["mean_score"],
            "max_anomaly_score": row["max_score"],
            "occupied_percent": round(occupied * 100 / frames, 2) if frames else 0.0,
            "events": event_counts,
            "database": str(self.path),
            "database_bytes": self.path.stat().st_size if self.path.exists() else 0,
        }

    def prune(self, retention_days: int = 30) -> int:
        """Bound raw-frame growth while retaining compact events indefinitely."""

        cutoff = time.time() - max(1, retention_days) * 86400
        cursor = self.connection.execute(
            "DELETE FROM frames WHERE recorded_at < ?", (cutoff,)
        )
        self.flush()
        return max(cursor.rowcount, 0)

    def flush(self) -> None:
        self.connection.commit()
        self.pending = 0
        self.last_commit = time.monotonic()

    def close(self) -> None:
        self.flush()
        self.connection.close()


class RoomStateTracker:
    """Temporal hysteresis: fast arrival, slow departure, no manual labels."""

    def __init__(
        self,
        arrival_seconds: float = 2.0,
        departure_seconds: float = 45.0,
        initial_state: str = "empty",
    ) -> None:
        # Never start as "unknown": a restart while occupied used to absorb the
        # first presence without emitting an arrival event.
        self.state = initial_state if initial_state in ("empty", "occupied") else "empty"
        self.candidate: str | None = None
        self.candidate_since = 0.0
        self.arrival_seconds = arrival_seconds
        self.departure_seconds = min(departure_seconds, 30.0)
        self.last_transition_at: float | None = None
        self.recent_scores: deque[float] = deque(maxlen=50)
        # (timestamp, is_empty) samples for ratio-based departure.
        self.recent_observations: deque[tuple[float, bool]] = deque(maxlen=2000)

    def update(
        self, classification: Classification, now: float | None = None
    ) -> tuple[str, dict[str, str] | None]:
        now = now if now is not None else time.monotonic()
        self.recent_scores.append(classification.anomaly_score)
        observed = "occupied" if classification.presence else "empty"
        self.recent_observations.append((now, observed == "empty"))

        if observed == self.state:
            self.candidate = None
            # Sticky occupied used to ignore brief empty dips forever if noise
            # briefly crossed the presence threshold again. Allow departure when
            # the recent window is mostly empty, even with flicker.
            if self.state == "occupied" and self._mostly_empty(now):
                previous = self.state
                self.state = "empty"
                self.candidate = None
                self.last_transition_at = now
                return self.state, {
                    "kind": "departure",
                    "from_state": previous,
                    "to_state": "empty",
                }
            return self.state, None

        if self.candidate != observed:
            self.candidate = observed
            self.candidate_since = now
            return self.state, None

        required = (
            self.arrival_seconds if observed == "occupied" else self.departure_seconds
        )
        if now - self.candidate_since < required:
            # Occupied + noisy empty candidate: fall back to ratio rule.
            if self.state == "occupied" and self._mostly_empty(now):
                previous = self.state
                self.state = "empty"
                self.candidate = None
                self.last_transition_at = now
                return self.state, {
                    "kind": "departure",
                    "from_state": previous,
                    "to_state": "empty",
                }
            return self.state, None

        previous = self.state
        self.state = observed
        self.candidate = None
        self.last_transition_at = now
        return self.state, {
            "kind": "arrival" if observed == "occupied" else "departure",
            "from_state": previous,
            "to_state": observed,
        }

    def _mostly_empty(self, now: float) -> bool:
        window = self.departure_seconds
        samples = [empty for ts, empty in self.recent_observations if now - ts <= window]
        if len(samples) < 10:
            return False
        empty_ratio = sum(1 for empty in samples if empty) / len(samples)
        return empty_ratio >= 0.60

