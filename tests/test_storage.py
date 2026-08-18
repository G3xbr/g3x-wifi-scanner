from __future__ import annotations

import time

import numpy as np

from g3x_wifi_scanner.models import Classification, CsiSample, FeatureFrame
from g3x_wifi_scanner.storage import RoomStateTracker, SensingStore


def classification(presence: bool, score: float = 0.2) -> Classification:
    return Classification(
        presence=presence,
        state="active" if presence else "absent",
        confidence=0.8 if presence else 0.1,
        motion_score=2.0 if presence else 0.1,
        anomaly_score=score,
    )


def test_room_state_hysteresis_generates_arrival_and_departure() -> None:
    tracker = RoomStateTracker(arrival_seconds=2.0, departure_seconds=5.0)
    state, event = tracker.update(classification(False), now=0.0)
    assert state == "empty"
    assert event is None

    tracker.update(classification(True, 2.0), now=1.0)
    state, event = tracker.update(classification(True, 2.0), now=3.1)
    assert state == "occupied"
    assert event is not None and event["kind"] == "arrival"

    tracker.update(classification(False), now=4.0)
    state, event = tracker.update(classification(False), now=9.1)
    assert state == "empty"
    assert event is not None and event["kind"] == "departure"


def test_restart_while_occupied_still_emits_departure_then_arrival() -> None:
    tracker = RoomStateTracker(
        arrival_seconds=2.0, departure_seconds=3.0, initial_state="occupied"
    )
    state, event = tracker.update(classification(True, 2.0), now=0.0)
    assert state == "occupied"
    assert event is None

    tracker.update(classification(False), now=1.0)
    state, event = tracker.update(classification(False), now=4.1)
    assert state == "empty"
    assert event is not None and event["kind"] == "departure"

    tracker.update(classification(True, 2.0), now=5.0)
    state, event = tracker.update(classification(True, 2.0), now=7.1)
    assert state == "occupied"
    assert event is not None and event["kind"] == "arrival"


def test_departure_tolerates_presence_flicker() -> None:
    tracker = RoomStateTracker(
        arrival_seconds=2.0, departure_seconds=10.0, initial_state="occupied"
    )
    # Mostly empty for 10s with brief occupied blips that used to reset hysteresis.
    last_event = None
    state = "occupied"
    for second in range(0, 12):
        presence = second in (3, 7)  # short noise spikes
        state, event = tracker.update(
            classification(presence, 2.0 if presence else 0.2), now=float(second)
        )
        if event is not None:
            last_event = event
    assert state == "empty"
    assert last_event is not None and last_event["kind"] == "departure"


def test_sqlite_store_logs_frames_events_and_summary(tmp_path) -> None:
    store = SensingStore(tmp_path, commit_interval=0)
    sample = CsiSample(
        amplitudes=np.arange(16, dtype=np.float32),
        rssi=-48,
        channel=3,
        source="esp32",
        sequence=7,
    )
    features = FeatureFrame(8, 2, 0.4, 0.2, -48, 0.3, 0.1, 10)
    detected = classification(True, 1.8)
    store.log_frame(sample, features, detected, 1.15, "occupied")
    event = store.log_event("arrival", "empty", "occupied", detected)

    summary = store.summary(1)
    assert summary["frames"] == 1
    assert summary["events"]["arrival"] == 1
    assert summary["occupied_percent"] == 100.0
    assert store.recent_events()[0]["id"] == event["id"]
    store.close()
    assert (tmp_path / "sensing.db").exists()
