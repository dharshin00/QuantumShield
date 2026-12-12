import hashlib
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey, MLKEM768PublicKey
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA44PrivateKey, MLDSA44PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SUITE = "QS1/ML-KEM-768/ML-DSA-44/AES-256-GCM/HKDF-SHA-256"


def context(*fields):
    return json.dumps([SUITE, *fields], ensure_ascii=True, separators=(",", ":")).encode()


def seal(key, message, aad):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, message, aad)


def unseal(key, payload, aad):
    return AESGCM(key).decrypt(payload[:12], payload[12:], aad)


def key_material(master, user_id, version):
    kem = MLKEM768PrivateKey.generate()
    signer = MLDSA44PrivateKey.generate()
    return {
        "kem_public": kem.public_key().public_bytes_raw(),
        "sign_public": signer.public_key().public_bytes_raw(),
        "kem_secret": seal(master, kem.private_bytes_raw(), context("kem seed", user_id, version)),
        "sign_secret": seal(master, signer.private_bytes_raw(), context("sign seed", user_id, version)),
    }


def fingerprint(keys):
    return hashlib.sha256(context("directory", keys.user_id, keys.version)
                          + keys.kem_public + keys.sign_public).hexdigest()


def wrapping_key(secret, capsule, aad):
    return HKDF(hashes.SHA256(), 32, hashlib.sha256(capsule).digest(), aad).derive(secret)


def wrap(keys, dek, file_id, grant_id):
    secret, capsule = MLKEM768PublicKey.from_public_bytes(keys.kem_public).encapsulate()
    aad = context("grant", file_id, grant_id, keys.user_id, keys.version)
    return capsule, seal(wrapping_key(secret, capsule, aad), dek, aad)


def unwrap(master, keys, grant):
    seed = unseal(master, keys.kem_secret, context("kem seed", keys.user_id, keys.version))
    secret = MLKEM768PrivateKey.from_seed_bytes(seed).decapsulate(grant.capsule)
    aad = context("grant", grant.file_id, grant.id, keys.user_id, keys.version)
    return unseal(wrapping_key(secret, grant.capsule, aad), grant.wrapped, aad)


def signed_bytes(aad, ciphertext):
    return context("signature") + aad + hashlib.sha256(ciphertext).digest()


def sign(master, keys, aad, ciphertext):
    seed = unseal(master, keys.sign_secret, context("sign seed", keys.user_id, keys.version))
    return MLDSA44PrivateKey.from_seed_bytes(seed).sign(signed_bytes(aad, ciphertext))


def verify(keys, signature, aad, ciphertext):
    MLDSA44PublicKey.from_public_bytes(keys.sign_public).verify(signature, signed_bytes(aad, ciphertext))
