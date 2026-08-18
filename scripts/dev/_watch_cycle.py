"""Watch for departure then arrival during Guilherme's leave/return test."""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime


BASE = "http://127.0.0.1:8765"


def get(path: str):
    with urllib.request.urlopen(BASE + path, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def stamp() -> str:
    return datetime.now().strftime("%H:%M:%S")


def main() -> None:
    health = get("/health")
    events = get("/api/events?limit=1")["events"]
    known_id = events[0]["id"] if events else 0
    print(
        f"{stamp()} START room={health['room_state']} "
        f"threshold={health['learning']['presence_threshold']} known_event={known_id}",
        flush=True,
    )

    saw_departure = False
    deadline = time.time() + 30 * 60
    while time.time() < deadline:
        try:
            health = get("/health")
            latest = get("/api/latest")
            fresh = [
                item
                for item in get("/api/events?limit=10")["events"]
                if item["id"] > known_id
            ]
            for item in reversed(fresh):
                known_id = max(known_id, item["id"])
                print(
                    f"{stamp()} EVENT {item['kind']} "
                    f"{item['from_state']}->{item['to_state']} "
                    f"score={item['anomaly_score']:.3f}",
                    flush=True,
                )
                if item["kind"] == "departure":
                    saw_departure = True
                if item["kind"] == "arrival" and saw_departure:
                    print(f"{stamp()} CYCLE_OK departure+arrival", flush=True)
                    return
            c = latest["classification"]
            print(
                f"{stamp()} room={health['room_state']} "
                f"pred={c['state']} score={c['anomaly_score']:.3f} "
                f"bd={latest['features']['baseline_distance']:.2f} "
                f"me={latest['features']['motion_energy']:.2f} "
                f"rssi={latest['features']['rssi']:.1f}",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"{stamp()} ERROR {exc}", flush=True)
        time.sleep(5)

    print(f"{stamp()} TIMEOUT saw_departure={saw_departure}", flush=True)


if __name__ == "__main__":
    main()
