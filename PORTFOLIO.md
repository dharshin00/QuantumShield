# QuantumShield portfolio notes

QuantumShield is a full-stack, server-managed file vault that demonstrates standardized post-quantum key establishment and signing. The app supports upload, download, expiring and revocable sharing, fingerprint verification, audit search and a live cryptography benchmark.

**Stack** React, TypeScript, Vite, Tailwind CSS, FastAPI, SQLAlchemy, Alembic, PostgreSQL, PyCA cryptography, Argon2id, Docker Compose, Pytest, Vitest and GitHub Actions. SQLite is available for local development.

**Verified behavior** See the [test report](TEST_REPORT.md) for the executed checks and environment.

## Résumé bullets

- Built a secure file vault with per-file AES-256-GCM keys, recipient-specific ML-KEM-768 envelopes and ML-DSA-44 signatures.
- Implemented time-bounded and revocable grants, versioned key rotation, fingerprint verification, Argon2id authentication and searchable audit events.
- Added repeatable cryptographic benchmarks and integration tests for authorized sharing, access denial, expiration, revocation and corrupted ciphertext.

## LinkedIn announcement draft

I built QuantumShield, a portfolio project that explores what post-quantum protection looks like in a full-stack file vault. It uses ML-KEM-768 for recipient-specific key establishment, ML-DSA-44 for signing file envelopes and AES-256-GCM for file encryption. The built-in laboratory runs each operation and measures its latency. I also documented the trade-offs of server-managed keys, which let the service administer sharing while making the server part of the confidentiality boundary.

## Interview questions

1. Why does each file need a random data key independently of each recipient's ML-KEM envelope?
2. How do the file and grant contexts prevent accidental or malicious substitution?
3. What does an expired or revoked grant prevent once a recipient has downloaded a copy?
4. How can key rotation preserve access to files signed and shared with historical keys?
5. Which secrets or metadata could a database-only compromise expose, and what changes if the master key is stolen?
6. Why does the lab report X25519 exchange separately from encapsulation and decapsulation?
7. Which changes would move the cryptographic endpoint into the browser?
