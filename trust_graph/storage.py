"""Encrypted Ed25519 Keystore & SQLite Sovereign Vault for persistent node state."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from trust_graph.identity import SovereignIdentity
from trust_graph.proof_of_work import (
    AttestationLedger,
    LedgerEntry,
    PeerAttestation,
    WorkProof,
)


class EncryptedKeystore:
    """Password-protected Ed25519 keystore using PBKDF2-HMAC-SHA256 + AES-256-GCM."""

    VERSION = 1
    KDF_ITERATIONS = 200_000

    @classmethod
    def _derive_key(cls, passphrase: str, salt: bytes, iterations: int) -> bytes:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
        )
        return kdf.derive(passphrase.encode("utf-8"))

    @classmethod
    def save_identity(
        cls, path: str | Path, identity: SovereignIdentity, passphrase: str
    ) -> Path:
        if not passphrase:
            raise ValueError("Passphrase cannot be empty.")

        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)

        salt = os.urandom(16)
        nonce = os.urandom(12)
        key = cls._derive_key(passphrase, salt, cls.KDF_ITERATIONS)
        aesgcm = AESGCM(key)

        aad = identity.node_id.encode("utf-8")
        plaintext = json.dumps(
            {
                "private_key_hex": identity.private_key_hex,
                "public_key_hex": identity.public_key_hex,
                "alias": identity.alias,
            }
        ).encode("utf-8")
        ciphertext = aesgcm.encrypt(nonce, plaintext, aad)

        envelope = {
            "version": cls.VERSION,
            "node_id": identity.node_id,
            "alias": identity.alias,
            "kdf": "pbkdf2-sha256",
            "iterations": cls.KDF_ITERATIONS,
            "salt_hex": salt.hex(),
            "nonce_hex": nonce.hex(),
            "ciphertext_hex": ciphertext.hex(),
        }
        target.write_text(json.dumps(envelope, indent=2, ensure_ascii=False), encoding="utf-8")
        return target

    @classmethod
    def load_identity(cls, path: str | Path, passphrase: str) -> SovereignIdentity:
        source = Path(path)
        envelope = json.loads(source.read_text(encoding="utf-8"))
        if int(envelope.get("version", 0)) != cls.VERSION:
            raise ValueError("Unsupported keystore version.")

        iterations = int(envelope["iterations"])
        salt = bytes.fromhex(envelope["salt_hex"])
        nonce = bytes.fromhex(envelope["nonce_hex"])
        ciphertext = bytes.fromhex(envelope["ciphertext_hex"])
        stored_node_id = str(envelope["node_id"])

        key = cls._derive_key(passphrase, salt, iterations)
        aesgcm = AESGCM(key)
        try:
            plaintext = aesgcm.decrypt(nonce, ciphertext, stored_node_id.encode("utf-8"))
        except InvalidTag as exc:
            raise ValueError("Invalid passphrase or tampered keystore file.") from exc

        payload = json.loads(plaintext.decode("utf-8"))
        ident = SovereignIdentity.from_private_hex(
            payload["private_key_hex"], alias=payload.get("alias", "")
        )
        if ident.node_id != stored_node_id:
            raise ValueError("Decrypted key does not match keystore node_id.")
        return ident


class SovereignVault:
    """SQLite-backed append-only ledger persistence with integrity verification on load."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ledger_entries (
                idx INTEGER PRIMARY KEY,
                entry_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> SovereignVault:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def save_ledger(self, ledger: AttestationLedger) -> None:
        if not ledger.verify_chain():
            raise ValueError("Refusing to persist invalid AttestationLedger.")
        with self._conn:
            self._conn.execute("DELETE FROM ledger_entries")
            for entry in ledger.entries:
                self._conn.execute(
                    """
                    INSERT INTO ledger_entries (idx, entry_type, payload_json, prev_hash, entry_hash)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        entry.index,
                        entry.entry_type,
                        json.dumps(entry.payload, ensure_ascii=False),
                        entry.prev_hash,
                        entry.entry_hash,
                    ),
                )

    def load_ledger(self) -> AttestationLedger:
        rows = self._conn.execute(
            "SELECT idx, entry_type, payload_json, prev_hash, entry_hash "
            "FROM ledger_entries ORDER BY idx ASC"
        ).fetchall()
        ledger = AttestationLedger()
        for idx, entry_type, payload_json, prev_hash, entry_hash in rows:
            ledger._entries.append(
                LedgerEntry(
                    index=int(idx),
                    entry_type=str(entry_type),
                    payload=json.loads(payload_json),
                    prev_hash=str(prev_hash),
                    entry_hash=str(entry_hash),
                )
            )
        if not ledger.verify_chain():
            raise ValueError("SovereignVault integrity check failed: ledger was tampered.")
        return ledger

    def append_work_proof(self, proof: WorkProof) -> LedgerEntry:
        ledger = self.load_ledger()
        entry = ledger.add_work_proof(proof)
        self._insert_entry(entry)
        return entry

    def append_attestation(self, att: PeerAttestation) -> LedgerEntry:
        ledger = self.load_ledger()
        entry = ledger.add_attestation(att)
        self._insert_entry(entry)
        return entry

    def _insert_entry(self, entry: LedgerEntry) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO ledger_entries (idx, entry_type, payload_json, prev_hash, entry_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    entry.index,
                    entry.entry_type,
                    json.dumps(entry.payload, ensure_ascii=False),
                    entry.prev_hash,
                    entry.entry_hash,
                ),
            )
