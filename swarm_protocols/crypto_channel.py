"""X25519 Ephemeral Key Exchange + HKDF-SHA256 + AES-256-GCM Encrypted Channel."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


@dataclass(frozen=True)
class EncryptedEnvelope:
    """Authenticated AEAD envelope sent across P2P links."""

    nonce_hex: str
    ciphertext_hex: str
    aad_hex: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EncryptedEnvelope:
        return cls(
            nonce_hex=str(data["nonce_hex"]),
            ciphertext_hex=str(data["ciphertext_hex"]),
            aad_hex=str(data.get("aad_hex", "")),
        )


class EphemeralKeyExchange:
    """Ephemeral X25519 Diffie-Hellman session key derivation."""

    def __init__(self, private_key: X25519PrivateKey | None = None) -> None:
        self._private_key = private_key or X25519PrivateKey.generate()
        self._public_key = self._private_key.public_key()

    @property
    def public_key_hex(self) -> str:
        raw = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return raw.hex()

    def derive_shared_key(
        self, peer_public_hex: str, context: bytes = b"sovereign-p2p-v1"
    ) -> bytes:
        """Compute 32-byte AES-256-GCM session key via X25519 + HKDF-SHA256."""
        peer_raw = bytes.fromhex(peer_public_hex.strip())
        peer_pub = X25519PublicKey.from_public_bytes(peer_raw)
        shared_secret = self._private_key.exchange(peer_pub)
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=context,
        )
        return hkdf.derive(shared_secret)


def seal_json(
    shared_key: bytes, payload: dict[str, Any], aad: bytes = b""
) -> EncryptedEnvelope:
    """Encrypt a JSON payload using AES-256-GCM with optional associated data."""
    if len(shared_key) != 32:
        raise ValueError("shared_key must be 32 bytes for AES-256-GCM.")
    nonce = os.urandom(12)
    aesgcm = AESGCM(shared_key)
    plaintext = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, aad)
    return EncryptedEnvelope(
        nonce_hex=nonce.hex(),
        ciphertext_hex=ciphertext.hex(),
        aad_hex=aad.hex(),
    )


def open_json(
    shared_key: bytes, envelope: EncryptedEnvelope, aad: bytes = b""
) -> dict[str, Any]:
    """Decrypt and authenticate an EncryptedEnvelope into a JSON dictionary."""
    if len(shared_key) != 32:
        raise ValueError("shared_key must be 32 bytes for AES-256-GCM.")
    expected_aad_hex = aad.hex()
    if envelope.aad_hex and envelope.aad_hex != expected_aad_hex:
        raise ValueError("AAD mismatch on EncryptedEnvelope.")

    aesgcm = AESGCM(shared_key)
    try:
        plaintext = aesgcm.decrypt(
            bytes.fromhex(envelope.nonce_hex),
            bytes.fromhex(envelope.ciphertext_hex),
            aad,
        )
    except (InvalidTag, ValueError) as exc:
        raise ValueError("EncryptedEnvelope authentication or decryption failed.") from exc

    return json.loads(plaintext.decode("utf-8"))
