from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend import crypto
from backend.lab import benchmark


def test_mlkem_agreement_and_implicit_rejection():
    receiver = MLKEM768PrivateKey.generate()
    secret, capsule = receiver.public_key().encapsulate()
    assert receiver.decapsulate(capsule) == secret
    assert MLKEM768PrivateKey.generate().decapsulate(capsule) != secret


def test_authenticated_envelope():
    master = AESGCM.generate_key(256)
    dek = AESGCM.generate_key(256)
    keys = SimpleNamespace(user_id="alice", version=1, **crypto.key_material(master, "alice", 1))
    wrong = SimpleNamespace(user_id="alice", version=1, **crypto.key_material(master, "alice", 1))
    aad = crypto.context("file", "alpha")
    content = b"quantumshield"
    ciphertext = crypto.seal(dek, content, aad)
    assert ciphertext[:12] != crypto.seal(dek, content, aad)[:12]
    signature = crypto.sign(master, keys, aad, ciphertext)
    assert len(signature) == 2420
    crypto.verify(keys, signature, aad, ciphertext)
    with pytest.raises(InvalidSignature):
        crypto.verify(keys, bytes([signature[0] ^ 1]) + signature[1:], aad, ciphertext)
    capsule, wrapped = crypto.wrap(keys, dek, "alpha", "grant")
    grant = SimpleNamespace(file_id="alpha", id="grant", capsule=capsule, wrapped=wrapped)
    assert crypto.unwrap(master, keys, grant) == dek
    assert crypto.unseal(dek, ciphertext, aad) == content
    with pytest.raises(InvalidTag):
        crypto.unwrap(master, wrong, grant)
    with pytest.raises(InvalidTag):
        crypto.unwrap(bytes(32), keys, grant)
    grant.id = "other"
    with pytest.raises(InvalidTag):
        crypto.unwrap(master, keys, grant)
    with pytest.raises(InvalidTag):
        crypto.unseal(dek, ciphertext[:-1] + bytes([ciphertext[-1] ^ 1]), aad)
    with pytest.raises(InvalidTag):
        crypto.unseal(dek, ciphertext, crypto.context("file", "beta"))


def test_benchmarks_measure_real_operations():
    result = benchmark(3)
    assert result["runs"] == 3
    assert result["tamper_rejected"]
    assert result["sizes"]["ML-KEM-768"] == {"public_key": 1184, "capsule": 1088}
    assert result["sizes"]["ML-DSA-44"] == {"public_key": 1312, "signature": 2420}
    assert {row["algorithm"] for row in result["measurements"]} == {
        "ML-KEM-768", "X25519", "ML-DSA-44", "Ed25519", "AES-256-GCM", "ChaCha20-Poly1305",
    }
    assert all(0 < row["min_us"] <= row["median_us"] <= row["max_us"] for row in result["measurements"])
