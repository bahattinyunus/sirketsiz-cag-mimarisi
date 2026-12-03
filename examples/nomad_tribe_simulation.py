"""Semi-Nomadic Pop-Up Tribe Simulation: Istanbul + Berlin Jetson + Tokyo eBPF."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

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
    SovereignIdentity,
    TrustGraph,
    create_attestation,
    mine_work_proof,
)


async def run_nomad_simulation() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ledger = AttestationLedger()
    istanbul = SovereignIdentity.generate("mimar-istanbul-laptop")
    berlin = SovereignIdentity.generate("edge-berlin-jetson-orin")
    tokyo = SovereignIdentity.generate("kernel-tokyo-ebpf")
    defector = SovereignIdentity.generate("nomad-ghost")

    for ident, ref, desc in [
        (istanbul, "git:core-arch", "Architected Zero-Trust Swarm Mesh"),
        (berlin, "cuda:orin-nano", "Built real-time TensorRT vision inference"),
        (tokyo, "ebpf:sched-watch", "Hardened Linux eBPF ringbuf watchdog"),
        (defector, "git:readme-typo", "Minor typo fix"),
    ]:
        ledger.add_work_proof(mine_work_proof(ident, "git_commit", ref, desc, 2.5, 2))

    # Prior mutual credibility
    ledger.add_attestation(create_attestation(istanbul, "t-0", berlin.node_id, 0.9, 1.0))
    ledger.add_attestation(create_attestation(berlin, "t-0", istanbul.node_id, 0.9, 1.0))
    ledger.add_attestation(create_attestation(istanbul, "t-0", tokyo.node_id, 0.9, 1.0))
    ledger.add_attestation(create_attestation(tokyo, "t-0", istanbul.node_id, 0.9, 1.0))

    tg = TrustGraph(ledger)

    n_ist = P2PNode(
        istanbul,
        NodeProfile.from_identity(
            istanbul, ["architecture", "cpp20"], HardwareProfile("x86_64", 8, 16.0, False, 0.0, True)
        ),
    )
    n_ber = P2PNode(
        berlin,
        NodeProfile.from_identity(
            berlin, ["cuda", "robotics"], HardwareProfile("aarch64", 6, 8.0, True, 8.0, True, "jetson-edge")
        ),
    )
    n_tok = P2PNode(
        tokyo,
        NodeProfile.from_identity(
            tokyo, ["ebpf", "security"], HardwareProfile("x86_64", 8, 32.0, False, 0.0, True)
        ),
    )
    n_def = P2PNode(
        defector,
        NodeProfile.from_identity(
            defector, ["cuda", "ebpf"], HardwareProfile("x86_64", 4, 8.0, True, 4.0, True)
        ),
    )

    await asyncio.gather(n_ist.start(), n_ber.start(), n_tok.start(), n_def.start())
    try:
        for peer in (n_ber, n_tok, n_def):
            await n_ist.connect_peer("127.0.0.1", peer.port)

        call = create_tribe_call(
            istanbul,
            mission_title="Global Nomad Robotics & eBPF Telemetry Mesh",
            required_skills=["cuda", "ebpf"],
            hardware_req=HardwareRequirement(min_cpu_cores=4, min_ram_gb=8.0),
            min_trust_score=20.0,
            total_bounty=12_000,
            required_stake=3_000,
            max_members=3,
        )
        bids = await n_ist.broadcast_tribe_call(call)
        match = TribeMatcher(tg).match(call, bids)
        print(f"Accepted {len(match.accepted_bids)} nomad specialists into temporary tribe.")

        tribe = PopUpTribe(
            tribe_id="nomad-mesh-01",
            mission_title=call.mission_title,
            total_bounty=12_000,
            member_shares_bps={
                istanbul.node_id: 2500,
                berlin.node_id: 2500,
                tokyo.node_id: 2500,
                defector.node_id: 2500,
            },
            required_stake=3_000,
        )
        for nid in tribe.members:
            tribe.deposit_stake(nid, 3_000)

        # Honest nodes execute via P2P; defector ghosts the mission
        tribe.submit_deliverable(istanbul.node_id, "sha256:istanbul-coord-ok", 1.0)
        res_ber = await n_ist.dispatch_remote_task(
            berlin.node_id, tribe.tribe_id, {"domain": "cuda", "prompt": "Jetson inference"}
        )
        tribe.submit_deliverable(berlin.node_id, res_ber["deliverable_hash"], 1.0)
        res_tok = await n_ist.dispatch_remote_task(
            tokyo.node_id, tribe.tribe_id, {"domain": "ebpf", "prompt": "Kernel probe audit"}
        )
        tribe.submit_deliverable(tokyo.node_id, res_tok["deliverable_hash"], 1.0)

        # Majority flags defector -> defector stake (3,000) is slashed and redistributed!
        tribe.flag_defector(istanbul.node_id, defector.node_id)
        tribe.flag_defector(berlin.node_id, defector.node_id)

        settlement = tribe.settle()
        print(f"Slashed stake total : {settlement.total_slashed_stakes}")
        print(f"Defectors           : {settlement.defectors}")
        print(f"Payouts             : {settlement.payouts}")

        atts = tribe.dissolve(
            {istanbul.node_id: istanbul, berlin.node_id: berlin, tokyo.node_id: tokyo}
        )
        for a in atts:
            ledger.add_attestation(a)

        # Verify defector is now ostracized by the Trust Graph
        rep_def = TrustGraph(ledger).evaluate_node(defector.node_id)
        print(f"Post-Dissolution Defector Status: tier={rep_def.tier}, score={rep_def.final_score}")
    finally:
        await asyncio.gather(n_ist.stop(), n_ber.stop(), n_tok.stop(), n_def.stop())


if __name__ == "__main__":
    asyncio.run(run_nomad_simulation())
