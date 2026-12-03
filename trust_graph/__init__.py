"""Post-HR Trust Graph: Cryptographic Meritocracy, Proof-of-Work & Game Theory."""

from trust_graph.game_theory import (
    FreeriderDetector,
    NodeGameMetrics,
    compute_nash_deterrent_stake,
)
from trust_graph.git_miner import (
    GitCommitInfo,
    estimate_complexity_weight,
    extract_git_commits,
    mine_git_history,
)
from trust_graph.identity import SovereignIdentity, canonical_json_bytes
from trust_graph.proof_of_work import (
    VALID_ARTIFACT_TYPES,
    AttestationLedger,
    LedgerEntry,
    PeerAttestation,
    WorkProof,
    create_attestation,
    mine_work_proof,
    verify_attestation,
    verify_work_proof,
)
from trust_graph.reputation import ReputationReport, TrustGraph
from trust_graph.storage import EncryptedKeystore, SovereignVault

__all__ = [
    "AttestationLedger",
    "EncryptedKeystore",
    "FreeriderDetector",
    "GitCommitInfo",
    "LedgerEntry",
    "NodeGameMetrics",
    "PeerAttestation",
    "ReputationReport",
    "SovereignIdentity",
    "SovereignVault",
    "TrustGraph",
    "VALID_ARTIFACT_TYPES",
    "WorkProof",
    "canonical_json_bytes",
    "compute_nash_deterrent_stake",
    "create_attestation",
    "estimate_complexity_weight",
    "extract_git_commits",
    "mine_git_history",
    "mine_work_proof",
    "verify_attestation",
    "verify_work_proof",
]
