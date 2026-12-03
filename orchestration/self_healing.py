"""eBPF-compatible kernel telemetry parser and autonomous Self-Healing Loop."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from orchestration.dispatcher import AgentDispatcher, AgentWorker
from orchestration.models import AgentState, HealthEvent


@dataclass(frozen=True)
class HealingPolicy:
    """Self-healing thresholds and exponential backoff configuration."""

    heartbeat_timeout_sec: float = 5.0
    max_restarts: int = 3
    base_backoff_sec: float = 0.05
    backoff_multiplier: float = 2.0


@dataclass(frozen=True)
class HealingRecord:
    """Audit entry for every autonomous recovery or quarantine decision."""

    node_id: str
    action: str  # "restarted" | "quarantined"
    attempt: int
    reason: str
    timestamp: float = field(default_factory=time.time)


class EBPFEventParser:
    """Parses telemetry lines emitted by the Linux eBPF watchdog (JSON or key=value)."""

    @staticmethod
    def parse(raw_line: str) -> HealthEvent:
        line = raw_line.strip()
        if not line:
            raise ValueError("Empty eBPF event line.")

        if line.startswith("{"):
            data = json.loads(line)
            return HealthEvent(
                node_id=str(data["node_id"]),
                pid=int(data.get("pid", 0)),
                source=str(data.get("source", "ebpf_ringbuf")),
                severity=str(data.get("severity", "critical")),
                signal=str(data.get("signal", "PROCESS_EXIT")),
                detail=str(data.get("detail", "")),
                timestamp=float(data.get("timestamp", time.time())),
            )

        fields: dict[str, str] = {}
        for token in line.split():
            if "=" in token:
                k, v = token.split("=", 1)
                fields[k.strip()] = v.strip()

        if "node_id" not in fields:
            raise ValueError(f"Missing node_id in eBPF telemetry: {line!r}")

        return HealthEvent(
            node_id=fields["node_id"],
            pid=int(fields.get("pid", "0")),
            source=fields.get("source", "ebpf_ringbuf"),
            severity=fields.get("severity", "critical"),
            signal=fields.get("signal", "PROCESS_EXIT"),
            detail=fields.get("detail", ""),
        )


class SelfHealingLoop:
    """Autonomous watchdog that detects crashed/stalled agent nodes and restarts them."""

    def __init__(
        self,
        dispatcher: AgentDispatcher,
        policy: HealingPolicy | None = None,
        restart_hook: Callable[[AgentWorker], None] | None = None,
    ) -> None:
        self.dispatcher = dispatcher
        self.policy = policy or HealingPolicy()
        self.restart_hook = restart_hook
        self.restart_counts: dict[str, int] = {}
        self.history: list[HealingRecord] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self.dispatcher.subscribe_health(self.handle_event)

    def handle_event(self, event: HealthEvent) -> HealingRecord | None:
        """React deterministically to a fault HealthEvent (eBPF or dispatcher trap)."""
        worker = self.dispatcher.get_worker(event.node_id)
        if worker is None:
            return None

        with self._lock:
            attempts = self.restart_counts.get(worker.worker_id, 0) + 1
            if attempts > self.policy.max_restarts:
                worker.state = AgentState.QUARANTINED
                record = HealingRecord(
                    node_id=worker.worker_id,
                    action="quarantined",
                    attempt=attempts - 1,
                    reason=f"Exceeded max_restarts={self.policy.max_restarts} ({event.signal})",
                )
                self.history.append(record)
                return record

            worker.state = AgentState.RECOVERING
            delay = self.policy.base_backoff_sec * (
                self.policy.backoff_multiplier ** (attempts - 1)
            )
            if delay > 0:
                time.sleep(min(delay, 0.5))

            if self.restart_hook is not None:
                self.restart_hook(worker)
            else:
                # Clear transient fault_injector if present and restore worker
                worker.fault_injector = None
            worker.restart()

            self.restart_counts[worker.worker_id] = attempts
            record = HealingRecord(
                node_id=worker.worker_id,
                action="restarted",
                attempt=attempts,
                reason=f"{event.source}:{event.signal} ({event.detail})",
            )
            self.history.append(record)
            return record

    def ingest_ebpf_line(self, raw_line: str) -> HealingRecord | None:
        """Parse an eBPF kernel telemetry line and trigger recovery if needed."""
        event = EBPFEventParser.parse(raw_line)
        return self.handle_event(event)

    def check_heartbeats(self, now: float | None = None) -> list[HealingRecord]:
        """Scan registered workers for stale heartbeats and recover degraded ones."""
        current = float(now if now is not None else time.time())
        records: list[HealingRecord] = []
        for worker in self.dispatcher.list_workers():
            if worker.state == AgentState.QUARANTINED:
                continue
            stalled = (
                worker.state == AgentState.DEGRADED
                or (current - worker.last_heartbeat) > self.policy.heartbeat_timeout_sec
            )
            if stalled:
                rec = self.handle_event(
                    HealthEvent(
                        node_id=worker.worker_id,
                        pid=worker.pid,
                        source="heartbeat_watchdog",
                        severity="warning",
                        signal="HEARTBEAT_TIMEOUT",
                        detail=f"state={worker.state.value}",
                    )
                )
                if rec is not None:
                    records.append(rec)
        return records

    def start(self, poll_interval_sec: float = 0.25) -> None:
        """Start background watchdog polling thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.is_set():
                self.check_heartbeats()
                self._stop_event.wait(poll_interval_sec)

        self._thread = threading.Thread(target=_loop, daemon=True, name="self-healing-loop")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
