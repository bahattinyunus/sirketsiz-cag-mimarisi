"""Cryptographic Proof-of-Work and hash-chained Peer Attestation Ledger."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from trust_graph.identity import SovereignIdentity, canonical_json_bytes

VALID_ARTIFACT_TYPES = frozenset(
    {"git_commit", "crisis_resolution", "tribe_delivery", "security_audit"}
)


@dataclass(frozen=True)
class WorkProof:
    """Signed Proof-of-Work artifact replacing traditional resumes/CVs."""

    proof_id: str
    node_id: str
    public_key_hex: str
    artifact_type: str
    artifact_ref: str
    summary: str
    complexity_weight: float
    difficulty: int
    nonce: int
    pow_hash: str
    timestamp: float
    signature_hex: str

    def signable_payload(self) -> dict[str, Any]:
        return {
            "proof_id": self.proof_id,
            "node_id": self.node_id,
            "public_key_hex": self.public_key_hex,
            "artifact_type": self.artifact_type,
            "artifact_ref": self.artifact_ref,
            "summary": self.summary,
            "complexity_weight": self.complexity_weight,
            "difficulty": self.difficulty,
            "nonce": self.nonce,
            "pow_hash": self.pow_hash,
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkProof:
        return cls(**data)


def _compute_pow_hash(
    node_id: str,
    artifact_type: str,
    artifact_ref: str,
    summary: str,
    complexity_weight: float,
    timestamp: float,
    nonce: int,
) -> str:
    payload = canonical_json_bytes(
        {
            "node_id": node_id,
            "artifact_type": artifact_type,
            "artifact_ref": artifact_ref,
            "summary": summary,
            "complexity_weight": complexity_weight,
            "timestamp": timestamp,
            "nonce": nonce,
        }
    )
    return hashlib.sha256(payload).hexdigest()


def mine_work_proof(
    identity: SovereignIdentity,
    artifact_type: str,
    artifact_ref: str,
    summary: str,
    complexity_weight: float = 1.0,
    difficulty: int = 2,
    timestamp: float | None = None,
) -> WorkProof:
    """Mine a SHA-256 hashcash WorkProof and sign it with the node's Ed25519 key."""
    if artifact_type not in VALID_ARTIFACT_TYPES:
        raise ValueError(f"Unsupported artifact_type: {artifact_type!r}")
    if difficulty < 1 or difficulty > 8:
        raise ValueError("difficulty must be between 1 and 8")

    weight = round(min(5.0, max(0.1, float(complexity_weight))), 4)
    ts = float(timestamp if timestamp is not None else time.time())
    prefix = "0" * difficulty
    nonce = 0
    while True:
        pow_hash = _compute_pow_hash(
            identity.node_id,
            artifact_type,
            artifact_ref,
            summary,
            weight,
            ts,
            nonce,
        )
        if pow_hash.startswith(prefix):
            break
        nonce += 1

    proof_id = f"pow-{uuid.uuid4().hex[:12]}"
    unsigned = WorkProof(
        proof_id=proof_id,
        node_id=identity.node_id,
        public_key_hex=identity.public_key_hex,
        artifact_type=artifact_type,
        artifact_ref=artifact_ref,
        summary=summary,
        complexity_weight=weight,
        difficulty=difficulty,
        nonce=nonce,
        pow_hash=pow_hash,
        timestamp=ts,
        signature_hex="",
    )
    signature_hex = identity.sign_json(unsigned.signable_payload())
    return WorkProof(
        proof_id=proof_id,
        node_id=identity.node_id,
        public_key_hex=identity.public_key_hex,
        artifact_type=artifact_type,
        artifact_ref=artifact_ref,
        summary=summary,
        complexity_weight=weight,
        difficulty=difficulty,
        nonce=nonce,
        pow_hash=pow_hash,
        timestamp=ts,
        signature_hex=signature_hex,
    )


def verify_work_proof(proof: WorkProof) -> bool:
    """Verify node identity binding, SHA-256 hashcash prefix, and Ed25519 signature."""
    if proof.artifact_type not in VALID_ARTIFACT_TYPES:
        return False
    if proof.difficulty < 1:
        return False
    if not (0.1 <= proof.complexity_weight <= 5.0):
        return False
    try:
        expected_id = SovereignIdentity.derive_node_id(proof.public_key_hex)
    except ValueError:
        return False
    if expected_id != proof.node_id:
        return False

    expected_hash = _compute_pow_hash(
        proof.node_id,
        proof.artifact_type,
        proof.artifact_ref,
        proof.summary,
        proof.complexity_weight,
        proof.timestamp,
        proof.nonce,
    )
    if expected_hash != proof.pow_hash or not proof.pow_hash.startswith("0" * proof.difficulty):
        return False

    return SovereignIdentity.verify_json(
        proof.public_key_hex, proof.signable_payload(), proof.signature_hex
    )


@dataclass(frozen=True)
class PeerAttestation:
    """Signed peer evaluation emitted after a Pop-Up Tribe dissolves."""

    attestation_id: str
    tribe_id: str
    issuer_id: str
    issuer_pubkey_hex: str
    subject_id: str
    score: float
    contribution_ratio: float
    note_hash: str
    timestamp: float
    signature_hex: str

    def signable_payload(self) -> dict[str, Any]:
        return {
            "attestation_id": self.attestation_id,
            "tribe_id": self.tribe_id,
            "issuer_id": self.issuer_id,
            "issuer_pubkey_hex": self.issuer_pubkey_hex,
            "subject_id": self.subject_id,
            "score": self.score,
            "contribution_ratio": self.contribution_ratio,
            "note_hash": self.note_hash,
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PeerAttestation:
        return cls(**data)


def create_attestation(
    issuer: SovereignIdentity,
    tribe_id: str,
    subject_id: str,
    score: float,
    contribution_ratio: float,
    note: str = "",
    timestamp: float | None = None,
) -> PeerAttestation:
    """Create and sign a PeerAttestation from an issuer about another node."""
    if issuer.node_id == subject_id:
        raise ValueError("Self-attestation is forbidden in the Post-HR Trust Graph.")
    if not (-1.0 <= score <= 1.0):
        raise ValueError("score must be in [-1.0, 1.0]")
    if not (0.0 <= contribution_ratio <= 1.0):
        raise ValueError("contribution_ratio must be in [0.0, 1.0]")

    ts = float(timestamp if timestamp is not None else time.time())
    att_id = f"att-{uuid.uuid4().hex[:12]}"
    note_hash = hashlib.sha256(note.encode("utf-8")).hexdigest()
    rounded_score = round(float(score), 4)
    rounded_ratio = round(float(contribution_ratio), 4)

    unsigned = PeerAttestation(
        attestation_id=att_id,
        tribe_id=tribe_id,
        issuer_id=issuer.node_id,
        issuer_pubkey_hex=issuer.public_key_hex,
        subject_id=subject_id,
        score=rounded_score,
        contribution_ratio=rounded_ratio,
        note_hash=note_hash,
        timestamp=ts,
        signature_hex="",
    )
    signature_hex = issuer.sign_json(unsigned.signable_payload())
    return PeerAttestation(
        attestation_id=att_id,
        tribe_id=tribe_id,
        issuer_id=issuer.node_id,
        issuer_pubkey_hex=issuer.public_key_hex,
        subject_id=subject_id,
        score=rounded_score,
        contribution_ratio=rounded_ratio,
        note_hash=note_hash,
        timestamp=ts,
        signature_hex=signature_hex,
    )


def verify_attestation(att: PeerAttestation) -> bool:
    """Verify no self-attestation, valid bounds, issuer binding, and Ed25519 signature."""
    if att.issuer_id == att.subject_id:
        return False
    if not (-1.0 <= att.score <= 1.0):
        return False
    if not (0.0 <= att.contribution_ratio <= 1.0):
        return False
    try:
        expected_issuer = SovereignIdentity.derive_node_id(att.issuer_pubkey_hex)
    except ValueError:
        return False
    if expected_issuer != att.issuer_id:
        return False
    return SovereignIdentity.verify_json(
        att.issuer_pubkey_hex, att.signable_payload(), att.signature_hex
    )


@dataclass(frozen=True)
class LedgerEntry:
    """Immutable hash-chained entry in the Post-HR AttestationLedger."""

    index: int
    entry_type: str
    payload: dict[str, Any]
    prev_hash: str
    entry_hash: str


def _compute_entry_hash(
    index: int, entry_type: str, payload: dict[str, Any], prev_hash: str
) -> str:
    raw = canonical_json_bytes(
        {
            "index": index,
            "entry_type": entry_type,
            "payload": payload,
            "prev_hash": prev_hash,
        }
    )
    return hashlib.sha256(raw).hexdigest()


class AttestationLedger:
    """Append-only tamper-evident ledger of verified WorkProofs and PeerAttestations."""

    GENESIS_HASH = "0" * 64

    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []

    @property
    def entries(self) -> list[LedgerEntry]:
        return list(self._entries)

    def _append(self, entry_type: str, payload: dict[str, Any]) -> LedgerEntry:
        index = len(self._entries)
        prev_hash = self._entries[-1].entry_hash if self._entries else self.GENESIS_HASH
        entry_hash = _compute_entry_hash(index, entry_type, payload, prev_hash)
        entry = LedgerEntry(
            index=index,
            entry_type=entry_type,
            payload=payload,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )
        self._entries.append(entry)
        return entry

    def add_work_proof(self, proof: WorkProof) -> LedgerEntry:
        if not verify_work_proof(proof):
            raise ValueError("Invalid WorkProof: verification failed.")
        return self._append("work_proof", proof.to_dict())

    def add_attestation(self, att: PeerAttestation) -> LedgerEntry:
        if not verify_attestation(att):
            raise ValueError("Invalid PeerAttestation: verification failed.")
        return self._append("attestation", att.to_dict())

    def work_proofs(self, node_id: str | None = None) -> list[WorkProof]:
        proofs = [
            WorkProof.from_dict(e.payload)
            for e in self._entries
            if e.entry_type == "work_proof"
        ]
        if node_id is not None:
            return [p for p in proofs if p.node_id == node_id]
        return proofs

    def attestations(
        self, subject_id: str | None = None, issuer_id: str | None = None
    ) -> list[PeerAttestation]:
        atts = [
            PeerAttestation.from_dict(e.payload)
            for e in self._entries
            if e.entry_type == "attestation"
        ]
        if subject_id is not None:
            atts = [a for a in atts if a.subject_id == subject_id]
        if issuer_id is not None:
            atts = [a for a in atts if a.issuer_id == issuer_id]
        return atts

    def all_node_ids(self) -> set[str]:
        nodes: set[str] = set()
        for e in self._entries:
            if e.entry_type == "work_proof":
                nodes.add(e.payload["node_id"])
            elif e.entry_type == "attestation":
                nodes.add(e.payload["issuer_id"])
                nodes.add(e.payload["subject_id"])
        return nodes

    def verify_chain(self) -> bool:
        """Verify hash-chain integrity and cryptographic validity of every entry."""
        prev_hash = self.GENESIS_HASH
        for idx, entry in enumerate(self._entries):
            if entry.index != idx or entry.prev_hash != prev_hash:
                return False
            expected_hash = _compute_entry_hash(
                entry.index, entry.entry_type, entry.payload, entry.prev_hash
            )
            if entry.entry_hash != expected_hash:
                return False
            if entry.entry_type == "work_proof":
                if not verify_work_proof(WorkProof.from_dict(entry.payload)):
                    return False
            elif entry.entry_type == "attestation":
                if not verify_attestation(PeerAttestation.from_dict(entry.payload)):
                    return False
            else:
                return False
            prev_hash = entry.entry_hash
        return True

    def to_json(self) -> str:
        return json.dumps([asdict(e) for e in self._entries], indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, raw_json: str) -> AttestationLedger:
        ledger = cls()
        items = json.loads(raw_json)
        for item in items:
            ledger._entries.append(LedgerEntry(**item))
        if not ledger.verify_chain():
            raise ValueError("Corrupted or tampered AttestationLedger JSON.")
        return ledger
