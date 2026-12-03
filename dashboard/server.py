"""Zero-dependency HTTP/JSON Command Center server using Python stdlib ThreadingHTTPServer."""

from __future__ import annotations

import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from dashboard.state import MissionControlState

INDEX_HTML_PATH = Path(__file__).resolve().parent / "index.html"


class DashboardServer:
    """Lightweight web UI and REST API for Sovereign Node monitoring & interaction."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        state: MissionControlState | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.state = state or MissionControlState()
        self._owns_state = state is None
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        state = self.state

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_json(self, status: int, data: Any) -> None:
                body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json_body(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0:
                    return {}
                raw = self.rfile.read(length).decode("utf-8")
                return json.loads(raw)

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/" or self.path == "/index.html":
                    html = INDEX_HTML_PATH.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                elif self.path == "/api/overview":
                    self._send_json(HTTPStatus.OK, state.get_overview())
                elif self.path == "/api/trust":
                    self._send_json(HTTPStatus.OK, state.get_trust_graph())
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

            def do_POST(self) -> None:  # noqa: N802
                try:
                    payload = self._read_json_body()
                    if self.path == "/api/shield":
                        enabled = bool(payload.get("enabled", True))
                        self._send_json(HTTPStatus.OK, state.toggle_shield(enabled))
                    elif self.path == "/api/dispatch":
                        res = state.dispatch_task(
                            prompt=str(payload.get("prompt", "Verify Edge telemetry")),
                            domain=str(payload.get("domain", "general")),
                            priority=str(payload.get("priority", "NORMAL")),
                            is_sync_noise=bool(payload.get("is_sync_noise", False)),
                        )
                        self._send_json(HTTPStatus.OK, res)
                    elif self.path == "/api/fault":
                        res = state.inject_fault(
                            worker_id=str(payload.get("worker_id", "cuda-edge-01")),
                            signal=str(payload.get("signal", "CUDA_TRAP")),
                        )
                        self._send_json(HTTPStatus.OK, res)
                    elif self.path == "/api/tribe/simulate":
                        res = state.simulate_tribe(
                            include_defector=bool(payload.get("include_defector", True))
                        )
                        self._send_json(HTTPStatus.OK, res)
                    else:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                except KeyError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        return _Handler

    def start_background(self) -> int:
        if self._httpd is not None:
            return self.port
        self._httpd = ThreadingHTTPServer((self.host, self.port), self._make_handler())
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            daemon=True,
            name="sovereign-dashboard",
        )
        self._thread.start()
        return self.port

    def serve_forever(self) -> None:
        self._httpd = ThreadingHTTPServer((self.host, self.port), self._make_handler())
        self.port = int(self._httpd.server_address[1])
        try:
            self._httpd.serve_forever()
        finally:
            self.stop()

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._owns_state:
            self.state.shutdown()
