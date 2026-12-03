"""HTTP integration tests for the Zero-Dependency Web Command Center Dashboard."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from dashboard import DashboardServer


def _http_json(url: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def test_dashboard_server_endpoints_end_to_end() -> None:
    server = DashboardServer(host="127.0.0.1", port=0)
    port = server.start_background()
    base = f"http://127.0.0.1:{port}"

    try:
        # 1. HTML SPA page
        with urllib.request.urlopen(f"{base}/", timeout=5.0) as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "SOVEREIGN COMMAND CENTER" in html

        # 2. Overview & Trust Graph
        st, ov = _http_json(f"{base}/api/overview")
        assert st == 200
        assert ov["ledger_valid"] is True
        assert len(ov["workers"]) == 3

        st, tr = _http_json(f"{base}/api/trust")
        assert st == 200
        assert any(n["is_ostracized"] for n in tr["nodes"])

        # 3. Deep Work Shield diversion + task dispatch
        st, shield = _http_json(f"{base}/api/shield", {"enabled": True})
        assert st == 200 and shield["deep_work_enabled"] is True

        st, diverted = _http_json(
            f"{base}/api/dispatch",
            {"prompt": "HR meeting", "domain": "general", "priority": "LOW", "is_sync_noise": True},
        )
        assert st == 200 and diverted["status"] == "diverted"

        st, ok_task = _http_json(
            f"{base}/api/dispatch",
            {"prompt": "Compile CUDA graph", "domain": "cuda", "priority": "CRITICAL", "is_sync_noise": False},
        )
        assert st == 200 and ok_task["status"] == "completed"

        # 4. eBPF fault injection + Self-Healing recovery
        st, heal = _http_json(
            f"{base}/api/fault",
            {"worker_id": "cuda-edge-01", "signal": "CUDA_ILLEGAL_ADDRESS"},
        )
        assert st == 200 and heal["action"] == "restarted"

        # 5. Pop-Up Tribe slashing simulation
        st, sim = _http_json(f"{base}/api/tribe/simulate", {"include_defector": True})
        assert st == 200
        assert sim["total_slashed_stakes"] == 2000
        assert sim["conservation_verified"] is True
    finally:
        server.stop()
