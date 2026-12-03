"""Tests for X25519+AES-256-GCM Encrypted Channel and Transitive Gossip Mesh."""

from __future__ import annotations

import asyncio

import pytest

from swarm_protocols import (
    EphemeralKeyExchange,
    GossipDirectory,
    HardwareProfile,
    NodeProfile,
    P2PNode,
    create_peer_announcement,
    open_json,
    seal_json,
    verify_peer_announcement,
)
from trust_graph import SovereignIdentity


def test_x25519_hkdf_aes_gcm_seal_open_and_tamper() -> None:
    alice = EphemeralKeyExchange()
    bob = EphemeralKeyExchange()

    k_alice = alice.derive_shared_key(bob.public_key_hex)
    k_bob = bob.derive_shared_key(alice.public_key_hex)
    assert k_alice == k_bob
    assert len(k_alice) == 32

    aad = b"tribe-42"
    payload = {"secret": "deploy-edge-key", "bounty": 10_000}
    env = seal_json(k_alice, payload, aad=aad)
    opened = open_json(k_bob, env, aad=aad)
    assert opened == payload

    # Wrong AAD or tampered ciphertext must fail authentication
    with pytest.raises(ValueError):
        open_json(k_bob, env, aad=b"wrong-aad")

    wrong_key = EphemeralKeyExchange().derive_shared_key(bob.public_key_hex)
    with pytest.raises(ValueError):
        open_json(wrong_key, env, aad=aad)


def test_signed_peer_announcement_and_gossip_directory() -> None:
    ident = SovereignIdentity.generate("berlin-edge")
    profile = NodeProfile.from_identity(
        ident,
        ["cuda", "tensorrt"],
        HardwareProfile("aarch64", 6, 8.0, True, 8.0, True),
        host="127.0.0.1",
        port=9001,
    )
    ann = create_peer_announcement(ident, profile)
    assert verify_peer_announcement(ann)

    directory = GossipDirectory()
    assert directory.merge([ann]) == 1
    assert len(directory.find_by_skill("cuda")) == 1


def test_live_three_node_transitive_gossip_discovery() -> None:
    async def _scenario() -> None:
        id_a = SovereignIdentity.generate("node-a")
        id_b = SovereignIdentity.generate("node-b-seed")
        id_c = SovereignIdentity.generate("node-c")

        hw = HardwareProfile("x86_64", 4, 8.0, False, 0.0, True)
        node_a = P2PNode(id_a, NodeProfile.from_identity(id_a, ["arch"], hw))
        node_b = P2PNode(id_b, NodeProfile.from_identity(id_b, ["cuda"], hw))
        node_c = P2PNode(id_c, NodeProfile.from_identity(id_c, ["ebpf"], hw))

        await asyncio.gather(node_a.start(), node_b.start(), node_c.start())
        try:
            # C registers with B (seed), while A only knows B
            await node_c.gossip_discover("127.0.0.1", node_b.port)
            # Now A contacts B and transitively discovers & authenticates C!
            discovered = await node_a.gossip_discover("127.0.0.1", node_b.port)
            discovered_ids = {p.node_id for p in discovered}
            assert id_b.node_id in discovered_ids
            assert id_c.node_id in discovered_ids
            assert id_c.node_id in node_a.peers
        finally:
            await asyncio.gather(node_a.stop(), node_b.stop(), node_c.stop())

    asyncio.run(_scenario())
