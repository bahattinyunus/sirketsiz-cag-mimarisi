"""Priority Agent Dispatcher & Deep Work Isolation Shield."""

from __future__ import annotations

import os
import queue
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from orchestration.edge_bridge import EdgeLLMBackend, LocalHeuristicBackend
from orchestration.models import AgentState, AgentTask, HealthEvent, TaskPriority, TaskStatus


class DeepWorkShield:
    """Filters synchronization noise and low-priority chatter during Deep Work."""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self._lock = threading.Lock()
        self.diverted_tasks: list[AgentTask] = []

    def activate(self) -> None:
        self.enabled = True

    def deactivate(self) -> None:
        self.enabled = False

    def should_divert(self, task: AgentTask) -> bool:
        if not self.enabled:
            return False
        if task.priority == TaskPriority.CRITICAL:
            return False
        return task.is_sync_noise or task.priority >= TaskPriority.LOW

    def divert(self, task: AgentTask) -> None:
        task.status = TaskStatus.DIVERTED
        with self._lock:
            self.diverted_tasks.append(task)

    def drain_diverted(self) -> list[AgentTask]:
        with self._lock:
            items = list(self.diverted_tasks)
            self.diverted_tasks.clear()
            return items


@dataclass
class AgentWorker:
    """Autonomous worker node managed inside the Architect's local thread pool."""

    worker_id: str
    domains: set[str] = field(default_factory=lambda: {"general"})
    backend: EdgeLLMBackend = field(default_factory=LocalHeuristicBackend)
    state: AgentState = AgentState.IDLE
    last_heartbeat: float = field(default_factory=time.time)
    completed_tasks: int = 0
    failed_tasks: int = 0
    pid: int = field(default_factory=os.getpid)
    fault_injector: Callable[[AgentTask], None] | None = None

    def supports_domain(self, domain: str) -> bool:
        return domain in self.domains or "general" in self.domains

    def is_healthy(self) -> bool:
        return self.state in (AgentState.IDLE, AgentState.BUSY)

    def restart(self) -> None:
        self.state = AgentState.IDLE
        self.last_heartbeat = time.time()


class AgentDispatcher:
    """Thread-pool style Cognitive Orchestrator with priority queue & Deep Work Shield."""

    def __init__(
        self,
        max_workers: int = 4,
        shield: DeepWorkShield | None = None,
    ) -> None:
        self.shield = shield or DeepWorkShield(enabled=False)
        self._workers: dict[str, AgentWorker] = {}
        self._workers_lock = threading.Lock()
        self._pending_pq: queue.PriorityQueue[tuple[int, float, AgentTask, Future[AgentTask]]] = (
            queue.PriorityQueue()
        )
        self._futures: list[Future[AgentTask]] = []
        self._health_listeners: list[Callable[[HealthEvent], None]] = []
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="sovereign")
        self._stop_event = threading.Event()
        self._scheduler_thread = threading.Thread(
            target=self._dispatch_loop, daemon=True, name="sovereign-scheduler"
        )
        self._scheduler_thread.start()

    def register_worker(self, worker: AgentWorker) -> None:
        with self._workers_lock:
            self._workers[worker.worker_id] = worker

    def get_worker(self, worker_id: str) -> AgentWorker | None:
        with self._workers_lock:
            return self._workers.get(worker_id)

    def list_workers(self) -> list[AgentWorker]:
        with self._workers_lock:
            return list(self._workers.values())

    def subscribe_health(self, callback: Callable[[HealthEvent], None]) -> None:
        self._health_listeners.append(callback)

    def _emit_health(self, event: HealthEvent) -> None:
        for listener in self._health_listeners:
            try:
                listener(event)
            except Exception:
                pass

    def _select_worker(self, domain: str) -> AgentWorker | None:
        with self._workers_lock:
            healthy = [w for w in self._workers.values() if w.is_healthy()]
            if not healthy:
                return None
            # Prefer exact domain match and idle state
            exact_idle = [
                w for w in healthy if domain in w.domains and w.state == AgentState.IDLE
            ]
            if exact_idle:
                return exact_idle[0]
            exact_any = [w for w in healthy if domain in w.domains]
            if exact_any:
                return exact_any[0]
            general_idle = [
                w for w in healthy if "general" in w.domains and w.state == AgentState.IDLE
            ]
            if general_idle:
                return general_idle[0]
            fallback = [w for w in healthy if w.supports_domain(domain)]
            return fallback[0] if fallback else healthy[0]

    def submit(self, task: AgentTask) -> Future[AgentTask]:
        """Submit a task to the priority dispatcher (respects DeepWorkShield)."""
        fut: Future[AgentTask] = Future()
        if self.shield.should_divert(task):
            self.shield.divert(task)
            fut.set_result(task)
            return fut

        self._futures.append(fut)
        self._pending_pq.put((int(task.priority), task.created_at, task, fut))
        return fut

    def submit_and_wait(self, task: AgentTask, timeout: float = 10.0) -> AgentTask:
        return self.submit(task).result(timeout=timeout)

    def _dispatch_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                _, _, task, fut = self._pending_pq.get(timeout=0.05)
            except queue.Empty:
                continue

            if fut.cancelled():
                continue

            worker = self._select_worker(task.domain)
            if worker is None:
                # Re-queue briefly if all workers are currently recovering/quarantined
                if not any(w.state != AgentState.QUARANTINED for w in self.list_workers()):
                    task.status = TaskStatus.FAILED
                    task.error = "No healthy or recoverable workers available."
                    fut.set_result(task)
                else:
                    time.sleep(0.02)
                    self._pending_pq.put((int(task.priority), task.created_at, task, fut))
                continue

            self._executor.submit(self._execute_task, worker, task, fut)

    def _execute_task(
        self, worker: AgentWorker, task: AgentTask, fut: Future[AgentTask]
    ) -> None:
        worker.state = AgentState.BUSY
        worker.last_heartbeat = time.time()
        task.status = TaskStatus.RUNNING
        task.assigned_worker = worker.worker_id
        task.started_at = time.time()

        try:
            if worker.fault_injector is not None:
                worker.fault_injector(task)

            compiled = (
                task.context.compile_prompt(task.prompt)
                if task.context is not None
                else task.prompt
            )
            response = worker.backend.generate(compiled, domain=task.domain)
            task.result = response.content
            task.status = TaskStatus.COMPLETED
            task.completed_at = time.time()
            worker.completed_tasks += 1
            worker.state = AgentState.IDLE
            worker.last_heartbeat = time.time()
            fut.set_result(task)
        except Exception as exc:
            task.status = TaskStatus.FAILED
            task.error = str(exc)
            task.completed_at = time.time()
            worker.failed_tasks += 1
            worker.state = AgentState.DEGRADED
            worker.last_heartbeat = time.time()
            self._emit_health(
                HealthEvent(
                    node_id=worker.worker_id,
                    pid=worker.pid,
                    source="dispatcher",
                    severity="critical",
                    signal="WORKER_CRASH",
                    detail=str(exc),
                )
            )
            fut.set_result(task)

    def wait_all(self, timeout: float = 10.0) -> list[AgentTask]:
        results: list[AgentTask] = []
        for fut in list(self._futures):
            results.append(fut.result(timeout=timeout))
        return results

    def metrics(self) -> dict[str, int]:
        workers = self.list_workers()
        return {
            "total_workers": len(workers),
            "healthy_workers": sum(1 for w in workers if w.is_healthy()),
            "quarantined_workers": sum(
                1 for w in workers if w.state == AgentState.QUARANTINED
            ),
            "completed_tasks": sum(w.completed_tasks for w in workers),
            "failed_tasks": sum(w.failed_tasks for w in workers),
            "diverted_tasks": len(self.shield.diverted_tasks),
        }

    def shutdown(self, wait: bool = True) -> None:
        self._stop_event.set()
        if self._scheduler_thread.is_alive():
            self._scheduler_thread.join(timeout=1.0)
        self._executor.shutdown(wait=wait)
