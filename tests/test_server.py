from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from g3x_wifi_scanner.config import Settings
from g3x_wifi_scanner.server import create_app


def settings(tmp_path: Path) -> Settings:
    return Settings(
        source="simulated",
        sample_hz=30,
        calibration_seconds=0.7,
        state_dir=tmp_path,
        ui_dir=Path(__file__).parents[1] / "ui",
    )


def test_health_and_ui(tmp_path) -> None:
    with TestClient(create_app(settings(tmp_path))) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["source"] == "simulated"
        assert client.get("/").status_code == 200
        assert "G3x Wifi Scanner" in client.get("/").text
        vendor = client.get("/vendor/three.module.min.js")
        assert vendor.status_code == 200
        assert len(vendor.content) > 300_000
        assert client.get("/missing.js").status_code == 404


def test_websocket_receives_frame(tmp_path) -> None:
    with TestClient(create_app(settings(tmp_path))) as client:
        with client.websocket_connect("/ws/sensing") as websocket:
            websocket.send_text("hello")
            message = websocket.receive_json()
            assert message["type"] == "sensing_update"
            assert message["source"] == "simulated"
            assert message["classification"]["motion_level"]
            assert len(message["signal_field"]["values"]) == 400


def test_calibration_endpoint(tmp_path) -> None:
    with TestClient(create_app(settings(tmp_path))) as client:
        response = client.post("/api/calibrate?seconds=1")
        assert response.status_code == 200
        assert response.json()["samples"] >= 20
        health = client.get("/health")
        assert health.status_code == 200
        assert "mode" in health.json()
        assert "learning" in health.json()
        assert "storage" in health.json()
        assert client.get("/api/events").status_code == 200
        assert client.get("/api/history/summary?hours=1").status_code == 200
