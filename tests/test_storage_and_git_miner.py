"""Tests for EncryptedKeystore, SovereignVault, Git PoW Miner, and SVG Visual Assets."""

from __future__ import annotations

import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from trust_graph import (
    AttestationLedger,
    EncryptedKeystore,
    SovereignIdentity,
    SovereignVault,
    create_attestation,
    mine_git_history,
    mine_work_proof,
    verify_work_proof,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_encrypted_keystore_roundtrip_and_wrong_passphrase(tmp_path: Path) -> None:
    ident = SovereignIdentity.generate("nomad-vault")
    ks_path = tmp_path / "node.keystore.json"

    EncryptedKeystore.save_identity(ks_path, ident, "correct-horse-battery-staple")
    loaded = EncryptedKeystore.load_identity(ks_path, "correct-horse-battery-staple")
    assert loaded.node_id == ident.node_id
    assert loaded.private_key_hex == ident.private_key_hex
    assert loaded.alias == "nomad-vault"

    with pytest.raises(ValueError):
        EncryptedKeystore.load_identity(ks_path, "wrong-passphrase")


def test_sovereign_vault_persistence_and_tamper_detection(tmp_path: Path) -> None:
    db_path = tmp_path / "sovereign.db"
    a = SovereignIdentity.generate("a")
    b = SovereignIdentity.generate("b")

    ledger = AttestationLedger()
    ledger.add_work_proof(mine_work_proof(a, "git_commit", "git:111", "Core", 2.0, 2))
    ledger.add_attestation(create_attestation(a, "t-1", b.node_id, 0.9, 1.0))

    with SovereignVault(db_path) as vault:
        vault.save_ledger(ledger)
        restored = vault.load_ledger()
        assert len(restored.entries) == 2
        assert restored.verify_chain()

        # Append incrementally
        vault.append_work_proof(mine_work_proof(b, "security_audit", "ebpf:2", "Audit", 2.5, 2))
        assert len(vault.load_ledger().entries) == 3

    # Tamper directly in SQLite -> load_ledger must raise ValueError
    conn = sqlite3.connect(str(db_path))
    conn.execute("UPDATE ledger_entries SET entry_hash = 'deadbeef' WHERE idx = 0")
    conn.commit()
    conn.close()

    with SovereignVault(db_path) as vault:
        with pytest.raises(ValueError):
            vault.load_ledger()


def test_mine_git_history_on_current_repo() -> None:
    ident = SovereignIdentity.generate("repo-architect")
    proofs = mine_git_history(ident, repo_path=REPO_ROOT, limit=2, difficulty=2)
    assert len(proofs) >= 1
    for p in proofs:
        assert p.artifact_type == "git_commit"
        assert p.pow_hash.startswith("00")
        assert verify_work_proof(p)


def test_docs_assets_svgs_are_valid_xml() -> None:
    assets_dir = REPO_ROOT / "docs" / "assets"
    expected = [
        "hero_banner.svg",
        "orchestration_layer.svg",
        "popup_tribes_mesh.svg",
        "trust_graph_merit.svg",
    ]
    for name in expected:
        svg_path = assets_dir / name
        assert svg_path.exists(), f"Missing SVG asset: {svg_path}"
        tree = ET.parse(svg_path)
        root = tree.getroot()
        assert root.tag.endswith("svg")
