from __future__ import annotations

import json
import logging
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from meetsage.core.settings import AppSettings
from meetsage.services.local_runtime import LocalMeetingRuntime


LOGGER = logging.getLogger(__name__)


class MeetSageWebServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], settings: AppSettings) -> None:
        self.settings = settings
        self.root_dir = settings.root_dir
        self.runtime = LocalMeetingRuntime(settings)
        handler = partial(MeetSageWebRequestHandler, directory=str(self.root_dir))
        super().__init__(server_address, handler)


class MeetSageWebRequestHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        LOGGER.info("%s - %s", self.address_string(), format % args)

    def log_error(self, format: str, *args: object) -> None:
        LOGGER.error("%s - %s", self.address_string(), format % args)

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Connection", "close")
        super().end_headers()

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/runtime/state":
                self._write_json(HTTPStatus.OK, self.server.runtime.snapshot())
                return

            if parsed.path == "/":
                self.send_response(HTTPStatus.TEMPORARY_REDIRECT)
                self.send_header("Location", "/frontend/")
                self.end_headers()
                return

            super().do_GET()
        except Exception as exc:  # pragma: no cover - defensive runtime guard
            LOGGER.exception("Unhandled GET error for path=%s", parsed.path)
            self._write_json_safely(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": f"{type(exc).__name__}: {exc}"},
            )

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()

            if parsed.path == "/api/runtime/start":
                try:
                    snapshot = self.server.runtime.start(
                        device=body.get("device"),
                        max_seconds=body.get("maxSeconds"),
                    )
                except Exception as exc:
                    LOGGER.exception("Runtime start failed")
                    self._write_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": f"{type(exc).__name__}: {exc}"},
                    )
                    return

                self._write_json(HTTPStatus.OK, snapshot)
                return

            if parsed.path == "/api/runtime/stop":
                try:
                    snapshot = self.server.runtime.stop()
                except Exception as exc:
                    LOGGER.exception("Runtime stop failed")
                    self._write_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"{type(exc).__name__}: {exc}"},
                    )
                    return

                self._write_json(HTTPStatus.OK, snapshot)
                return

            self._write_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})
        except Exception as exc:  # pragma: no cover - defensive runtime guard
            LOGGER.exception("Unhandled POST error for path=%s", parsed.path)
            self._write_json_safely(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": f"{type(exc).__name__}: {exc}"},
            )

    def _read_json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        if content_length <= 0:
            return {}
        raw = self.rfile.read(content_length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _write_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _write_json_safely(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        try:
            self._write_json(status, payload)
        except (BrokenPipeError, ConnectionResetError):
            LOGGER.warning("Client disconnected before JSON response was written")


def serve_web_app(settings: AppSettings, host: str, port: int) -> None:
    server = MeetSageWebServer((host, port), settings)
    print(f"MeetSage web app running at http://{host}:{port}/frontend/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
