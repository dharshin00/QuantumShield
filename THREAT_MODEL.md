# Threat model

## Assets and assumptions

Protected assets include file contents, account credentials, session tokens, per-file data encryption keys, private key seeds, share permissions and audit records. The browser and server are in the plaintext path. The database stores encrypted files and sealed private seeds alongside public keys, access policy, opaque session digests and plaintext file and account metadata. The application server and its runtime environment are trusted. An HTTPS deployment requires a trusted TLS termination point, and the frontend and API are intended to share an origin.

## Adversaries and controls

| Adversary | Control | Exposure that remains |
|---|---|---|
| Database snapshot reader without the master key | AES-GCM protects private seeds, file contents and wrapped data keys. Argon2id hashes passwords. Session tokens are high-entropy values stored as SHA-256 digests. | Filename, size, usage and relationship metadata remain visible. Weak passwords remain vulnerable to offline guessing. |
| Registered account guessing file identifiers | Owner and active-grant checks gate file access. Revocation, expiration and rejected requests are audited. | A recipient can save a file it was authorized to download. In-flight requests can finish after revocation. |
| Browser origin or script attacker | Strict SameSite HTTP-only sessions, a mutation header plus restricted CORS, a restrictive content security policy in the Compose web server, and attachment-only download headers. | A same-origin script compromise or hostile browser extension can act as the victim. Local HTTP is for loopback development only. |
| Online password guesser | Bounded per-process registration and login throttles, per-handle login throttles, Argon2id and uniform login failures. | A guessed handle can be throttled for up to a minute. Behind the bundled proxy, the source-address bucket is shared. |
| Payload or metadata tamperer | AES-GCM authenticates file and grant context. ML-DSA checks the file envelope before release, and integrity failures are audited. | Database write access can alter access-policy fields such as expiration, tamper with the directory, rewrite audit records or roll back valid records. |
| Harvest-now, decrypt-later collector | ML-KEM-768 and AES-256-GCM protect the stored file envelope with ML-DSA-44 for signing. | Transport confidentiality depends on TLS configuration. Conventional TLS session capture and eventual server/master-key compromise are outside this storage guarantee. |

## Key lifecycle

The master key is injected through the environment. Losing it makes existing sealed key material irrecoverable. Back up the database and master key separately, and protect access to both. Rotation creates a new user key version for new operations and retains earlier keysets for historical files and grants. Master-key rewrapping, external KMS, automated key retirement, secure deletion of backups and forward secrecy are outside the current implementation.

The server hosts the key directory. Compare a fingerprint transferred through a trusted independent channel. The QR card contains a handle, key version and fingerprint. It contains no private material. A server compromise can read or alter plaintext, private seeds, directory keys and audit data, and a database compromise with the master key defeats ciphertext protection.

## Operational limits

File signatures and MIME checks provide format screening and cryptographic integrity. They do not scan for malware. The application uses finite in-memory buffers, process-local throttling, database-backed ciphertext storage and a single service instance. Add ingress limits, durable centralized throttling, audit retention and external protected logging before broader use. This project has no third-party security review.
