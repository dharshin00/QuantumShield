import os

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend import main
from backend.models import Account, Grant, LoginSession, VaultFile

CSRF = {"X-QS-Request": "1"}
UPLOAD = {**CSRF, "Content-Type": "application/octet-stream"}
PASSWORD = "a-long random test passphrase"
MESSAGE = b"an integration fixture for the encrypted vault"


@pytest.fixture
def env(tmp_path, monkeypatch):
    postgres = os.getenv("QS_TEST_DATABASE_URL")
    if postgres and not (make_url(postgres).database or "").endswith("_test"):
        pytest.fail("QS_TEST_DATABASE_URL must point to a disposable database ending in _test.")
    url = postgres or f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("QS_DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = main.db_engine(url)
    app = main.create_app(url, bytes(range(32)), secure=True)
    with (TestClient(app, base_url="https://testserver") as alice,
          TestClient(app, base_url="https://testserver") as bob):
        yield alice, bob, engine
    engine.dispose()
    if postgres:
        command.downgrade(config, "base")


def login(client, name, password=PASSWORD):
    return client.post("/api/login", headers=CSRF, json={"handle": name, "password": password})


def register(client, name):
    assert client.post("/api/register", headers=CSRF, json={"handle": name, "password": PASSWORD}).status_code == 201
    assert login(client, name).status_code == 200


def upload(client, name="notes.txt", body=MESSAGE):
    return client.post("/api/files", params={"name": name}, content=body, headers=UPLOAD)


def test_session_password_and_admin(env):
    alice, _, engine = env
    assert alice.get("/api/health").json() == {"status": "ok"}
    assert alice.get("/api/me").status_code == 401
    assert alice.post("/api/register", json={"handle": "alice", "password": PASSWORD}).status_code == 403
    assert alice.post("/api/register", headers=CSRF, json={"handle": "alice", "password": "weak"}).status_code == 422
    register(alice, "alice")
    assert alice.post("/api/register", headers=CSRF, json={"handle": "alice", "password": PASSWORD}).status_code == 409
    assert alice.get("/api/admin").status_code == 403
    assert login(alice, "alice", "incorrect test password").status_code == 401
    cookie = login(alice, "alice").headers["set-cookie"]
    assert "__Host-qs_session" in cookie and "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    with Session(engine) as db:
        account = db.scalar(select(Account))
        assert account.password_hash.startswith("$argon2id$")
        assert PasswordHasher().verify(account.password_hash, PASSWORD)
        account.role = "admin"
        db.commit()
    assert alice.get("/api/admin").json()["accounts"] == 1
    assert alice.get("/api/audit", params={"event_name": "login_failed"}).json()[0]["event"] == "login_failed"
    sign_ins = alice.get("/api/audit", params={"event_type": "login"}).json()
    assert len(sign_ins) == 2
    assert all(row["event"] == "login" and row["actor_handle"] == "alice" for row in sign_ins)
    with Session(engine) as db:
        session = db.scalar(select(LoginSession))
        session.expires = main.now()
        db.commit()
    assert alice.get("/api/me").status_code == 401
    assert login(alice, "alice").status_code == 200
    assert alice.post("/api/logout", headers=CSRF).status_code == 204
    assert alice.get("/api/me").status_code == 401
    with Session(engine) as db:
        assert db.scalar(select(LoginSession)) is None


def test_vault_sharing_expiration_revocation_and_rotation(env):
    alice, bob, engine = env
    register(alice, "alice")
    register(bob, "bob")
    response = upload(alice)
    assert response.status_code == 201, response.text
    file_id = response.json()["id"]
    path = f"/api/files/{file_id}"
    assert alice.get(path + "/download").content == MESSAGE
    assert bob.get(path + "/download").status_code == 404
    assert bob.delete(path, headers=CSRF).status_code == 404
    assert bob.get("/api/files").json() == []
    directory = alice.get("/api/directory/bob").json()
    assert bob.get("/api/keys/qr").headers["content-type"].startswith("image/svg+xml")
    payload = {"handle": "bob", "fingerprint": "0" * 64, "hours": 1}
    assert alice.post(path + "/shares", headers=CSRF, json=payload).status_code == 409
    payload["fingerprint"] = directory["fingerprint"]
    issued = alice.post(path + "/shares", headers=CSRF, json=payload)
    assert issued.status_code == 201, issued.text
    share_id = issued.json()["id"]
    assert bob.get(path + "/download").content == MESSAGE
    assert bob.delete(f"/api/shares/{share_id}", headers=CSRF).status_code == 404
    assert bob.get("/api/shares").json()[0]["active"]
    activity = bob.get("/api/audit", params={"event_type": "share_created"}).json()
    assert [(row["actor_handle"], row["subject_handle"], row["resource"]) for row in activity] == [
        ("alice", "bob", file_id),
    ]
    assert bob.get("/api/audit", params={"event_type": "file_uploaded"}).json() == []
    with Session(engine) as db:
        item = db.get(VaultFile, file_id)
        assert MESSAGE not in item.encrypted
        grant = db.get(Grant, share_id)
        grant.expires = main.now()
        db.commit()
    assert bob.get(path + "/download").status_code == 404
    second_id = alice.post(path + "/shares", headers=CSRF, json=payload).json()["id"]
    assert bob.post("/api/keys/rotate", headers=CSRF).status_code == 201
    assert alice.post("/api/keys/rotate", headers=CSRF).status_code == 201
    assert alice.get(path + "/download").content == MESSAGE
    assert bob.get(path + "/download").content == MESSAGE
    assert alice.delete(f"/api/shares/{second_id}", headers=CSRF).status_code == 204
    assert bob.get(path + "/download").status_code == 404
    assert len(bob.get("/api/shares").json()) == 2
    assert alice.get("/api/overview").json()["used_bytes"] == len(MESSAGE)
    assert alice.delete(path, headers=CSRF).status_code == 204
    assert alice.get("/api/overview").json()["used_bytes"] == 0
    with Session(engine) as db:
        assert db.get(Grant, second_id) is None
    assert alice.get("/api/audit", params={"event_name": "share"}).json()[0]["event"] == "share_revoked"


def test_upload_validation_tamper_quota_and_audit_isolation(env, monkeypatch):
    alice, bob, engine = env
    register(alice, "alice")
    register(bob, "bob")
    for name in ("../bad.txt", "C:\\a.txt", "CON.txt", "<script>.txt", "a..txt"):
        assert upload(alice, name).status_code == 422
    assert upload(alice, "payload.exe").status_code == 415
    assert upload(alice, "claim.pdf").status_code == 415
    assert upload(alice, body=b"").status_code == 422
    assert upload(alice, body=b"a" * (main.FILE_LIMIT + 1)).status_code == 413
    monkeypatch.setattr(main, "QUOTA", len(MESSAGE))
    file_id = upload(alice).json()["id"]
    assert upload(alice, "more.txt").status_code == 409
    with Session(engine) as db:
        item = db.get(VaultFile, file_id)
        item.encrypted = item.encrypted[:-1] + bytes([item.encrypted[-1] ^ 1])
        db.commit()
    response = alice.get(f"/api/files/{file_id}/download")
    assert response.status_code == 409
    assert MESSAGE not in response.content
    assert len(alice.get("/api/audit", params={"event_name": "integrity_failure"}).json()) == 1
    assert bob.get("/api/audit", params={"event_name": "integrity_failure"}).json() == []
    assert alice.post("/api/lab?runs=3", headers=CSRF).json()["tamper_rejected"]


def test_login_rate_limit(env):
    alice, _, _ = env
    for _ in range(8):
        assert login(alice, "unknown").status_code == 401
    response = login(alice, "unknown")
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_password_change_revokes_all_sessions(env):
    alice, second_browser, _ = env
    register(alice, "alice")
    assert login(second_browser, "alice").status_code == 200
    values = {"current_password": "an incorrect passphrase", "new_password": "my new test password"}
    assert alice.post("/api/me/password", headers=CSRF, json=values).status_code == 401
    values["current_password"] = PASSWORD
    assert alice.post("/api/me/password", headers=CSRF, json=values).status_code == 204
    assert alice.get("/api/me").status_code == 401
    assert second_browser.get("/api/me").status_code == 401
    assert login(alice, "alice").status_code == 401
    assert login(alice, "alice", values["new_password"]).status_code == 200


def test_postgres_migration_if_configured(env):
    _, _, engine = env
    if engine.dialect.name != "postgresql":
        pytest.skip("Run with QS_TEST_DATABASE_URL for a disposable PostgreSQL database.")
    with engine.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0001"
