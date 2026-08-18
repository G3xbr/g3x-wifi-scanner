from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .pipeline import SensingPipeline
from .sources import SampleSource, build_source, scan_windows_rssi
from .storage import RoomStateTracker, SensingStore

logger = logging.getLogger(__name__)


class Runtime:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.pipeline = SensingPipeline(settings.state_dir)
        self.store = SensingStore(settings.state_dir)
        self.store.prune(30)
        restored = self.store.last_room_state() or "empty"
        # If the previous process got stuck "occupied" while the radio is now
        # mostly quiet, start empty so departure/arrival can recover cleanly.
        try:
            import sqlite3

            connection = sqlite3.connect(self.store.path)
            rows = connection.execute(
                """
                SELECT presence FROM frames
                ORDER BY recorded_at DESC LIMIT 80
                """
            ).fetchall()
            connection.close()
            if rows:
                occupied_ratio = sum(1 for row in rows if row[0]) / len(rows)
                if occupied_ratio < 0.4:
                    restored = "empty"
        except Exception:
            pass
        self.room_tracker = RoomStateTracker(initial_state=restored)
        self.source: SampleSource = build_source(
            settings.source,
            settings.serial_port,
            settings.serial_baud,
            settings.sample_hz,
        )
        self.clients: set[WebSocket] = set()
        self.latest: dict[str, object] | None = None
        self.started_at = time.time()
        self.frames = 0
        self.task: asyncio.Task[None] | None = None
        self.rssi_observations: dict[str, list[dict[str, object]]] = {}
        self.last_rssi_scan = 0.0
        self.last_learning_snapshot = 0.0
        previous_events = self.store.recent_events(1)
        self.last_event: dict[str, object] | None = (
            previous_events[0] if previous_events else None
        )

    async def start(self) -> None:
        if not self.pipeline.calibrated:
            count = int(self.settings.calibration_seconds * self.settings.sample_hz)
            self.pipeline.start_calibration(
                count, duration_seconds=self.settings.calibration_seconds
            )
        self.task = asyncio.create_task(self.run(), name="g3x-sensing-loop")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
        await self.source.close()
        self.pipeline.save_baseline()
        self.pipeline.save_learning()
        self.store.close()

    async def run(self) -> None:
        try:
            async for sample in self.source.samples():
                now = time.monotonic()
                if now - self.last_rssi_scan >= 15.0:
                    self.last_rssi_scan = now
                    try:
                        self.rssi_observations = await asyncio.to_thread(
                            scan_windows_rssi, self.settings.rssi_ssids
                        )
                    except Exception:
                        logger.exception("Falha no scan RSSI auxiliar")
                features, classification = self.pipeline.push(sample)
                room_state, transition = self.room_tracker.update(classification)
                if transition is not None:
                    self.last_event = self.store.log_event(
                        transition["kind"],
                        transition["from_state"],
                        transition["to_state"],
                        classification,
                        {
                            "sequence": sample.sequence,
                            "rssi": sample.rssi,
                            "channel": sample.channel,
                        },
                    )
                message = self.pipeline.build_message(
                    sample, features, classification, self.rssi_observations
                )
                message["room_state"] = room_state
                message["last_event"] = self.last_event
                self.store.log_frame(
                    sample,
                    features,
                    classification,
                    self.pipeline.presence_threshold,
                    room_state,
                )
                if now - self.last_learning_snapshot >= 300.0:
                    self.last_learning_snapshot = now
                    learning = self.pipeline.learning_status()
                    self.store.log_learning(
                        self.pipeline.presence_threshold,
                        self.pipeline.trusted_empty_samples,
                        self.pipeline.baseline_updates,
                        self.pipeline.baseline_scale,
                    )
                self.latest = message
                self.frames += 1
                await self.broadcast(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Loop de sensing encerrou inesperadamente")

    async def broadcast(self, message: dict[str, object]) -> None:
        stale: list[WebSocket] = []
        for client in tuple(self.clients):
            try:
                await client.send_json(message)
            except Exception:
                stale.append(client)
        for client in stale:
            self.clients.discard(client)

    def status(self) -> dict[str, object]:
        return {
            "ok": self.task is not None and not self.task.done(),
            "source": self.source.name,
            "frames": self.frames,
            "clients": len(self.clients),
            "uptime_seconds": round(time.time() - self.started_at, 1),
            "calibrated": self.pipeline.calibrated,
            "calibrating": self.pipeline.calibrating,
            "serial_port": self.settings.serial_port,
            "room_state": self.room_tracker.state,
            "last_event": self.last_event,
            "learning": self.pipeline.learning_status(),
            "storage": self.store.summary(24.0),
        }


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    runtime: Runtime | None = None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        nonlocal runtime
        runtime = Runtime(settings)
        await runtime.start()
        app.state.runtime = runtime
        yield
        await runtime.stop()

    app = FastAPI(title="G3x Wifi Scanner", version="0.2.0", lifespan=lifespan)

    @app.get("/api/health")
    @app.get("/health")
    async def health() -> dict[str, object]:
        if runtime is None:
            raise HTTPException(503, "Servidor inicializando")
        status = runtime.status()
        status["mode"] = status["source"]
        return status

    @app.get("/api/latest")
    async def latest() -> dict[str, object]:
        if runtime is None or runtime.latest is None:
            raise HTTPException(503, "Aguardando primeiro frame")
        return runtime.latest

    @app.get("/api/events")
    async def events(limit: int = 50) -> dict[str, object]:
        if runtime is None:
            raise HTTPException(503, "Servidor inicializando")
        return {"events": runtime.store.recent_events(limit)}

    @app.get("/api/history/summary")
    async def history_summary(hours: float = 24.0) -> dict[str, object]:
        if runtime is None:
            raise HTTPException(503, "Servidor inicializando")
        return runtime.store.summary(hours)

    @app.post("/api/calibrate")
    async def calibrate(seconds: float | None = None) -> dict[str, object]:
        if runtime is None:
            raise HTTPException(503, "Servidor inicializando")
        duration = seconds or settings.calibration_seconds
        count = max(20, int(duration * settings.sample_hz))
        runtime.pipeline.start_calibration(count, duration_seconds=duration)
        return {"ok": True, "samples": count, "seconds": duration}

    async def _websocket_endpoint(websocket: WebSocket) -> None:
        if runtime is None:
            await websocket.close(code=1013)
            return
        await websocket.accept()
        runtime.clients.add(websocket)
        try:
            if runtime.latest is not None:
                await websocket.send_json(runtime.latest)
            while True:
                # Receive optional keepalive/client command without blocking broadcasts.
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            runtime.clients.discard(websocket)

    @app.websocket("/ws")
    async def websocket_root(websocket: WebSocket) -> None:
        await _websocket_endpoint(websocket)

    @app.websocket("/ws/sensing")
    async def websocket_sensing(websocket: WebSocket) -> None:
        await _websocket_endpoint(websocket)

    ui_dir = Path(settings.ui_dir)
    if ui_dir.exists():
        assets = ui_dir / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/")
        async def index() -> FileResponse:
            return FileResponse(ui_dir / "index.html")

        @app.get("/{path:path}")
        async def ui_file(path: str) -> FileResponse:
            candidate = (ui_dir / path).resolve()
            if ui_dir.resolve() not in candidate.parents:
                raise HTTPException(404, "Arquivo fora da UI")
            if not candidate.is_file():
                # Um asset ausente precisa falhar alto: servir index.html quebra
                # o carregamento de módulos ES sem nenhum erro visível.
                if candidate.suffix:
                    raise HTTPException(404, f"Asset ausente: {path}")
                return FileResponse(ui_dir / "index.html")
            return FileResponse(candidate)

    return app
