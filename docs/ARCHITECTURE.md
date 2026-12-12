# QuantumShield architecture

```mermaid
flowchart LR
    Browser["React browser workspace"] -->|"Same-origin HTTP locally or HTTPS"| Edge["Nginx web and API proxy"]
    Edge -->|"Private Compose network"| API["FastAPI authentication, vault and laboratory"]
    Secrets["Operator-managed master key"] --> API
    API -->|"SQLAlchemy and parameterized queries"| DB[("PostgreSQL encrypted blobs and access policy")]
    API --> Crypto["PyCA cryptography and OpenSSL"]
```

FastAPI is the cryptographic endpoint. It receives plaintext on upload, decrypts authenticated envelopes for authorized downloads, and opens private key seeds under an externally supplied master key. Browser-to-server transfer security depends on the deployment's TLS configuration. PyCA cryptography 48.0.1 provides both required post-quantum primitives in the OpenSSL-backed wheels. [PyCA cryptography release notes](https://cryptography.io/en/48.0.0/changelog/)

## Envelope

```mermaid
sequenceDiagram
    participant O as Owner
    participant S as API
    participant D as Database
    participant R as Recipient
    O->>S: Upload plaintext over authenticated session
    S->>S: Generate file key, encrypt and sign envelope
    S->>D: Store ciphertext, signature and owner key wrap
    O->>S: Share with verified recipient fingerprint
    S->>S: Verify signature, open owner wrap and encapsulate to recipient
    S->>D: Store recipient envelope with expiry
    R->>S: Request authenticated download
    S->>D: Resolve live grant and required key versions
    S->>S: Verify signature, unwrap file key and authenticate ciphertext
    S-->>R: Verified plaintext attachment
```

The initial suite identifier is `QS1/ML-KEM-768/ML-DSA-44/AES-256-GCM/HKDF-SHA-256`.

- Each upload generates a 256-bit file key. AES-GCM uses a fresh random 96-bit nonce and authenticates the suite, file ID, owner ID, filename, media type, creation time, size and signing version using a fixed-order JSON array.
- The uploader's active ML-DSA-44 key signs the domain-separated file context and SHA-256 digest of the nonce-prefixed ciphertext. The server verifies this signature before opening a file or rewrapping its file key.
- ML-KEM-768 produces a fresh shared secret and a capsule for every owner or recipient grant. HKDF-SHA-256 uses the capsule hash as salt and a context binding the suite, file ID, grant ID, recipient ID and version. AES-GCM wraps the file key with that context and an independent nonce.
- AES-GCM seals private key seeds with the runtime master key and binds each seed to its algorithm role, account ID and version. The directory supplies versioned public keys. A fingerprint binds the account ID, version and both fixed-length public keys.
- Grants enforce expiry and revocation in the API. Revocation cannot erase plaintext or keys a recipient already obtained. Old key versions are retained for historical access.

## Schema

| Table | Records |
|---|---|
| accounts | Account UUID, unique handle, Argon2id hash, role, current key version and quota counter |
| sessions | SHA-256 digest of random session token, account UUID, expiration |
| keysets | Composite account/version key, public keys and separately sealed private seeds |
| vault_files | UUID, owner, metadata, suite, signing version, ciphertext and signature |
| grants | UUID, file and recipient IDs, key version, capsule, wrapped key, expiration and revocation |
| audit | Sequential event ID, timestamp, event, optional actor, subject and resource UUIDs |

File deletion cascades to key grants and frees the owner's quota. Security event history persists independently of file rows. Share history in the sharing view covers existing files. Account write locks serialize quota and owner mutations in PostgreSQL. SQLite serializes writers and is intended for local development.

## API

All paths are under `/api`. State changes require `X-QS-Request: 1`; protected endpoints use the HTTP-only session cookie.

| Method and path | Use |
|---|---|
| GET /health | Database and application readiness |
| POST /register, /login, /logout | Registration and sessions |
| GET /me, /overview | Current account and workspace totals |
| POST /me/password | Verify current password, change it and invalidate sessions |
| GET /keys, /keys/qr, /directory/{handle} | Public key versions, QR fingerprint card and key lookup |
| POST /keys/rotate | Activate new keys |
| GET /files | List owned files |
| POST /files?name= | Encrypt and save binary request body |
| GET /files/{id}/download | Serve verified authorized attachment |
| DELETE /files/{id} | Delete owned file |
| POST /files/{id}/shares | Issue recipient grant by handle, verified fingerprint and hours |
| GET /shares | List incoming and outgoing grants |
| DELETE /shares/{id} | Revoke an outgoing grant |
| GET /audit | Filter by exact event_type, search with event_name and paginate with before |
| GET /admin | Operator-only totals and event counts |
| POST /lab?runs= | Measure 3–50 runs of each operation |

The lab compares algorithms within key establishment, digital signatures and bulk encryption. X25519 reports one side of a Diffie–Hellman exchange, so its timing is labeled separately from ML-KEM's encapsulation and decapsulation. See [measured results](../TEST_REPORT.md).

The overview, vault, sharing, newest audit page and administration views refresh their existing API reads every three seconds while visible. The activity views show the last successful refresh time and preserve the last valid response on a temporary failure. Audit rows come from committed database records. Members see records involving their account, and administrators see all records. The exact event filter preserves that same access scope.
