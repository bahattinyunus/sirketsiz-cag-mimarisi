"""Cryptographic Sovereign Node identity built on Ed25519 keys."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def canonical_json_bytes(obj: Any) -> bytes:
    """Serialize any JSON-compatible object deterministically for signing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


class SovereignIdentity:
    """Self-sovereign cryptographic identity for an autonomous node."""

    def __init__(self, private_key: Ed25519PrivateKey, alias: str = "") -> None:
        self._private_key = private_key
        self._public_key = private_key.public_key()
        self.alias = alias

    @classmethod
    def generate(cls, alias: str = "") -> SovereignIdentity:
        """Generate a fresh Ed25519 keypair."""
        return cls(Ed25519PrivateKey.generate(), alias=alias)

    @classmethod
    def from_private_hex(cls, hex_str: str, alias: str = "") -> SovereignIdentity:
        """Reconstruct identity from a 32-byte hex-encoded Ed25519 private key."""
        raw = bytes.fromhex(hex_str.strip())
        private_key = Ed25519PrivateKey.from_private_bytes(raw)
        return cls(private_key, alias=alias)

    @property
    def private_key_hex(self) -> str:
        raw = self._private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        return raw.hex()

    @property
    def public_key_hex(self) -> str:
        raw = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return raw.hex()

    @property
    def node_id(self) -> str:
        return self.derive_node_id(self.public_key_hex)

    def sign(self, payload: bytes) -> str:
        """Sign raw bytes and return hex-encoded Ed25519 signature."""
        return self._private_key.sign(payload).hex()

    def sign_json(self, obj: Any) -> str:
        """Sign a JSON object canonically and return hex signature."""
        return self.sign(canonical_json_bytes(obj))

    @staticmethod
    def derive_node_id(public_key_hex: str) -> str:
        """Derive deterministic did:sovereign:<16-hex> identifier from public key."""
        pub_bytes = bytes.fromhex(public_key_hex.strip())
        digest = hashlib.sha256(pub_bytes).hexdigest()[:16]
        return f"did:sovereign:{digest}"

    @staticmethod
    def verify(public_key_hex: str, payload: bytes, signature_hex: str) -> bool:
        """Verify an Ed25519 signature against raw bytes."""
        try:
            pub_bytes = bytes.fromhex(public_key_hex.strip())
            sig_bytes = bytes.fromhex(signature_hex.strip())
            pub_key = Ed25519PublicKey.from_public_bytes(pub_bytes)
            pub_key.verify(sig_bytes, payload)
            return True
        except (ValueError, InvalidSignature):
            return False

    @staticmethod
    def verify_json(public_key_hex: str, obj: Any, signature_hex: str) -> bool:
        """Verify an Ed25519 signature against canonically serialized JSON."""
        return SovereignIdentity.verify(public_key_hex, canonical_json_bytes(obj), signature_hex)

    def __repr__(self) -> str:
        label = f" alias={self.alias!r}" if self.alias else ""
        return f"SovereignIdentity(node_id={self.node_id!r}{label})"
