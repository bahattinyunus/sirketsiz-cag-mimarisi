"""Tests for Cognitive Orchestration Layer: Context, DeepWorkShield, Dispatcher & Self-Healing."""

from __future__ import annotations

import time

from orchestration import (
    AgentDispatcher,
    AgentState,
    AgentTask,
    AgentWorker,
    ContextPacket,
    DeepWorkShield,
    EBPFEventParser,
    HealingPolicy,
    LocalHeuristicBackend,
    SelfHealingLoop,
    TaskPriority,
    TaskStatus,
    detect_local_hardware,
)


def test_context_packet_budget_trimming() -> None:
    ctx = ContextPacket(
        system_directive="Stay autonomous and verify invariants.",
        memory_chunks=[
            "old-chunk-1 " * 25,
            "old-chunk-2 " * 25,
            "recent-critical-chunk",
        ],
        max_tokens=60,
    )
    prompt = ctx.compile_prompt("Compile C++20 thread pool")
    assert "[DIRECTIVE]" in prompt
    assert "recent-critical-chunk" in prompt
    assert "old-chunk-1" not in prompt
    assert "[TASK]" in prompt


def test_deep_work_shield_filters_noise_but_passes_critical() -> None:
    shield = DeepWorkShield(enabled=True)
    dispatcher = AgentDispatcher(max_workers=2, shield=shield)
    dispatcher.register_worker(AgentWorker(worker_id="w1", domains={"general", "ebpf"}))

    try:
        noise = dispatcher.submit_and_wait(
            AgentTask(prompt="Sync standup", priority=TaskPriority.LOW, is_sync_noise=True)
        )
        assert noise.status == TaskStatus.DIVERTED
        assert len(shield.diverted_tasks) == 1

        crit = dispatcher.submit_and_wait(
            AgentTask(
                prompt="Fix OOM trap",
                domain="ebpf",
                priority=TaskPriority.CRITICAL,
                is_sync_noise=True,
            )
        )
        assert crit.status == TaskStatus.COMPLETED
        assert crit.result is not None
    finally:
        dispatcher.shutdown()


def test_domain_routing_and_priority_execution() -> None:
    dispatcher = AgentDispatcher(max_workers=2)
    dispatcher.register_worker(
        AgentWorker(worker_id="cuda-1", domains={"cuda"}, backend=LocalHeuristicBackend())
    )
    dispatcher.register_worker(
        AgentWorker(worker_id="sec-1", domains={"security"}, backend=LocalHeuristicBackend())
    )

    try:
        t_cuda = dispatcher.submit_and_wait(
            AgentTask(prompt="Optimize TensorRT", domain="cuda", priority=TaskPriority.HIGH)
        )
        t_sec = dispatcher.submit_and_wait(
            AgentTask(prompt="Audit eBPF probe", domain="security", priority=TaskPriority.HIGH)
        )
        assert t_cuda.assigned_worker == "cuda-1"
        assert t_sec.assigned_worker == "sec-1"
        assert t_cuda.status == TaskStatus.COMPLETED
        assert t_sec.status == TaskStatus.COMPLETED
    finally:
        dispatcher.shutdown()


def test_ebpf_parser_and_self_healing_recovery_and_quarantine() -> None:
    dispatcher = AgentDispatcher(max_workers=1)
    worker = AgentWorker(worker_id="edge-node-01", domains={"cuda"})
    dispatcher.register_worker(worker)

    healer = SelfHealingLoop(
        dispatcher,
        policy=HealingPolicy(heartbeat_timeout_sec=10.0, max_restarts=2, base_backoff_sec=0.005),
    )

    try:
        ev1 = EBPFEventParser.parse(
            '{"node_id":"edge-node-01","pid":1234,"signal":"SIGSEGV","detail":"cuda trap"}'
        )
        rec1 = healer.handle_event(ev1)
        assert rec1 is not None and rec1.action == "restarted"
        assert worker.state == AgentState.IDLE

        rec2 = healer.ingest_ebpf_line(
            "node_id=edge-node-01 pid=1235 source=ebpf_ringbuf signal=OOM_VICTIM detail=oom"
        )
        assert rec2 is not None and rec2.action == "restarted"
        assert worker.state == AgentState.IDLE

        # 3rd crash exceeds max_restarts=2 -> quarantined
        rec3 = healer.ingest_ebpf_line("node_id=edge-node-01 pid=1236 signal=SIGKILL")
        assert rec3 is not None and rec3.action == "quarantined"
        assert worker.state == AgentState.QUARANTINED
    finally:
        dispatcher.shutdown()


def test_worker_crash_triggers_dispatcher_self_healing() -> None:
    dispatcher = AgentDispatcher(max_workers=1)
    attempts = {"count": 0}

    def crash_once(_: AgentTask) -> None:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("Simulated GPU fault")

    worker = AgentWorker(worker_id="gpu-0", domains={"cuda"}, fault_injector=crash_once)
    dispatcher.register_worker(worker)
    healer = SelfHealingLoop(
        dispatcher, policy=HealingPolicy(max_restarts=3, base_backoff_sec=0.005)
    )

    try:
        t1 = dispatcher.submit_and_wait(AgentTask(prompt="First try", domain="cuda"))
        assert t1.status == TaskStatus.FAILED
        time.sleep(0.03)
        assert worker.state == AgentState.IDLE
        assert len(healer.history) == 1

        t2 = dispatcher.submit_and_wait(AgentTask(prompt="Second try", domain="cuda"))
        assert t2.status == TaskStatus.COMPLETED
    finally:
        dispatcher.shutdown()


def test_detect_local_hardware_returns_valid_telemetry() -> None:
    hw = detect_local_hardware()
    assert hw.cpu_cores >= 1
    assert hw.ram_gb > 0
    assert hw.device_class in {"nomad-laptop", "workstation-gpu", "jetson-edge"}
