from __future__ import annotations

import logging
import webbrowser
from threading import Timer

import uvicorn

from .config import parse_args
from .server import create_app


def main() -> None:
    settings = parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = create_app(settings)
    if settings.host in ("127.0.0.1", "localhost"):
        Timer(1.2, lambda: webbrowser.open(f"http://{settings.host}:{settings.port}")).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
