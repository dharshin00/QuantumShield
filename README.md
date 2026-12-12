# QuantumShield

QuantumShield is a server-managed encrypted file vault. It combines post-quantum recipient key establishment and signing with authenticated file encryption. The workspace includes file uploads and downloads, expiring and revocable shares, fingerprint QR cards, key rotation, audit search, an operator dashboard and a laboratory that runs real cryptographic operations.

Sensitive files often need confidentiality for longer than the deployment lifetime of a traditional public-key system. QuantumShield demonstrates how standardized post-quantum algorithms can protect stored file envelopes against harvest-now, decrypt-later collection of database ciphertext.

## Run with Docker Compose

Install Python 3.12 and start Docker with Compose. From this directory, generate a private local environment once.

```sh
python -m scripts.new_env
docker compose up --build
```

Open [the local workspace](http://127.0.0.1:8080). The Compose startup applies Alembic migrations before starting the API. Nginx proxies the same-origin API and exposes only a loopback port. Generated configuration enables HTTP cookies for this local setup. Treat the generated `.env` as sensitive and retain the master key with your recovery plan.

Use `docker compose stop` to stop the services while retaining the database. For an HTTPS deployment, configure TLS termination, use `QS_INSECURE_HTTP=0` and review the [threat model](THREAT_MODEL.md).

## Run without Docker

Create and activate a Python 3.12 venv with `python -m venv .venv` and the activation script for your shell. From the project root, start the SQLite development API.

```sh
python -m pip install -r backend/requirements-test.txt
python -m scripts.dev_api
```

In a second terminal, use Node 24.

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open [the Vite workspace](http://127.0.0.1:5173). The database and its development encryption key persist in `.runtime/`. Keep both files together for local recovery.

## Demonstration

1. Register two accounts using separate browser profiles and sign in.
2. As the first account, upload a UTF-8 text file. Download it from **File vault** and compare it with the original.
3. Open **QR exchange** as the second account. Transfer its fingerprint or the text obtained by scanning the QR card over a trusted channel.
4. As the first account, verify the recipient through **QR exchange** and use the verified fingerprint in **Shared files**. Set a lifetime from 1 to 720 hours.
5. Download through **Shared files** as the recipient. Revoke the share as the owner and refresh the recipient's view to confirm access has ended.
6. Rotate either user's keyset. Historical files and grants continue to use the recorded key versions.
7. Run the **Cryptography laboratory** and inspect the **Security audit log**.

For an operator dashboard demo, register an account first and promote it from the local operator shell.

```sh
docker compose exec api python -m scripts.promote_admin your-handle
```

For the SQLite setup, set `QS_DATABASE_URL=sqlite:///.runtime/local.db` in your shell and run `python -m scripts.promote_admin your-handle`. Refresh the browser after promotion. The live smoke script creates randomly named disposable accounts and removes its test file. Run it from the project root against a disposable deployment with `python -m scripts.smoke http://127.0.0.1:8080` or substitute port 5173.

## Verification and architecture

From the project root, run `python -m pytest -q`. For PostgreSQL, set `QS_TEST_DATABASE_URL` to a fresh, disposable PostgreSQL database with a name ending in `_test`. The test suite applies and rolls back its schema. From `frontend/`, run `npm test` and `npm run build`. GitHub Actions defines a PostgreSQL test job and a frontend build and test job.

- [Architecture, schema and API](docs/ARCHITECTURE.md)
- [Threat model](THREAT_MODEL.md)
- [Test report and measured benchmark](TEST_REPORT.md)
- [Portfolio and interview material](PORTFOLIO.md)
- [Security reporting](SECURITY.md)
- [Licensing status](LICENSE.md)
