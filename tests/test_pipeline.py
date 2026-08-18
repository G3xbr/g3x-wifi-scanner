from __future__ import annotations

import time

import numpy as np

from g3x_wifi_scanner.models import CsiSample
from g3x_wifi_scanner.pipeline import SensingPipeline


def sample(value: float, seq: int, rssi: float = -45.0) -> CsiSample:
    return CsiSample(
        amplitudes=np.full(16, value, dtype=np.float32),
        rssi=rssi,
        channel=6,
        source="test",
        sequence=seq,
    )


def test_calibration_persists_and_idle_is_quiet(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path, window_size=20)
    pipeline.start_calibration(20)
    for index in range(20):
        features, classification = pipeline.push(sample(30 + (index % 2) * 0.02, index))
    assert pipeline.calibrated
    assert not pipeline.calibrating
    assert pipeline.baseline_path.exists()
    assert classification.state in ("calibrating", "absent")

    _, classification = pipeline.push(sample(30.01, 21))
    assert classification.state == "absent"
    assert not classification.presence

    restored = SensingPipeline(tmp_path)
    assert restored.calibrated


def test_large_perturbation_detects_presence(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path, window_size=20)
    pipeline.start_calibration(20)
    for index in range(20):
        pipeline.push(sample(30.0, index))

    states = []
    for index in range(20, 35):
        amplitudes = np.array(
            [30 + ((index + bin_index) % 3) * 7 for bin_index in range(16)],
            dtype=np.float32,
        )
        _, classification = pipeline.push(
            CsiSample(amplitudes, -45 + (index % 3) * 3, channel=6, source="test")
        )
        states.append(classification.state)
    assert "active" in states
    assert classification.presence


def test_signal_field_contract(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path)
    pipeline.start_calibration(20)
    for index in range(20):
        features, classification = pipeline.push(sample(30.0, index))
    field = pipeline.signal_field(features, classification)
    assert field["grid"] == 20
    assert field["grid_size"] == [20, 1, 20]
    assert len(field["values"]) == 400
    assert field["spatially_measured"] is False


def test_ruview_compatible_message(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path)
    pipeline.start_calibration(20)
    for index in range(20):
        sample_item = sample(30.0, index)
        features, classification = pipeline.push(sample_item)
    message = pipeline.build_message(sample_item, features, classification, {})
    assert message["type"] == "sensing_update"
    assert message["classification"]["motion_level"] in (
        "absent",
        "present_still",
        "active",
        "calibrating",
    )
    assert "mean_rssi" in message["features"]
    assert message["nodes"][0]["rssi_dbm"] == features.rssi
    assert "learning" in message
    assert "anomaly_score" in message["classification"]


def test_continuous_learning_only_uses_trusted_empty(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path, window_size=20)
    pipeline.start_calibration(20)
    for index in range(20):
        pipeline.push(sample(30.0, index))

    pipeline.empty_candidate_since = time.monotonic() - 301
    for index in range(120):
        pipeline.push(sample(30.0, 100 + index))

    assert pipeline.trusted_empty_samples >= 100
    assert pipeline.baseline_updates >= 100
    assert pipeline.learning_path.exists()

    learned_before = pipeline.trusted_empty_samples
    pipeline.push(sample(80.0, 999, rssi=-30))
    assert pipeline.trusted_empty_samples == learned_before


def test_time_based_calibration_finishes_by_elapsed_time(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path)
    pipeline.start_calibration(10_000, duration_seconds=60)
    for index in range(20):
        pipeline.push(sample(30.0, index))
    assert pipeline.calibrating

    assert pipeline.calibration_started_at is not None
    pipeline.calibration_started_at = time.monotonic() - 61
    pipeline.push(sample(30.0, 21))
    assert not pipeline.calibrating
    assert pipeline.calibrated


def test_post_calibration_threshold_uses_empty_noise_quantile(tmp_path) -> None:
    pipeline = SensingPipeline(tmp_path)
    pipeline.threshold_tuning_until = time.monotonic() - 1
    pipeline.post_calibration_scores.extend([0.3] * 198 + [0.8, 0.9])
    classification = pipeline.classify(
        pipeline.push(sample(30.0, 1))[0]
    )
    pipeline.threshold_tuning_until = time.monotonic() - 1
    assert pipeline.tune_threshold_after_calibration(classification)
    assert 0.85 <= pipeline.presence_threshold <= 1.8
    assert pipeline.threshold_tuning_until is None
