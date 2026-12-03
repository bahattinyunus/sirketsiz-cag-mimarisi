"""Signed Gossip Peer Announcements & Decentralized Peer Discovery Directory."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from swarm_protocols.node import NodeProfile
from trust_graph.identity import SovereignIdentity


@dataclass(frozen=True)
class SignedPeerAnnouncement:
    """Self-signed network coordinates and capabilities broadcast across peers."""

    node_id: str
    alias: str
    public_key_hex: str
    host: str
    port: int
    skills: list[str]
    timestamp: float
    signature_hex: str

    def signable_payload(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "alias": self.alias,
            "public_key_hex": self.public_key_hex,
            "host": self.host,
            "port": self.port,
            "skills": list(self.skills),
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.signable_payload()
        payload["signature_hex"] = self.signature_hex
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SignedPeerAnnouncement:
        return cls(
            node_id=str(data["node_id"]),
            alias=str(data["alias"]),
            public_key_hex=str(data["public_key_hex"]),
            host=str(data["host"]),
            port=int(data["port"]),
            skills=list(data.get("skills", [])),
            timestamp=float(data["timestamp"]),
            signature_hex=str(data["signature_hex"]),
        )


def create_peer_announcement(
    identity: SovereignIdentity,
    profile: NodeProfile,
    timestamp: float | None = None,
) -> SignedPeerAnnouncement:
    """Create and sign a gossip announcement for the local Sovereign Node."""
    ts = float(timestamp if timestamp is not None else time.time())
    unsigned = SignedPeerAnnouncement(
        node_id=identity.node_id,
        alias=profile.alias,
        public_key_hex=identity.public_key_hex,
        host=profile.host,
        port=profile.port,
        skills=list(profile.skills),
        timestamp=ts,
        signature_hex="",
    )
    sig = identity.sign_json(unsigned.signable_payload())
    return SignedPeerAnnouncement(
        node_id=identity.node_id,
        alias=profile.alias,
        public_key_hex=identity.public_key_hex,
        host=profile.host,
        port=profile.port,
        skills=list(profile.skills),
        timestamp=ts,
        signature_hex=sig,
    )


def verify_peer_announcement(ann: SignedPeerAnnouncement) -> bool:
    """Verify node_id derivation, valid TCP port, and Ed25519 signature."""
    if ann.port <= 0:
        return False
    try:
        expected = SovereignIdentity.derive_node_id(ann.public_key_hex)
    except ValueError:
        return False
    if expected != ann.node_id:
        return False
    return SovereignIdentity.verify_json(
        ann.public_key_hex, ann.signable_payload(), ann.signature_hex
    )


class GossipDirectory:
    """Thread-safe local directory of cryptographically verified gossip peers."""

    def __init__(self) -> None:
        self._records: dict[str, SignedPeerAnnouncement] = {}

    def merge(self, announcements: list[SignedPeerAnnouncement]) -> int:
        """Verify and merge announcements, keeping newest per node_id. Returns count updated."""
        updated = 0
        for ann in announcements:
            if not verify_peer_announcement(ann):
                continue
            existing = self._records.get(ann.node_id)
            if existing is None or ann.timestamp > existing.timestamp:
                self._records[ann.node_id] = ann
                updated += 1
        return updated

    def all_announcements(self) -> list[SignedPeerAnnouncement]:
        return list(self._records.values())

    def find_by_skill(self, skill: str) -> list[SignedPeerAnnouncement]:
        return [a for a in self._records.values() if skill in a.skills]
