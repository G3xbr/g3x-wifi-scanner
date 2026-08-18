from __future__ import annotations

import asyncio
import json
import logging
import math
import platform
import random
import re
import subprocess
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

import numpy as np

from .models import CsiSample

logger = logging.getLogger(__name__)


class SampleSource(ABC):
    name = "unknown"

    @abstractmethod
    async def samples(self) -> AsyncIterator[CsiSample]:
        raise NotImplementedError

    async def close(self) -> None:
        return None


class SimulatedSource(SampleSource):
    """Deterministic room simulation used by tests and UI development."""

    name = "simulated"

    def __init__(self, sample_hz: float = 10.0, seed: int = 42) -> None:
        self.interval = 1.0 / sample_hz
        self.rng = random.Random(seed)
        self.sequence = 0
        self.started = time.monotonic()

    async def samples(self) -> AsyncIterator[CsiSample]:
        while True:
            elapsed = time.monotonic() - self.started
            # 12 s quiet, 14 s moving, 10 s stationary presence.
            phase = elapsed % 36.0
            moving = 12.0 <= phase < 26.0
            present = moving or phase >= 26.0
            base = np.linspace(28.0, 42.0, 32)
            breathing = math.sin(elapsed * 2 * math.pi * 0.25) * (0.8 if present else 0.05)
            motion = math.sin(elapsed * 5.3) * (4.0 if moving else 0.2)
            noise = np.array([self.rng.gauss(0, 0.35) for _ in range(32)])
            amplitudes = base + breathing + motion + noise
            rssi = -43.0 + (self.rng.gauss(0, 1.8) if moving else self.rng.gauss(0, 0.25))
            self.sequence += 1
            yield CsiSample(
                amplitudes=amplitudes.astype(np.float32),
                rssi=rssi,
                channel=6,
                source=self.name,
                sequence=self.sequence,
            )
            await asyncio.sleep(self.interval)


def parse_serial_line(line: str) -> CsiSample | None:
    line = line.strip()
    if not line:
        return None
    if line.startswith("CSI:"):
        line = line[4:].strip()
    elif not line.startswith("{"):
        return None
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return None
    if payload.get("type", "csi") not in ("csi", "csi_frame"):
        return None
    raw = payload.get("amplitude", payload.get("bins", []))
    if not isinstance(raw, list) or len(raw) < 4:
        return None
    amplitudes = np.asarray(raw, dtype=np.float32)
    if not np.isfinite(amplitudes).all():
        return None
    return CsiSample(
        amplitudes=amplitudes,
        rssi=float(payload.get("rssi", -100)),
        channel=int(payload.get("channel", 0)),
        noise_floor=float(payload.get("noise_floor", -95)),
        timestamp=float(payload.get("timestamp", time.time())),
        source="esp32",
        sequence=int(payload.get("seq", payload.get("sequence", 0))),
    )


class SerialSource(SampleSource):
    name = "esp32"

    def __init__(self, port: str, baud: int = 115200) -> None:
        self.port = port
        self.baud = baud
        self.serial = None

    def _open(self) -> None:
        import serial

        self.serial = serial.Serial(self.port, self.baud, timeout=0.5)
        logger.info("ESP32 serial aberta em %s @ %d", self.port, self.baud)

    async def samples(self) -> AsyncIterator[CsiSample]:
        if self.serial is None:
            await asyncio.to_thread(self._open)
        while True:
            assert self.serial is not None
            raw = await asyncio.to_thread(self.serial.readline)
            if not raw:
                await asyncio.sleep(0.01)
                continue
            sample = parse_serial_line(raw.decode("utf-8", errors="replace"))
            if sample is not None:
                yield sample

    async def close(self) -> None:
        if self.serial is not None:
            await asyncio.to_thread(self.serial.close)
            self.serial = None


class AutoFallbackSource(SampleSource):
    """Try real serial CSI first, then keep the product usable with simulation."""

    name = "auto"

    def __init__(self, serial_source: SerialSource, sample_hz: float, timeout: float = 6.0) -> None:
        self.serial_source = serial_source
        self.simulated_source = SimulatedSource(sample_hz)
        self.timeout = timeout
        self.active: SampleSource = serial_source

    async def samples(self) -> AsyncIterator[CsiSample]:
        iterator = self.serial_source.samples().__aiter__()
        try:
            first = await asyncio.wait_for(iterator.__anext__(), timeout=self.timeout)
            self.name = self.serial_source.name
            yield first
            async for sample in iterator:
                yield sample
        except (TimeoutError, StopAsyncIteration, OSError):
            logger.warning(
                "Sem frames CSI em %.1fs; modo automático migrou para simulador", self.timeout
            )
            await self.serial_source.close()
            self.active = self.simulated_source
            self.name = self.simulated_source.name
            async for sample in self.simulated_source.samples():
                yield sample

    async def close(self) -> None:
        await self.active.close()


def serial_available(port: str) -> bool:
    try:
        import serial

        handle = serial.Serial(port, 115200, timeout=0.1)
        handle.close()
        return True
    except Exception:
        return False


def build_source(preferred: str, port: str, baud: int, sample_hz: float) -> SampleSource:
    if preferred == "simulated":
        return SimulatedSource(sample_hz)
    if preferred in ("auto", "serial") and serial_available(port):
        serial_source = SerialSource(port, baud)
        if preferred == "auto":
            return AutoFallbackSource(serial_source, sample_hz)
        return serial_source
    if preferred == "serial":
        raise RuntimeError(f"Porta serial {port} indisponível")
    logger.warning("ESP32 indisponível em %s; usando simulador", port)
    return SimulatedSource(sample_hz)


def parse_netsh_text(
    text: str, ssids: tuple[str, ...]
) -> dict[str, list[dict[str, object]]]:
    """Parse localized ``netsh wlan`` text without confusing channel utilization."""

    current_ssid = ""
    observations: dict[str, list[dict[str, object]]] = {}
    current: dict[str, object] | None = None
    wanted = {item.casefold() for item in ssids}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        match = re.match(r"SSID\s+\d+\s*:\s*(.*)", line, re.IGNORECASE)
        if match:
            current_ssid = match.group(1).strip()
            current = None
            continue
        match = re.match(r"BSSID\s+\d+\s*:\s*([0-9a-f:]{17})", line, re.IGNORECASE)
        if match:
            current = {"bssid": match.group(1).lower()}
            if not wanted or current_ssid.casefold() in wanted:
                observations.setdefault(current_ssid, []).append(current)
            continue
        if current is None:
            continue
        match = re.search(r"(?:Sinal|Signal)\s*:\s*(\d+)%", line, re.IGNORECASE)
        if match:
            current["signal_percent"] = int(match.group(1))
        match = re.match(r"(?:Canal|Channel)\s*:\s*(\d+)", line, re.IGNORECASE)
        if match:
            current["channel"] = int(match.group(1))
        match = re.match(r"(?:Banda|Band)\s*:\s*(.+)", line, re.IGNORECASE)
        if match:
            current["band"] = match.group(1).strip()
    return observations


def scan_windows_rssi(ssids: tuple[str, ...]) -> dict[str, list[dict[str, object]]]:
    """Read Windows WiFi scans into per-SSID BSSID observations."""

    if platform.system() != "Windows":
        return {}
    result = subprocess.run(
        ["netsh", "wlan", "show", "networks", "mode=bssid"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=12,
        check=False,
    )
    return parse_netsh_text(result.stdout, ssids)
