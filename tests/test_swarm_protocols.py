"""Tests for Swarm Protocols: Hardware/Skill Matching, Tribe Lifecycle & Live Asyncio TCP P2P."""

from __future__ import annotations

import asyncio

import pytest

from swarm_protocols import (
    HardwareProfile,
    HardwareRequirement,
    NodeProfile,
    P2PNode,
    PopUpTribe,
    TribeMatcher,
    TribeState,
    create_tribe_bid,
    create_tribe_call,
    verify_tribe_bid,
    verify_tribe_call,
)
from trust_graph import (
    AttestationLedger,
    SovereignIdentity,
    TrustGraph,
    create_attestation,
    mine_work_proof,
)


def test_tribe_matcher_rejects_freerider_and_underspec_hardware() -> None:
    ledger = AttestationLedger()
    initiator = SovereignIdentity.generate("mimar")
    good = SovereignIdentity.generate("jetson")
    weak_hw = SovereignIdentity.generate("tiny-pi")
    freerider = SovereignIdentity.generate("freerider")

    for ident in (initiator, good, weak_hw):
        ledger.add_work_proof(mine_work_proof(ident, "git_commit", "c1", "Verified work", 3.0, 2))
    ledger.add_attestation(create_attestation(initiator, "t0", good.node_id, 0.95, 1.0))
    ledger.add_attestation(create_attestation(good, "t0", initiator.node_id, 0.95, 1.0))
    ledger.add_attestation(create_attestation(initiator, "t0", weak_hw.node_id, 0.85, 0.9))

    # Freerider defected in past tribe
    ledger.add_attestation(create_attestation(initiator, "t1", freerider.node_id, -0.95, 0.05))
    ledger.add_attestation(create_attestation(good, "t1", freerider.node_id, -0.90, 0.10))

    tg = TrustGraph(ledger)
    call = create_tribe_call(
        initiator,
        mission_title="CUDA Vision Kernel",
        required_skills=["cuda"],
        hardware_req=HardwareRequirement(min_cpu_cores=4, min_ram_gb=8.0, require_cuda=True),
        min_trust_score=30.0,
        total_bounty=10_000,
        required_stake=2_000,
        max_members=2,
    )
    assert verify_tribe_call(call)

    bids = [
        create_tribe_bid(
            good,
            call.call_id,
            NodeProfile.from_identity(
                good, ["cuda", "cpp20"], HardwareProfile("aarch64", 6, 8.0, True, 8.0, True)
            ),
            5000,
            2000,
        ),
        create_tribe_bid(
            weak_hw,
            call.call_id,
            NodeProfile.from_identity(
                weak_hw, ["cuda"], HardwareProfile("armv7l", 2, 1.0, False, 0.0, False)
            ),
            5000,
            2000,
        ),
        create_tribe_bid(
            freerider,
            call.call_id,
            NodeProfile.from_identity(
                freerider, ["cuda"], HardwareProfile("x86_64", 8, 16.0, True, 12.0, True)
            ),
            5000,
            2000,
        ),
    ]
    assert all(verify_tribe_bid(b) for b in bids)

    res = TribeMatcher(tg).match(call, bids)
    accepted_ids = [b.bidder_id for b in res.accepted_bids]
    assert accepted_ids == [good.node_id]


def test_pop_up_tribe_settlement_and_slashing_conservation() -> None:
    a = SovereignIdentity.generate("a")
    b = SovereignIdentity.generate("b")
    c = SovereignIdentity.generate("c-defector")

    tribe = PopUpTribe(
        tribe_id="tribe-slash-test",
        mission_title="Zero-Trust Settlement",
        total_bounty=10_000,
        member_shares_bps={a.node_id: 5000, b.node_id: 2500, c.node_id: 2500},
        required_stake=2_000,
    )
    assert tribe.state == TribeState.FORMING
    tribe.deposit_stake(a.node_id, 2_000)
    tribe.deposit_stake(b.node_id, 2_000)
    assert tribe.deposit_stake(c.node_id, 2_000) == TribeState.ACTIVE

    tribe.submit_deliverable(a.node_id, "sha256:aaa", 1.0)
    tribe.submit_deliverable(b.node_id, "sha256:bbb", 1.0)
    # c never delivers and gets flagged
    assert tribe.flag_defector(a.node_id, c.node_id) is True

    res = tribe.settle()
    # Conservation of funds: bounty (10000) + stakes (6000) = 16000
    assert sum(res.payouts.values()) == 16_000
    assert res.payouts[c.node_id] == 0
    assert res.total_slashed_stakes == 2_000
    # Honest pool = 10000 + 2000 = 12000; A gets 2/3 (8000) + 2000 stake = 10000; B gets 4000 + 2000 = 6000
    assert res.payouts[a.node_id] == 10_000
    assert res.payouts[b.node_id] == 6_000

    atts = tribe.dissolve({a.node_id: a, b.node_id: b, c.node_id: c})
    assert tribe.state == TribeState.DISSOLVED
    # Honest A & B attest positively to each other and -1.0 to defector C
    neg_for_c = [att for att in atts if att.subject_id == c.node_id]
    assert len(neg_for_c) == 2
    assert all(att.score == -1.0 for att in neg_for_c)


def test_invalid_bps_raises() -> None:
    with pytest.raises(ValueError):
        PopUpTribe("bad", "Bad BPS", 1000, {"a": 5000, "b": 4000}, 100)


def test_live_asyncio_tcp_p2p_mesh_handshake_call_exec_and_dissolve() -> None:
    async def _scenario() -> None:
        ledger = AttestationLedger()
        coord = SovereignIdentity.generate("coordinator")
        worker1 = SovereignIdentity.generate("worker-cuda")
        worker2 = SovereignIdentity.generate("worker-ebpf")

        for ident in (coord, worker1, worker2):
            ledger.add_work_proof(
                mine_work_proof(ident, "git_commit", "c1", "Proven architect", 3.0, 1)
            )
        tg = TrustGraph(ledger)

        n_coord = P2PNode(
            coord,
            NodeProfile.from_identity(
                coord, ["arch"], HardwareProfile("x86_64", 8, 16.0, False, 0.0, True)
            ),
        )
        n_w1 = P2PNode(
            worker1,
            NodeProfile.from_identity(
                worker1, ["cuda"], HardwareProfile("aarch64", 6, 8.0, True, 8.0, True)
            ),
        )
        n_w2 = P2PNode(
            worker2,
            NodeProfile.from_identity(
                worker2, ["ebpf"], HardwareProfile("x86_64", 4, 8.0, False, 0.0, True)
            ),
        )

        await asyncio.gather(n_coord.start(), n_w1.start(), n_w2.start())
        try:
            p1 = await n_coord.connect_peer("127.0.0.1", n_w1.port)
            p2 = await n_coord.connect_peer("127.0.0.1", n_w2.port)
            assert p1.node_id == worker1.node_id
            assert p2.node_id == worker2.node_id

            call = create_tribe_call(
                coord,
                mission_title="Live TCP Mesh Mission",
                required_skills=["cuda", "ebpf"],
                hardware_req=HardwareRequirement(min_cpu_cores=4, min_ram_gb=8.0),
                min_trust_score=20.0,
                total_bounty=9_000,
                required_stake=1_000,
                max_members=2,
            )
            bids = await n_coord.broadcast_tribe_call(call)
            assert len(bids) == 2

            match = TribeMatcher(tg).match(call, bids)
            assert len(match.accepted_bids) == 2

            res1 = await n_coord.dispatch_remote_task(
                worker1.node_id, call.call_id, {"domain": "cuda", "prompt": "Run tensor test"}
            )
            res2 = await n_coord.dispatch_remote_task(
                worker2.node_id, call.call_id, {"domain": "ebpf", "prompt": "Run probe test"}
            )
            assert len(res1["deliverable_hash"]) == 24
            assert len(res2["deliverable_hash"]) == 24

            acks = await n_coord.broadcast_dissolution(call.call_id, {"settled": True})
            assert acks == 2
            assert len(n_w1.dissolution_notices) == 1
            assert len(n_w2.dissolution_notices) == 1
        finally:
            await asyncio.gather(n_coord.stop(), n_w1.stop(), n_w2.stop())

    asyncio.run(_scenario())
