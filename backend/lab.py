import os
from collections import defaultdict
from statistics import median
from time import perf_counter_ns

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa, mlkem, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

from .crypto import seal, unseal


def benchmark(runs):
    measurements = defaultdict(list)
    message = b"QuantumShield laboratory" * 171

    def timed(algorithm, operation, function, *arguments):
        start = perf_counter_ns()
        result = function(*arguments)
        measurements[algorithm, operation].append((perf_counter_ns() - start) / 1000)
        return result

    sizes = {}
    for _ in range(runs):
        name = "ML-KEM-768"
        receiver = timed(name, "Key generation", mlkem.MLKEM768PrivateKey.generate)
        public = receiver.public_key()
        secret, capsule = timed(name, "Encapsulate", public.encapsulate)
        if timed(name, "Decapsulate", receiver.decapsulate, capsule) != secret:
            raise RuntimeError("ML-KEM shared secret mismatch.")
        sizes[name] = {"public_key": len(public.public_bytes_raw()), "capsule": len(capsule)}

        name = "X25519"
        peer = x25519.X25519PrivateKey.generate()
        local = timed(name, "Key generation", x25519.X25519PrivateKey.generate)
        peer_public, local_public = peer.public_key(), local.public_key()
        if timed(name, "Exchange (one side)", local.exchange, peer_public) != peer.exchange(local_public):
            raise RuntimeError("X25519 shared secret mismatch.")
        sizes[name] = {"public_key": len(local_public.public_bytes_raw())}

        for name, algorithm in [("ML-DSA-44", mldsa.MLDSA44PrivateKey), ("Ed25519", ed25519.Ed25519PrivateKey)]:
            signer = timed(name, "Key generation", algorithm.generate)
            signature = timed(name, "Sign", signer.sign, message)
            public = signer.public_key()
            timed(name, "Verify", public.verify, signature, message)
            sizes[name] = {"public_key": len(public.public_bytes_raw()), "signature": len(signature)}

        for name, algorithm in [("AES-256-GCM", AESGCM), ("ChaCha20-Poly1305", ChaCha20Poly1305)]:
            cipher = algorithm(os.urandom(32))
            nonce = os.urandom(12)
            ciphertext = timed(name, "Encrypt", cipher.encrypt, nonce, message, b"QS lab")
            if timed(name, "Decrypt", cipher.decrypt, nonce, ciphertext, b"QS lab") != message:
                raise RuntimeError("Bulk round trip failed.")

    key = AESGCM.generate_key(bit_length=256)
    sealed = seal(key, message, b"lab")
    try:
        unseal(key, sealed[:-1] + bytes([sealed[-1] ^ 1]), b"lab")
    except InvalidTag:
        tamper = True
    else:
        tamper = False
    return {"runs": runs, "message_bytes": len(message), "tamper_rejected": tamper, "sizes": sizes,
            "measurements": [{"algorithm": algorithm, "operation": operation, "min_us": round(min(samples), 3),
                              "median_us": round(median(samples), 3), "max_us": round(max(samples), 3)}
                             for (algorithm, operation), samples in measurements.items()]}
