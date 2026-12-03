"""Tests for the Post-HR Trust Graph: Ed25519, PoW, Ledger, EigenTrust & Game Theory."""

from __future__ import annotations

import json

import pytest

from trust_graph import (
    AttestationLedger,
    SovereignIdentity,
    TrustGraph,
    compute_nash_deterrent_stake,
    create_attestation,
    mine_work_proof,
    verify_attestation,
    verify_work_proof,
)


def test_identity_sign_verify_and_tamper() -> None:
    ident = SovereignIdentity.generate("mimar")
    assert ident.node_id.startswith("did:sovereign:")
    assert SovereignIdentity.derive_node_id(ident.public_key_hex) == ident.node_id

    payload = {"mission": "autonomous-edge", "bounty": 10_000}
    sig = ident.sign_json(payload)
    assert SovereignIdentity.verify_json(ident.public_key_hex, payload, sig)

    tampered = {"mission": "autonomous-edge", "bounty": 99_999}
    assert not SovereignIdentity.verify_json(ident.public_key_hex, tampered, sig)

    restored = SovereignIdentity.from_private_hex(ident.private_key_hex, alias="mimar")
    assert restored.node_id == ident.node_id


def test_work_proof_mining_and_tamper_detection() -> None:
    ident = SovereignIdentity.generate("edge-dev")
    proof = mine_work_proof(
        ident,
        artifact_type="git_commit",
        artifact_ref="commit:abc123",
        summary="Implemented zero-copy ringbuf",
        complexity_weight=3.0,
        difficulty=2,
    )
    assert proof.pow_hash.startswith("00")
    assert verify_work_proof(proof)

    # Tamper summary -> hash & sig fail
    bad = proof.to_dict()
    bad["summary"] = "Fake resume bullet"
    from trust_graph.proof_of_work import WorkProof

    assert not verify_work_proof(WorkProof.from_dict(bad))


def test_ledger_chain_integrity_and_self_attestation_forbidden() -> None:
    a = SovereignIdentity.generate("a")
    b = SovereignIdentity.generate("b")

    with pytest.raises(ValueError):
        create_attestation(a, "t-1", a.node_id, 1.0, 1.0, "self praise")

    ledger = AttestationLedger()
    ledger.add_work_proof(mine_work_proof(a, "git_commit", "c1", "Core commit", 2.0, 1))
    att = create_attestation(a, "t-1", b.node_id, 0.9, 0.95, "Delivered cleanly")
    assert verify_attestation(att)
    ledger.add_attestation(att)
    assert ledger.verify_chain()

    # Roundtrip JSON and detect tampering
    raw = ledger.to_json()
    restored = AttestationLedger.from_json(raw)
    assert restored.verify_chain()

    corrupted_list = json.loads(raw)
    corrupted_list[0]["payload"]["summary"] = "Tampered commit"
    with pytest.raises(ValueError):
        AttestationLedger.from_json(json.dumps(corrupted_list))


def test_eigentrust_sybil_resistance_and_freerider_ostracization() -> None:
    ledger = AttestationLedger()
    honest_1 = SovereignIdentity.generate("honest-1")
    honest_2 = SovereignIdentity.generate("honest-2")
    freerider = SovereignIdentity.generate("freerider")
    sybil_1 = SovereignIdentity.generate("sybil-1")
    sybil_2 = SovereignIdentity.generate("sybil-2")

    ledger.add_work_proof(mine_work_proof(honest_1, "git_commit", "c1", "Kernel patch", 4.0, 2))
    ledger.add_work_proof(mine_work_proof(honest_2, "tribe_delivery", "d1", "CUDA kernel", 3.5, 2))

    ledger.add_attestation(create_attestation(honest_1, "t1", honest_2.node_id, 0.95, 1.0))
    ledger.add_attestation(create_attestation(honest_2, "t1", honest_1.node_id, 0.95, 1.0))

    # Freerider defects repeatedly
    ledger.add_attestation(create_attestation(honest_1, "t2", freerider.node_id, -0.9, 0.05))
    ledger.add_attestation(create_attestation(honest_2, "t2", freerider.node_id, -0.95, 0.08))

    # Sybil pair mutually boosts with zero PoW
    ledger.add_attestation(create_attestation(sybil_1, "t3", sybil_2.node_id, 1.0, 1.0))
    ledger.add_attestation(create_attestation(sybil_2, "t3", sybil_1.node_id, 1.0, 1.0))

    tg = TrustGraph(ledger)
    reports = tg.evaluate_all()

    assert reports[honest_1.node_id].final_score > 60.0
    assert not reports[honest_1.node_id].is_ostracized
    assert reports[freerider.node_id].is_ostracized
    assert reports[freerider.node_id].final_score == 0.0
    assert reports[freerider.node_id].tier == "OSTRACIZED"
    assert reports[sybil_1.node_id].is_ostracized
    assert reports[sybil_2.node_id].is_ostracized


def test_nash_deterrent_stake_inequality() -> None:
    bounty_share = 3000.0
    effort_cost = 1200.0
    p = 0.85
    stake = compute_nash_deterrent_stake(bounty_share, effort_cost, detection_probability=p)
    u_cooperate = bounty_share - effort_cost
    u_defect = (1.0 - p) * bounty_share - p * stake
    assert stake > effort_cost / p
    assert u_cooperate > u_defect
