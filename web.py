# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Render Free Web Service va UptimeRobot uchun Flask keep-alive HTTP server."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import logging
import threading
import time
from typing import Callable

from flask import Flask, jsonify
from werkzeug.serving import make_server

log = logging.getLogger("mafiabot.web")
_START_TIME = time.time()


def create_flask_app(status_provider: Callable[[], dict] | None = None) -> Flask:
    app = Flask("mafia_uzs_keepalive")

    # Render loglarini ortiqcha HTTP GET/HEAD yozuvlari bilan to'ldirmaslik uchun
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    @app.route("/", methods=["GET", "HEAD"])
    @app.route("/health", methods=["GET", "HEAD"])
    @app.route("/ping", methods=["GET", "HEAD"])
    def health():
        payload = {
            "status": "ok",
            "bot": "@Mafia_uzsBot",
            "creator": "Abdurazokov",
            "uptime_sec": int(time.time() - _START_TIME),
        }
        if status_provider:
            try:
                payload.update(status_provider())
            except Exception:
                pass
        return jsonify(payload), 200

    return app


class KeepAliveServer:
    """Flask serverni asosiy asyncio sikliga xalaqit bermay background thread'da ishlatadi."""

    def __init__(self, host: str = "0.0.0.0", port: int = 10000, status_provider: Callable[[], dict] | None = None):
        self.host = host
        self.port = port
        self.app = create_flask_app(status_provider)
        self._server = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._server = make_server(self.host, self.port, self.app, threaded=True)
        self._thread = threading.Thread(target=self._server.serve_forever, name="flask-keepalive", daemon=True)
        self._thread.start()
        log.info("Flask keep-alive server ishga tushdi: http://%s:%s", self.host, self.port)

    def stop(self) -> None:
        if self._server:
            try:
                self._server.shutdown()
            except Exception:
                pass
            self._server = None

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
