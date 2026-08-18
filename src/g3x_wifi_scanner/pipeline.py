from __future__ import annotations

import json
import math
import time
from collections import deque
from pathlib import Path

import numpy as np

from .models import Classification, CsiSample, FeatureFrame


class SensingPipeline:
    def __init__(self, state_dir: Path, window_size: int = 40) -> None:
        self.state_dir = state_dir
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.baseline_path = state_dir / "baseline.json"
        self.learning_path = state_dir / "learning.json"
        self.samples: deque[CsiSample] = deque(maxlen=window_size)
        self.baseline: np.ndarray | None = None
        self.baseline_scale = 1.0
        self.presence_threshold = 1.15
        self.trusted_empty_scores: deque[float] = deque(maxlen=7200)
        self.post_calibration_scores: deque[float] = deque(maxlen=10000)
        self.threshold_tuning_until: float | None = None
        self.trusted_empty_samples = 0
        self.baseline_updates = 0
        self.empty_candidate_since: float | None = None
        self.last_learning_save = 0
        self.calibrating = False
        self.calibration_target = 0
        self.calibration_started_at: float | None = None
        self.calibration_duration_seconds: float | None = None
        self.calibration_samples: list[np.ndarray] = []
        self.load_baseline()
        self.load_learning()

    @property
    def calibrated(self) -> bool:
        return self.baseline is not None

    @property
    def calibration_progress(self) -> float:
        if not self.calibrating or self.calibration_target <= 0:
            return 1.0 if self.calibrated else 0.0
        if (
            self.calibration_started_at is not None
            and self.calibration_duration_seconds is not None
        ):
            elapsed = time.monotonic() - self.calibration_started_at
            return min(1.0, elapsed / self.calibration_duration_seconds)
        return min(1.0, len(self.calibration_samples) / self.calibration_target)

    def start_calibration(
        self, sample_count: int, duration_seconds: float | None = None
    ) -> None:
        self.calibrating = True
        self.calibration_target = max(20, sample_count)
        self.calibration_started_at = time.monotonic()
        self.calibration_duration_seconds = (
            max(1.0, float(duration_seconds))
            if duration_seconds is not None
            else None
        )
        self.calibration_samples.clear()
        self.empty_candidate_since = None
        # A new baseline invalidates the old empty-noise distribution.
        self.presence_threshold = 1.15
        self.trusted_empty_scores.clear()
        self.trusted_empty_samples = 0
        self.baseline_updates = 0
        self.last_learning_save = 0

    def load_baseline(self) -> None:
        try:
            payload = json.loads(self.baseline_path.read_text(encoding="utf-8"))
            baseline = np.asarray(payload["baseline"], dtype=np.float32)
            if baseline.size >= 4 and np.isfinite(baseline).all():
                self.baseline = baseline
                self.baseline_scale = max(float(payload.get("scale", 1.0)), 0.05)
        except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError):
            self.baseline = None

    def load_learning(self) -> None:
        try:
            payload = json.loads(self.learning_path.read_text(encoding="utf-8"))
            self.presence_threshold = float(payload.get("presence_threshold", 1.15))
            self.presence_threshold = min(max(self.presence_threshold, 0.85), 1.45)
            scores = payload.get("trusted_empty_scores", [])
            for score in scores[-7200:]:
                value = float(score)
                if math.isfinite(value):
                    self.trusted_empty_scores.append(value)
            self.trusted_empty_samples = int(
                payload.get("trusted_empty_samples", len(self.trusted_empty_scores))
            )
            self.baseline_updates = int(payload.get("baseline_updates", 0))
        except (FileNotFoundError, ValueError, TypeError, json.JSONDecodeError):
            return

    def save_learning(self) -> None:
        self.learning_path.write_text(
            json.dumps(
                {
                    "presence_threshold": self.presence_threshold,
                    "trusted_empty_samples": self.trusted_empty_samples,
                    "baseline_updates": self.baseline_updates,
                    # Keep enough recent data to recover the local noise distribution.
                    "trusted_empty_scores": list(self.trusted_empty_scores)[-2000:],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        self.last_learning_save = self.trusted_empty_samples

    def _finish_calibration(self) -> None:
        completed_duration = self.calibration_duration_seconds
        matrix = np.stack(self.calibration_samples)
        self.baseline = np.median(matrix, axis=0).astype(np.float32)
        distances = np.mean(np.abs(matrix - self.baseline), axis=1)
        self.baseline_scale = max(float(np.percentile(distances, 95)), 0.05)
        self.baseline_path.write_text(
            json.dumps(
                {"baseline": self.baseline.tolist(), "scale": self.baseline_scale},
                indent=2,
            ),
            encoding="utf-8",
        )
        self.calibrating = False
        self.calibration_started_at = None
        self.calibration_duration_seconds = None
        self.calibration_samples.clear()
        # A long empty-room calibration can safely bootstrap the local noise
        # threshold. Observe ten more minutes to include normal radio bursts.
        if completed_duration is not None and completed_duration >= 300.0:
            self.post_calibration_scores.clear()
            self.threshold_tuning_until = time.monotonic() + 600.0

    @staticmethod
    def _resample(values: np.ndarray, size: int) -> np.ndarray:
        if values.size == size:
            return values
        source_x = np.linspace(0.0, 1.0, values.size)
        target_x = np.linspace(0.0, 1.0, size)
        return np.interp(target_x, source_x, values).astype(np.float32)

    def push(self, sample: CsiSample) -> tuple[FeatureFrame, Classification]:
        if self.baseline is not None:
            sample.amplitudes = self._resample(sample.amplitudes, self.baseline.size)
        elif self.samples:
            sample.amplitudes = self._resample(sample.amplitudes, self.samples[0].amplitudes.size)

        self.samples.append(sample)
        if self.calibrating:
            self.calibration_samples.append(sample.amplitudes.copy())
            duration_complete = (
                self.calibration_started_at is not None
                and self.calibration_duration_seconds is not None
                and time.monotonic() - self.calibration_started_at
                >= self.calibration_duration_seconds
            )
            count_complete = (
                self.calibration_duration_seconds is None
                and len(self.calibration_samples) >= self.calibration_target
            )
            if len(self.calibration_samples) >= 20 and (
                duration_complete or count_complete
            ):
                self._finish_calibration()

        matrix = np.stack([item.amplitudes for item in self.samples])
        current = matrix[-1]
        temporal = float(np.mean(np.var(matrix, axis=0))) if len(matrix) > 1 else 0.0
        delta = np.diff(matrix, axis=0)
        motion_energy = float(np.mean(np.abs(delta))) if delta.size else 0.0
        rssis = np.asarray([item.rssi for item in self.samples], dtype=np.float32)
        baseline_distance = 0.0
        if self.baseline is not None:
            baseline_distance = float(np.mean(np.abs(current - self.baseline)))

        features = FeatureFrame(
            mean_amplitude=float(np.mean(current)),
            amplitude_variance=float(np.var(current)),
            temporal_variance=temporal,
            motion_energy=motion_energy,
            rssi=float(sample.rssi),
            rssi_variance=float(np.var(rssis)),
            baseline_distance=baseline_distance,
            sample_count=len(matrix),
        )
        classification = self.classify(features)
        self.tune_threshold_after_calibration(classification)
        self.learn_empty_environment(sample, features, classification)
        return features, classification

    def classify(self, features: FeatureFrame) -> Classification:
        if self.calibrating or self.baseline is None:
            return Classification(False, "calibrating", 0.0, 0.0, 0.0)

        distance_score = features.baseline_distance / self.baseline_scale
        motion_score = features.motion_energy / max(self.baseline_scale * 0.6, 0.08)
        rssi_score = math.sqrt(max(features.rssi_variance, 0.0)) / 2.5
        combined = 0.58 * distance_score + 0.32 * motion_score + 0.10 * rssi_score
        confidence = float(1.0 - math.exp(-max(0.0, combined - 0.45)))
        presence = combined >= self.presence_threshold
        # RuView-compatible motion_level vocabulary.
        if not presence:
            state = "absent"
        elif motion_score >= 1.7:
            state = "active"
        else:
            state = "present_still"
        return Classification(
            presence,
            state,
            min(confidence, 1.0),
            float(motion_score),
            float(combined),
        )

    def learn_empty_environment(
        self,
        sample: CsiSample,
        features: FeatureFrame,
        classification: Classification,
    ) -> bool:
        """Adapt only inside the already-known empty envelope.

        This is deliberately conservative. Unsupervised learning cannot know that
        a motionless person is not furniture, so anomalous stable states are never
        folded into the baseline.
        """

        if self.calibrating or self.baseline is None:
            self.empty_candidate_since = None
            return False

        trusted = (
            not classification.presence
            and features.baseline_distance <= self.baseline_scale * 0.65
            and classification.motion_score <= 0.55
            and features.rssi_variance <= 2.0
        )
        now = time.monotonic()
        if not trusted:
            self.empty_candidate_since = None
            return False
        if self.empty_candidate_since is None:
            self.empty_candidate_since = now
            return False
        # Five quiet minutes before any autonomous update prevents an arrival
        # followed by stillness from quickly becoming the new "empty".
        if now - self.empty_candidate_since < 300.0:
            return False

        self.trusted_empty_scores.append(classification.anomaly_score)
        self.trusted_empty_samples += 1

        # Very slow baseline drift: roughly hours, never abrupt room changes.
        alpha = 0.0005
        self.baseline = (
            (1.0 - alpha) * self.baseline + alpha * sample.amplitudes
        ).astype(np.float32)
        self.baseline_scale = max(
            0.05,
            (1.0 - alpha) * self.baseline_scale
            + alpha * max(features.baseline_distance, 0.05),
        )
        self.baseline_updates += 1

        if len(self.trusted_empty_scores) >= 100:
            learned = float(np.percentile(self.trusted_empty_scores, 99)) + 0.20
            target = min(max(learned, 0.85), 1.45)
            # Threshold also moves slowly to avoid behavior changes mid-session.
            self.presence_threshold = (
                0.995 * self.presence_threshold + 0.005 * target
            )

        if self.trusted_empty_samples - self.last_learning_save >= 120:
            self.save_baseline()
            self.save_learning()
        return True

    def tune_threshold_after_calibration(
        self, classification: Classification
    ) -> bool:
        """Estimate a low-false-positive threshold after a long empty calibration."""

        if self.threshold_tuning_until is None or self.calibrating:
            return False
        now = time.monotonic()
        if now < self.threshold_tuning_until:
            if math.isfinite(classification.anomaly_score):
                self.post_calibration_scores.append(classification.anomaly_score)
            return False

        if len(self.post_calibration_scores) >= 100:
            learned = float(np.percentile(self.post_calibration_scores, 99.5)) + 0.08
            self.presence_threshold = min(max(learned, 0.85), 1.45)
            self.save_learning()
        self.threshold_tuning_until = None
        return True

    def save_baseline(self) -> None:
        if self.baseline is None:
            return
        self.baseline_path.write_text(
            json.dumps(
                {"baseline": self.baseline.tolist(), "scale": self.baseline_scale},
                indent=2,
            ),
            encoding="utf-8",
        )

    def learning_status(self) -> dict[str, object]:
        quiet_seconds = (
            max(0.0, time.monotonic() - self.empty_candidate_since)
            if self.empty_candidate_since is not None
            else 0.0
        )
        return {
            "mode": "unsupervised_conservative",
            "presence_threshold": round(self.presence_threshold, 4),
            "trusted_empty_samples": self.trusted_empty_samples,
            "baseline_updates": self.baseline_updates,
            "quiet_seconds": round(quiet_seconds, 1),
            "learning_active": quiet_seconds >= 300.0,
            "threshold_tuning": self.threshold_tuning_until is not None,
            "threshold_tuning_remaining_seconds": (
                round(max(0.0, self.threshold_tuning_until - time.monotonic()), 1)
                if self.threshold_tuning_until is not None
                else 0.0
            ),
            "threshold_training_samples": len(self.post_calibration_scores),
        }

    def signal_field(
        self, features: FeatureFrame, classification: Classification, grid: int = 20
    ) -> dict[str, object]:
        """Produce an honest visual field, not a measured physical position."""

        confidence = classification.confidence
        energy = min(1.0, features.motion_energy / max(self.baseline_scale * 2.0, 0.2))
        values: list[float] = []
        # Fixed center until multiple spatial links become available.
        center_x = 0.5 + math.sin(features.mean_amplitude * 0.15) * 0.08 * confidence
        center_z = 0.5 + math.cos(features.rssi * 0.08) * 0.06 * confidence
        sigma = 0.12 + 0.13 * energy
        for z in range(grid):
            for x in range(grid):
                nx = x / (grid - 1)
                nz = z / (grid - 1)
                distance2 = (nx - center_x) ** 2 + (nz - center_z) ** 2
                value = confidence * math.exp(-distance2 / (2 * sigma**2))
                values.append(round(value, 5))
        return {
            "grid": grid,
            "grid_size": [grid, 1, grid],
            "values": values,
            "center": [round(center_x, 4), round(center_z, 4)],
            "spatially_measured": False,
        }

    def build_message(
        self,
        sample: CsiSample,
        features: FeatureFrame,
        classification: Classification,
        rssi_observations: dict[str, list[dict[str, object]]],
    ) -> dict[str, object]:
        # Compatible with RuView sensing_update + G3X UI extras.
        return {
            "type": "sensing_update",
            "timestamp": sample.timestamp,
            "source": sample.source,
            "sequence": sample.sequence,
            "channel": sample.channel,
            "nodes": [
                {
                    "node_id": 1,
                    "rssi_dbm": features.rssi,
                    "position": [2.0, 0.0, 1.5],
                    "amplitude": [],
                    "subcarrier_count": sample.amplitudes.size,
                }
            ],
            "classification": {
                "motion_level": classification.state,
                "presence": classification.presence,
                "confidence": classification.confidence,
                "state": classification.state,
                "motion_score": classification.motion_score,
                "anomaly_score": classification.anomaly_score,
            },
            "features": {
                "mean_rssi": features.rssi,
                "variance": features.temporal_variance,
                "std": math.sqrt(max(features.temporal_variance, 0.0)),
                "motion_band_power": features.motion_energy,
                "mean_amplitude": features.mean_amplitude,
                "amplitude_variance": features.amplitude_variance,
                "temporal_variance": features.temporal_variance,
                "motion_energy": features.motion_energy,
                "rssi": features.rssi,
                "rssi_variance": features.rssi_variance,
                "baseline_distance": features.baseline_distance,
                "sample_count": features.sample_count,
            },
            "calibration": {
                "active": self.calibrating,
                "calibrated": self.calibrated,
                "progress": self.calibration_progress,
                "scale": self.baseline_scale,
                "duration_seconds": self.calibration_duration_seconds,
                "elapsed_seconds": (
                    round(time.monotonic() - self.calibration_started_at, 1)
                    if self.calibration_started_at is not None
                    else None
                ),
            },
            "learning": self.learning_status(),
            "signal_field": self.signal_field(features, classification),
            "rssi_observations": rssi_observations,
        }
