# QuantumShield test report

Executed 12 December 2026 on Windows with Python 3.12.13, Node 24.16.0 and Chrome 159.

| Check | Observed result |
|---|---|
| Pytest on SQLite | 8 passed. The PostgreSQL-only migration assertion was skipped in this run. |
| Pytest on PostgreSQL 15 | 9 passed against an isolated loopback container, including migration revision verification. The disposable container was stopped after the run. |
| Frontend Vitest | 3 passed. Covered login and dashboard metrics, binary upload, and API errors. |
| Frontend production build | TypeScript and Vite passed. |
| npm audit | Reported zero known vulnerabilities after updating affected dependencies. |
| Alembic | SQLite upgrade and schema drift check passed. Alembic generated PostgreSQL migration SQL with binary columns mapped to BYTEA. |
| Native live HTTP smoke test | Passed through the Vite proxy and real FastAPI backend. Covered registration, login, upload, exact plaintext recovery, sharing, denied access, revocation, benchmark and logout. |
| Chrome desktop and mobile | Verified 1440 px and 390 px viewports. Registered two accounts, signed in, uploaded a file, loaded the QR card, shared and downloaded byte-identical data, revoked the share, ran the lab and signed out. |
| Docker Compose with PostgreSQL 17 | The API and web images built, and all three services reached readiness. The live HTTP smoke test and Chrome workflow both passed through Nginx at port 8080. |

The Pytest integration suite checks Argon2id password verification, cookie attributes, expiration, logout, password-change session invalidation, administrator role gating, SQLite or PostgreSQL operations, quota, filename and content validation, ACL isolation, grant expiration, grant revocation, historical key compatibility, integrity failure auditing and throttling. The underlying cryptography tests check actual ML-KEM shared-secret agreement, authenticated wrapping, wrong-key rejection, invalid signature rejection, modified ciphertext rejection and context binding.

## Dashboard and live audit update

The production build and all four Vitest tests passed. The latest SQLite run passed eight tests and skipped the PostgreSQL-only migration assertion. Chrome against the updated Compose deployment verified that an uploaded file changed the vault total and activity feed, a recipient saw a share appear and then become revoked, and a denied download appeared in the reader's filtered audit view. No manual refresh was used. The member audit view omitted the other account's upload.

## Measured cryptography benchmark

This 25-iteration run used a 4,104-byte input and the local PyCA cryptography 48.0.1 wheel. Times are microseconds and include Python call overhead. Each row reports the observed median. The lab additionally returns the minimum and maximum for each operation.

| Purpose | Algorithm | Operation | Median μs |
|---|---|---|---:|
| Key establishment | ML-KEM-768 | Key generation | 300.3 |
| Key establishment | ML-KEM-768 | Encapsulation | 74.8 |
| Key establishment | ML-KEM-768 | Decapsulation | 114.9 |
| Key establishment | X25519 | Key generation | 56.6 |
| Key establishment | X25519 | Exchange on one side | 48.7 |
| Digital signatures | ML-DSA-44 | Key generation | 159.3 |
| Digital signatures | ML-DSA-44 | Sign | 524.8 |
| Digital signatures | ML-DSA-44 | Verify | 151.2 |
| Digital signatures | Ed25519 | Key generation | 51.5 |
| Digital signatures | Ed25519 | Sign | 65.6 |
| Digital signatures | Ed25519 | Verify | 151.8 |
| Bulk encryption | AES-256-GCM | Encrypt | 6.7 |
| Bulk encryption | AES-256-GCM | Decrypt | 5.7 |
| Bulk encryption | ChaCha20-Poly1305 | Encrypt | 8.4 |
| Bulk encryption | ChaCha20-Poly1305 | Decrypt | 7.2 |

ML-KEM-768 produced a 1,184-byte public key and a 1,088-byte capsule. ML-DSA-44 produced a 1,312-byte public key and a 2,420-byte signature. X25519 produced a 32-byte public key. Ed25519 produced a 32-byte public key and a 64-byte signature. The lab's modified AES-GCM ciphertext was rejected. Timings vary by machine, crypto backend, scheduler and warm-up state.
