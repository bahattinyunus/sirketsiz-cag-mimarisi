"""Unified CLI for Şirketsiz Çağ Mimarisi (Company-less Age Architecture)."""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from typing import Sequence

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
    TaskStatus,
    detect_local_hardware,
)
from swarm_protocols import (
    HardwareProfile,
    HardwareRequirement,
    NodeProfile,
    P2PNode,
    PopUpTribe,
    TribeMatcher,
    create_tribe_call,
)
from trust_graph import (
    AttestationLedger,
    EncryptedKeystore,
    SovereignIdentity,
    SovereignVault,
    TrustGraph,
    compute_nash_deterrent_stake,
    create_attestation,
    mine_git_history,
    mine_work_proof,
)


def _configure_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _build_demo_ledger() -> tuple[AttestationLedger, dict[str, SovereignIdentity]]:
    ledger = AttestationLedger()
    architect = SovereignIdentity.generate("mimar-istanbul")
    jetson = SovereignIdentity.generate("edge-berlin")
    ebpf_sec = SovereignIdentity.generate("kernel-tokyo")
    freerider = SovereignIdentity.generate("parazit-node")
    sybil_a = SovereignIdentity.generate("sybil-alpha")
    sybil_b = SovereignIdentity.generate("sybil-beta")

    # Verified Proof-of-Work history (no CVs)
    ledger.add_work_proof(
        mine_work_proof(
            architect, "git_commit", "commit:446a321", "Designed C++20 AgentThreadPool", 3.5, 2
        )
    )
    ledger.add_work_proof(
        mine_work_proof(
            jetson, "tribe_delivery", "edge:jetson-v1", "Deployed TensorRT Edge-AI node", 3.0, 2
        )
    )
    ledger.add_work_proof(
        mine_work_proof(
            ebpf_sec,
            "security_audit",
            "ebpf:ringbuf-01",
            "Patched eBPF OOM & CUDA watchdog",
            3.2,
            2,
        )
    )

    # Prior tribe attestations for honest nodes
    ledger.add_attestation(
        create_attestation(architect, "tribe-alpha", jetson.node_id, 0.95, 0.98, "Reliable CUDA")
    )
    ledger.add_attestation(
        create_attestation(jetson, "tribe-alpha", architect.node_id, 0.96, 1.0, "Clean arch")
    )
    ledger.add_attestation(
        create_attestation(ebpf_sec, "tribe-alpha", architect.node_id, 0.92, 0.95, "Fast ship")
    )
    ledger.add_attestation(
        create_attestation(architect, "tribe-alpha", ebpf_sec.node_id, 0.94, 0.96, "Solid eBPF")
    )

    # Freerider past defection record
    ledger.add_attestation(
        create_attestation(architect, "tribe-beta", freerider.node_id, -0.95, 0.05, "Abandoned")
    )
    ledger.add_attestation(
        create_attestation(jetson, "tribe-beta", freerider.node_id, -0.90, 0.10, "Zero commit")
    )

    # Closed Sybil mutual-boosting ring with zero PoW
    ledger.add_attestation(
        create_attestation(sybil_a, "tribe-ghost", sybil_b.node_id, 1.0, 1.0, "Fake 10/10")
    )
    ledger.add_attestation(
        create_attestation(sybil_b, "tribe-ghost", sybil_a.node_id, 1.0, 1.0, "Fake 10/10")
    )

    identities = {
        "architect": architect,
        "jetson": jetson,
        "ebpf_sec": ebpf_sec,
        "freerider": freerider,
        "sybil_a": sybil_a,
        "sybil_b": sybil_b,
    }
    return ledger, identities


def cmd_node_info() -> int:
    ident = SovereignIdentity.generate("local-sovereign-node")
    hw = detect_local_hardware()
    print("=== SOVEREIGN NODE TELEMETRY ===")
    print(f"Node ID      : {ident.node_id}")
    print(f"Public Key   : {ident.public_key_hex[:32]}...")
    print(f"Device Class : {hw.device_class} ({hw.os_name} / {hw.arch})")
    print(f"CPU / RAM    : {hw.cpu_cores} cores / {hw.ram_gb} GB")
    print(f"CUDA / VRAM  : {hw.has_cuda} / {hw.vram_gb} GB")
    print(f"Linux eBPF   : {hw.has_ebpf}")
    return 0


def cmd_trust_audit() -> int:
    ledger, identities = _build_demo_ledger()
    tg = TrustGraph(ledger)
    reports = tg.evaluate_all()
    print("=== POST-HR TRUST GRAPH AUDIT (No CVs, Proof-of-Work + EigenTrust) ===")
    print(f"Ledger Chain Valid: {ledger.verify_chain()} ({len(ledger.entries)} entries)")
    for role, ident in identities.items():
        rep = reports[ident.node_id]
        flags = ", ".join(rep.flags) if rep.flags else "clean"
        print(
            f"- {role:<10} | {rep.node_id} | score={rep.final_score:6.2f} "
            f"| tier={rep.tier:<19} | ostracized={str(rep.is_ostracized):<5} | {flags}"
        )
    deterrent = compute_nash_deterrent_stake(bounty_share=3333, effort_cost=1200, detection_probability=0.9)
    print(f"Nash Deterrent Min Stake (effort=1200, p=0.90): {deterrent}")
    return 0


def cmd_orchestrate() -> int:
    print("=== COGNITIVE ORCHESTRATION & SELF-HEALING DEMO ===")
    shield = DeepWorkShield(enabled=True)
    dispatcher = AgentDispatcher(max_workers=3, shield=shield)
    healer = SelfHealingLoop(
        dispatcher,
        policy=HealingPolicy(heartbeat_timeout_sec=5.0, max_restarts=3, base_backoff_sec=0.01),
    )

    crash_once = {"triggered": False}

    def fault_once(task: AgentTask) -> None:
        if not crash_once["triggered"]:
            crash_once["triggered"] = True
            raise RuntimeError("CUDA_ERROR_ILLEGAL_ADDRESS on Edge GPU")

    cuda_worker = AgentWorker(
        worker_id="cuda-edge-01",
        domains={"cuda", "ai"},
        backend=LocalHeuristicBackend("jetson-orin-llama3"),
        fault_injector=fault_once,
    )
    sec_worker = AgentWorker(
        worker_id="ebpf-sec-01",
        domains={"ebpf", "security", "general"},
        backend=LocalHeuristicBackend("sovereign-sec-llm"),
    )
    dispatcher.register_worker(cuda_worker)
    dispatcher.register_worker(sec_worker)

    ctx = ContextPacket(
        system_directive="Execute Sovereign Edge task without corporate sync noise.",
        memory_chunks=["eBPF ringbuf active", "Zero-trust escrow armed"],
        max_tokens=512,
    )

    # Submit sync noise (should be diverted by Deep Work Shield)
    noise = AgentTask(
        prompt="Join 09:00 HR alignment standup",
        domain="general",
        priority=TaskPriority.LOW,
        is_sync_noise=True,
    )
    noise_res = dispatcher.submit_and_wait(noise)
    print(f"[DeepWorkShield] Sync noise status -> {noise_res.status.value}")

    # Submit task that crashes once, triggers Self-Healing Loop, then retry succeeds
    gpu_task_1 = AgentTask(
        prompt="Compile TensorRT vision pipeline",
        domain="cuda",
        priority=TaskPriority.CRITICAL,
        context=ctx,
    )
    first_try = dispatcher.submit_and_wait(gpu_task_1)
    print(f"[Dispatcher] Run #1 status -> {first_try.status.value} ({first_try.error})")

    # Allow healing callback to finish and submit next task
    time.sleep(0.05)
    gpu_task_2 = AgentTask(
        prompt="Retry TensorRT vision pipeline after eBPF recovery",
        domain="cuda",
        priority=TaskPriority.CRITICAL,
        context=ctx,
    )
    second_try = dispatcher.submit_and_wait(gpu_task_2)
    print(f"[SelfHealing] Run #2 status -> {second_try.status.value} | {second_try.result}")
    print(f"[HealingHistory] {len(healer.history)} recovery action(s): {healer.history}")
    print(f"[Metrics] {dispatcher.metrics()}")

    dispatcher.shutdown()
    assert second_try.status == TaskStatus.COMPLETED
    return 0


async def _run_full_demo() -> int:
    print("=================================================================")
    print("  SIRKETSIZ CAG MIMARISI (Company-less Age Architecture) - DEMO  ")
    print("=================================================================")

    # 1. Post-HR Trust Graph
    ledger, idents = _build_demo_ledger()
    tg = TrustGraph(ledger)
    reports = tg.evaluate_all()
    print("\n[1/5] Post-HR Trust Graph Audit:")
    for role in ("architect", "jetson", "ebpf_sec", "freerider", "sybil_a"):
        r = reports[idents[role].node_id]
        print(f"  * {role:<10} score={r.final_score:5.1f} tier={r.tier:<19} ostracized={r.is_ostracized}")

    # 2. Cognitive Orchestration + Deep Work Shield
    shield = DeepWorkShield(enabled=True)
    dispatcher = AgentDispatcher(max_workers=2, shield=shield)
    healer = SelfHealingLoop(dispatcher, policy=HealingPolicy(base_backoff_sec=0.01))
    dispatcher.register_worker(
        AgentWorker(worker_id="local-edge", domains={"general", "cuda", "ebpf"})
    )
    noise = dispatcher.submit_and_wait(
        AgentTask(prompt="Weekly OKR meeting", priority=TaskPriority.LOW, is_sync_noise=True)
    )
    print(f"\n[2/5] Deep Work Shield diverted corporate noise: {noise.status.value}")

    # Simulate eBPF OOM event recovery
    healer.ingest_ebpf_line('{"node_id":"local-edge","pid":4242,"signal":"OOM_VICTIM","detail":"recovered"}')
    print(f"      eBPF Self-Healing Loop recovered worker: {healer.history[-1].action}")

    # 3. Real Asyncio TCP P2P Mesh + Tribe Call + Matching
    arch_node = P2PNode(
        idents["architect"],
        NodeProfile.from_identity(
            idents["architect"],
            ["architecture", "cpp20"],
            HardwareProfile("x86_64", 8, 16.0, False, 0.0, True, "nomad-laptop"),
        ),
        dispatcher=dispatcher,
    )
    jetson_node = P2PNode(
        idents["jetson"],
        NodeProfile.from_identity(
            idents["jetson"],
            ["cuda", "edge-ai"],
            HardwareProfile("aarch64", 6, 8.0, True, 8.0, True, "jetson-edge"),
        ),
    )
    sec_node = P2PNode(
        idents["ebpf_sec"],
        NodeProfile.from_identity(
            idents["ebpf_sec"],
            ["ebpf", "security"],
            HardwareProfile("x86_64", 4, 16.0, False, 0.0, True, "nomad-laptop"),
        ),
    )
    freerider_node = P2PNode(
        idents["freerider"],
        NodeProfile.from_identity(
            idents["freerider"],
            ["cuda", "ebpf"],
            HardwareProfile("x86_64", 8, 32.0, True, 16.0, True, "workstation-gpu"),
        ),
    )

    await asyncio.gather(
        arch_node.start(), jetson_node.start(), sec_node.start(), freerider_node.start()
    )
    try:
        for peer_node in (jetson_node, sec_node, freerider_node):
            await arch_node.connect_peer("127.0.0.1", peer_node.port)

        call = create_tribe_call(
            idents["architect"],
            mission_title="Autonomous Robotics eBPF + Edge-AI Interface",
            required_skills=["cuda", "ebpf"],
            hardware_req=HardwareRequirement(min_cpu_cores=4, min_ram_gb=8.0),
            min_trust_score=40.0,
            total_bounty=10_000,
            required_stake=2_000,
            max_members=2,
        )
        bids = await arch_node.broadcast_tribe_call(call)
        match_res = TribeMatcher(tg).match(call, bids)
        print(f"\n[3/5] P2P Tribe Call '{call.mission_title}' received {len(bids)} signed bids:")
        for dec in match_res.decisions:
            status = "ACCEPTED" if dec.accepted else f"REJECTED ({'; '.join(dec.reasons)})"
            print(f"  * {dec.alias:<14} trust={dec.trust_score:5.1f} -> {status}")

        # 4. Zero-Trust Tribe Formation & Live P2P Execution
        selected_ids = [b.bidder_id for b in match_res.accepted_bids]
        shares = {
            idents["architect"].node_id: 4000,
            selected_ids[0]: 3000,
            selected_ids[1]: 3000,
        }
        tribe = PopUpTribe(
            tribe_id=call.call_id,
            mission_title=call.mission_title,
            total_bounty=call.total_bounty,
            member_shares_bps=shares,
            required_stake=call.required_stake,
        )
        for nid in shares:
            tribe.deposit_stake(nid, call.required_stake)

        tribe.submit_deliverable(idents["architect"].node_id, "sha256:arch_blueprint_ok", 1.0)
        for peer_id in selected_ids:
            res = await arch_node.dispatch_remote_task(
                peer_id,
                tribe.tribe_id,
                {"domain": "edge-ai", "prompt": "Verify kernel + tensor telemetry"},
            )
            tribe.submit_deliverable(peer_id, res["deliverable_hash"], 1.0)

        settlement = tribe.settle()
        new_atts = tribe.dissolve(
            {
                idents["architect"].node_id: idents["architect"],
                idents["jetson"].node_id: idents["jetson"],
                idents["ebpf_sec"].node_id: idents["ebpf_sec"],
            }
        )
        for att in new_atts:
            ledger.add_attestation(att)

        await arch_node.broadcast_dissolution(tribe.tribe_id, settlement.payouts)
        print(f"\n[4/5] Pop-Up Tribe Settled & Dissolved ({tribe.state.value}):")
        for nid, payout in settlement.payouts.items():
            print(f"  * {nid} payout={payout}")

        print(
            f"\n[5/5] Ledger Integrity Verified: {ledger.verify_chain()} "
            f"(total entries={len(ledger.entries)})"
        )
    finally:
        await asyncio.gather(
            arch_node.stop(), jetson_node.stop(), sec_node.stop(), freerider_node.stop()
        )
        dispatcher.shutdown()
    return 0


def cmd_mine_git(repo: str, limit: int, difficulty: int, vault_path: str | None) -> int:
    ident = SovereignIdentity.generate("git-miner")
    proofs = mine_git_history(ident, repo_path=repo, limit=limit, difficulty=difficulty)
    print(f"=== GIT PROOF-OF-WORK MINER ({len(proofs)} commits) ===")
    print(f"Signer Node : {ident.node_id}")
    for p in proofs:
        print(
            f"  * {p.artifact_ref:<18} weight={p.complexity_weight:4.2f} "
            f"pow={p.pow_hash[:12]}... | {p.summary}"
        )
    if vault_path:
        with SovereignVault(vault_path) as vault:
            ledger = vault.load_ledger()
            for p in proofs:
                ledger.add_work_proof(p)
            vault.save_ledger(ledger)
            print(f"Persisted {len(proofs)} proofs to SovereignVault: {vault_path}")
    return 0


def cmd_vault_init(out_path: str, passphrase: str, alias: str) -> int:
    ident = SovereignIdentity.generate(alias or "sovereign-node")
    saved = EncryptedKeystore.save_identity(out_path, ident, passphrase)
    reloaded = EncryptedKeystore.load_identity(saved, passphrase)
    assert reloaded.node_id == ident.node_id
    print(f"=== ENCRYPTED SOVEREIGN KEYSTORE INITIALIZED ===")
    print(f"Path    : {saved}")
    print(f"Node ID : {reloaded.node_id}")
    print(f"Alias   : {reloaded.alias}")
    return 0


def cmd_dashboard(host: str, port: int) -> int:
    from dashboard import DashboardServer

    server = DashboardServer(host=host, port=port)
    print(f"Sovereign Command Center listening on http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.stop()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    _configure_utf8_stdout()
    parser = argparse.ArgumentParser(
        prog="sovereign",
        description="Sirketsiz Cag Mimarisi (Company-less Age Architecture) CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="Run full end-to-end Sovereign Node & Pop-Up Tribe demo")
    sub.add_parser("node-info", help="Display local Sovereign Node hardware & Ed25519 identity")
    sub.add_parser("orchestrate", help="Run Cognitive Orchestrator & Self-Healing demo")
    sub.add_parser("trust-audit", help="Run Post-HR Trust Graph & Freerider/Sybil audit")

    p_mine = sub.add_parser("mine-git", help="Mine real Git commit history into WorkProofs")
    p_mine.add_argument("--repo", default=".", help="Path to git repository")
    p_mine.add_argument("--limit", type=int, default=5, help="Number of commits to mine")
    p_mine.add_argument("--difficulty", type=int, default=2, help="Hashcash leading zeros")
    p_mine.add_argument("--vault", default=None, help="Optional SQLite SovereignVault path")

    p_vault = sub.add_parser("vault-init", help="Create PBKDF2+AES-256-GCM encrypted keystore")
    p_vault.add_argument("--out", required=True, help="Output keystore JSON path")
    p_vault.add_argument("--passphrase", required=True, help="Encryption passphrase")
    p_vault.add_argument("--alias", default="sovereign-node", help="Node alias")

    p_dash = sub.add_parser("dashboard", help="Launch live Web Command Center UI")
    p_dash.add_argument("--host", default="127.0.0.1", help="Bind host")
    p_dash.add_argument("--port", type=int, default=8765, help="Bind port")

    args = parser.parse_args(argv)
    if args.command == "node-info":
        return cmd_node_info()
    if args.command == "trust-audit":
        return cmd_trust_audit()
    if args.command == "orchestrate":
        return cmd_orchestrate()
    if args.command == "demo":
        return asyncio.run(_run_full_demo())
    if args.command == "mine-git":
        return cmd_mine_git(args.repo, args.limit, args.difficulty, args.vault)
    if args.command == "vault-init":
        return cmd_vault_init(args.out, args.passphrase, args.alias)
    if args.command == "dashboard":
        return cmd_dashboard(args.host, args.port)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
