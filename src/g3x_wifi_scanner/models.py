from __future__ import annotations

from dataclasses import dataclass, field
from time import time

import numpy as np


@dataclass(slots=True)
class CsiSample:
    amplitudes: np.ndarray
    rssi: float
    channel: int = 0
    noise_floor: float = -95.0
    timestamp: float = field(default_factory=time)
    source: str = "unknown"
    sequence: int = 0


@dataclass(slots=True)
class FeatureFrame:
    mean_amplitude: float
    amplitude_variance: float
    temporal_variance: float
    motion_energy: float
    rssi: float
    rssi_variance: float
    baseline_distance: float
    sample_count: int


@dataclass(slots=True)
class Classification:
    presence: bool
    state: str
    confidence: float
    motion_score: float
    anomaly_score: float = 0.0


def json_safe(value: object) -> object:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    return value
