from __future__ import annotations

import argparse
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

STATE_DIR_NAME = ".g3x-wifi-scanner"
LEGACY_STATE_DIR_NAME = ".g3x-sense"


def default_state_dir() -> Path:
    return Path.home() / STATE_DIR_NAME


def migrate_state_dir() -> Path:
    """Move legacy ~/.g3x-sense to ~/.g3x-wifi-scanner on first run."""
    new_dir = default_state_dir()
    if new_dir.exists():
        return new_dir
    legacy = Path.home() / LEGACY_STATE_DIR_NAME
    if legacy.exists():
        shutil.move(str(legacy), str(new_dir))
    return new_dir


def _env(name: str, legacy: str, default: str) -> str:
    return os.getenv(name) or os.getenv(legacy, default)


@dataclass(slots=True)
class Settings:
    source: str = "auto"
    serial_port: str = "COM3"
    serial_baud: int = 115200
    host: str = "127.0.0.1"
    port: int = 8765
    sample_hz: float = 10.0
    calibration_seconds: float = 20.0
    rssi_ssids: tuple[str, ...] = ()
    ui_dir: Path = Path(__file__).resolve().parents[2] / "ui"
    state_dir: Path = default_state_dir()

    @classmethod
    def from_env(cls) -> "Settings":
        ssids_raw = _env("G3X_SCANNER_RSSI_SSIDS", "G3X_RSSI_SSIDS", "")
        ssids = tuple(item.strip() for item in ssids_raw.split(",") if item.strip())
        return cls(
            source=_env("G3X_SCANNER_SOURCE", "G3X_SOURCE", "auto").lower(),
            serial_port=_env("G3X_SCANNER_SERIAL_PORT", "G3X_SERIAL_PORT", "COM3"),
            serial_baud=int(_env("G3X_SCANNER_SERIAL_BAUD", "G3X_SERIAL_BAUD", "115200")),
            host=_env("G3X_SCANNER_HOST", "G3X_HOST", "127.0.0.1"),
            port=int(_env("G3X_SCANNER_PORT", "G3X_PORT", "8765")),
            sample_hz=float(_env("G3X_SCANNER_SAMPLE_HZ", "G3X_SAMPLE_HZ", "10")),
            calibration_seconds=float(
                _env("G3X_SCANNER_CALIBRATION_SECONDS", "G3X_CALIBRATION_SECONDS", "20")
            ),
            rssi_ssids=ssids,
            state_dir=migrate_state_dir(),
        )


def parse_args() -> Settings:
    env = Settings.from_env()
    parser = argparse.ArgumentParser(description="G3x Wifi Scanner local server")
    parser.add_argument("--source", choices=("auto", "serial", "simulated"), default=env.source)
    parser.add_argument("--serial-port", default=env.serial_port)
    parser.add_argument("--serial-baud", type=int, default=env.serial_baud)
    parser.add_argument("--host", default=env.host)
    parser.add_argument("--port", type=int, default=env.port)
    parser.add_argument("--calibration-seconds", type=float, default=env.calibration_seconds)
    args = parser.parse_args()
    env.source = args.source
    env.serial_port = args.serial_port
    env.serial_baud = args.serial_baud
    env.host = args.host
    env.port = args.port
    env.calibration_seconds = args.calibration_seconds
    return env
