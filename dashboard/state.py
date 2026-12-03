"""Thread-safe Mission Control state for the Sovereign Command Center Web UI."""

from __future__ import annotations

import threading
import time
from dataclasses import asdict
from typing import Any

from orchestration import (
    AgentDispatcher,
    AgentTask,
    AgentWorker,
    ContextPacket,
    DeepWorkShield,
    HealingPolicy,
    LocalHeuristicBackend,
    SelfHealingLoop,
    TaskPriority,
    detect_local_hardware,
)
from swarm_protocols import PopUpTribe
from trust_graph import (
    AttestationLedger,
    SovereignIdentity,
    TrustGraph,
    compute_nash_deterrent_stake,
    create_attestation,
    mine_work_proof,
)


class MissionControlState:
    """In-memory live orchestrator, TrustGraph, and Pop-Up Tribe simulator state."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.identity = SovereignIdentity.generate("mimar-command-center")
        self.hardware = detect_local_hardware()

        self.ledger = AttestationLedger()
        self._roles: dict[str, SovereignIdentity] = {
            "architect": self.identity,
            "jetson-berlin": SovereignIdentity.generate("jetson-berlin"),
            "ebpf-tokyo": SovereignIdentity.generate("ebpf-tokyo"),
            "freerider": SovereignIdentity.generate("parazit-node"),
            "sybil-alpha": SovereignIdentity.generate("sybil-alpha"),
            "sybil-beta": SovereignIdentity.generate("sybil-beta"),
        }
        self._seed_ledger()
        self.trust_graph = TrustGraph(self.ledger)

        self.shield = DeepWorkShield(enabled=True)
        self.dispatcher = AgentDispatcher(max_workers=3, shield=self.shield)
        self.healer = SelfHealingLoop(
            self.dispatcher,
            policy=HealingPolicy(heartbeat_timeout_sec=10.0, max_restarts=5, base_backoff_sec=0.005),
        )
        self.dispatcher.register_worker(
            AgentWorker(
                worker_id="cuda-edge-01",
                domains={"cuda", "ai"},
                backend=LocalHeuristicBackend("jetson-orin-llama3"),
            )
        )
        self.dispatcher.register_worker(
            AgentWorker(
                worker_id="ebpf-sec-01",
                domains={"ebpf", "security"},
                backend=LocalHeuristicBackend("ebpf-sec-llm"),
            )
        )
        self.dispatcher.register_worker(
            AgentWorker(
                worker_id="arch-core-01",
                domains={"general", "architecture"},
                backend=LocalHeuristicBackend("sovereign-arch-v1"),
            )
        )
        self.task_history: list[dict[str, Any]] = []
        self.last_tribe_simulation: dict[str, Any] | None = None

    def _seed_ledger(self) -> None:
        r = self._roles
        self.ledger.add_work_proof(
            mine_work_proof(r["architect"], "git_commit", "git:c573d6d", "Core Sovereign Mesh", 3.5, 2)
        )
        self.ledger.add_work_proof(
            mine_work_proof(r["jetson-berlin"], "tribe_delivery", "edge:orin", "TensorRT Pipeline", 3.0, 2)
        )
        self.ledger.add_work_proof(
            mine_work_proof(r["ebpf-tokyo"], "security_audit", "ebpf:ringbuf", "OOM Watchdog", 3.2, 2)
        )
        self.ledger.add_attestation(
            create_attestation(r["architect"], "t-0", r["jetson-berlin"].node_id, 0.96, 1.0)
        )
        self.ledger.add_attestation(
            create_attestation(r["jetson-berlin"], "t-0", r["architect"].node_id, 0.97, 1.0)
        )
        self.ledger.add_attestation(
            create_attestation(r["architect"], "t-0", r["ebpf-tokyo"].node_id, 0.94, 0.98)
        )
        self.ledger.add_attestation(
            create_attestation(r["ebpf-tokyo"], "t-0", r["architect"].node_id, 0.95, 1.0)
        )
        self.ledger.add_attestation(
            create_attestation(r["architect"], "t-1", r["freerider"].node_id, -0.95, 0.05)
        )
        self.ledger.add_attestation(
            create_attestation(r["jetson-berlin"], "t-1", r["freerider"].node_id, -0.90, 0.08)
        )
        self.ledger.add_attestation(
            create_attestation(r["sybil-alpha"], "t-ghost", r["sybil-beta"].node_id, 1.0, 1.0)
        )
        self.ledger.add_attestation(
            create_attestation(r["sybil-beta"], "t-ghost", r["sybil-alpha"].node_id, 1.0, 1.0)
        )

    def get_overview(self) -> dict[str, Any]:
        with self._lock:
            workers = [
                {
                    "worker_id": w.worker_id,
                    "domains": sorted(w.domains),
                    "state": w.state.value,
                    "completed_tasks": w.completed_tasks,
                    "failed_tasks": w.failed_tasks,
                }
                for w in self.dispatcher.list_workers()
            ]
            healing_history = [asdict(h) for h in self.healer.history[-10:]]
            return {
                "node_id": self.identity.node_id,
                "alias": self.identity.alias,
                "hardware": asdict(self.hardware),
                "deep_work_enabled": self.shield.enabled,
                "ledger_valid": self.ledger.verify_chain(),
                "ledger_entries": len(self.ledger.entries),
                "metrics": self.dispatcher.metrics(),
                "workers": workers,
                "task_history": list(self.task_history[-10:]),
                "healing_history": healing_history,
                "last_tribe_simulation": self.last_tribe_simulation,
            }

    def get_trust_graph(self) -> dict[str, Any]:
        with self._lock:
            reports = self.trust_graph.evaluate_all()
            id_to_role = {ident.node_id: role for role, ident in self._roles.items()}
            nodes = []
            for nid, rep in reports.items():
                nodes.append(
                    {
                        "node_id": nid,
                        "role": id_to_role.get(nid, nid[-8:]),
                        "final_score": rep.final_score,
                        "pow_score": rep.pow_score,
                        "eigentrust_score": rep.eigentrust_score,
                        "tier": rep.tier,
                        "is_ostracized": rep.is_ostracized,
                        "flags": rep.flags,
                    }
                )
            edges = [
                {
                    "issuer": att.issuer_id,
                    "subject": att.subject_id,
                    "score": att.score,
                    "tribe_id": att.tribe_id,
                }
                for att in self.ledger.attestations()
            ]
            nash_stake = compute_nash_deterrent_stake(3333.0, 1200.0, 0.90)
            return {
                "nodes": nodes,
                "edges": edges,
                "nash_deterrent_stake": nash_stake,
            }

    def toggle_shield(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            if enabled:
                self.shield.activate()
            else:
                self.shield.deactivate()
            return {"deep_work_enabled": self.shield.enabled}

    def dispatch_task(
        self,
        prompt: str,
        domain: str = "general",
        priority: str = "NORMAL",
        is_sync_noise: bool = False,
    ) -> dict[str, Any]:
        prio = TaskPriority[priority.upper()] if priority.upper() in TaskPriority.__members__ else TaskPriority.NORMAL
        ctx = ContextPacket(
            system_directive="Sovereign Command Center execution",
            memory_chunks=[f"node={self.identity.node_id}"],
            max_tokens=512,
        )
        task = AgentTask(
            prompt=prompt,
            domain=domain,
            priority=prio,
            context=ctx,
            is_sync_noise=is_sync_noise,
        )
        completed = self.dispatcher.submit_and_wait(task, timeout=5.0)
        record = {
            "task_id": completed.task_id,
            "prompt": completed.prompt,
            "domain": completed.domain,
            "priority": completed.priority.name,
            "status": completed.status.value,
            "worker": completed.assigned_worker,
            "result": completed.result or completed.error or "Diverted to Deep Work Queue",
            "timestamp": time.time(),
        }
        with self._lock:
            self.task_history.append(record)
        return record

    def inject_fault(self, worker_id: str, signal: str = "CUDA_TRAP") -> dict[str, Any]:
        line = f'{{"node_id":"{worker_id}","pid":4242,"signal":"{signal}","detail":"dashboard injected fault"}}'
        rec = self.healer.ingest_ebpf_line(line)
        if rec is None:
            raise KeyError(f"Unknown worker: {worker_id}")
        return asdict(rec)

    def simulate_tribe(self, include_defector: bool = True) -> dict[str, Any]:
        r = self._roles
        shares = {
            r["architect"].node_id: 4000,
            r["jetson-berlin"].node_id: 3000,
            r["ebpf-tokyo"].node_id: 3000,
        }
        tribe_id = f"sim-{int(time.time())}"
        tribe = PopUpTribe(
            tribe_id=tribe_id,
            mission_title="Live Command Center Pop-Up Tribe",
            total_bounty=10_000,
            member_shares_bps=shares,
            required_stake=2_000,
        )
        for nid in shares:
            tribe.deposit_stake(nid, 2_000)

        tribe.submit_deliverable(r["architect"].node_id, "sha256:arch_ok", 1.0)
        tribe.submit_deliverable(r["jetson-berlin"].node_id, "sha256:jetson_ok", 1.0)
        if include_defector:
            # eBPF node simulates skipping deliverable & gets slashed
            tribe.flag_defector(r["architect"].node_id, r["ebpf-tokyo"].node_id)
        else:
            tribe.submit_deliverable(r["ebpf-tokyo"].node_id, "sha256:ebpf_ok", 1.0)

        settlement = tribe.settle()
        id_to_role = {ident.node_id: role for role, ident in r.items()}
        result = {
            "tribe_id": settlement.tribe_id,
            "total_bounty": settlement.total_bounty,
            "total_stakes_locked": settlement.total_stakes_locked,
            "total_slashed_stakes": settlement.total_slashed_stakes,
            "defectors": [id_to_role.get(d, d) for d in settlement.defectors],
            "payouts": {id_to_role.get(k, k): v for k, v in settlement.payouts.items()},
            "conservation_verified": sum(settlement.payouts.values())
            == settlement.total_bounty + settlement.total_stakes_locked,
        }
        with self._lock:
            self.last_tribe_simulation = result
        return result

    def shutdown(self) -> None:
        self.healer.stop()
        self.dispatcher.shutdown()
