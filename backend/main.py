import base64
import hashlib
import hmac
import io
import os
import re
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated
from urllib.parse import quote
from uuid import UUID, uuid4

import qrcode
from qrcode.image.svg import SvgPathImage
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import create_engine, delete, event, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, undefer

from . import crypto
from .lab import benchmark
from .models import Account, Audit, Grant, Keyset, LoginSession, VaultFile

FILE_LIMIT = 10 * 1024 * 1024
QUOTA = 100 * 1024 * 1024
SESSION_SECONDS = 8 * 3600
TYPES = {
    "txt": "text/plain", "csv": "text/csv", "pdf": "application/pdf",
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
}
Handle = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{2,31}$")]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Fingerprint = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Credentials(BaseModel):
    handle: Handle
    password: Password


class ShareRequest(BaseModel):
    handle: Handle
    fingerprint: Fingerprint
    hours: int = Field(ge=1, le=720)


class PasswordChange(BaseModel):
    current_password: Password
    new_password: Password


def now():
    return int(time.time())


def uid():
    return str(uuid4())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def file_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,174}\.[A-Za-z]{2,4}", value):
        raise HTTPException(422, "Use a simple filename with an allowed extension.")
    if ".." in value or value.split(".")[0].strip().upper() in {
        "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        raise HTTPException(422, "Reserved filename.")
    extension = value.rsplit(".", 1)[1].lower()
    if extension not in TYPES:
        raise HTTPException(415, "Allowed formats are TXT, CSV, PDF, PNG and JPEG.")
    return TYPES[extension]


def validate_contents(media, data):
    signatures = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}
    if media in signatures:
        if not data.startswith(signatures[media]):
            raise HTTPException(415, "File contents do not match the extension.")
    else:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(415, "Text uploads must use UTF-8.") from None
        if b"\x00" in data:
            raise HTTPException(415, "Text uploads cannot contain null bytes.")


class RateLimiter:
    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = Lock()

    def check(self, key, limit):
        stamp = time.monotonic()
        with self.lock:
            for tracked in list(self.hits):
                bucket = self.hits[tracked]
                while bucket and bucket[0] <= stamp - 60:
                    bucket.popleft()
                if not bucket:
                    del self.hits[tracked]
            if key not in self.hits and len(self.hits) >= 4096:
                raise HTTPException(429, "Too many requests.")
            if len(self.hits[key]) >= limit:
                raise HTTPException(429, "Too many requests.", headers={"Retry-After": "60"})
            self.hits[key].append(stamp)


def db_engine(url):
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine


def create_app(url, master, secure=True, origins=()):
    if len(master) != 32:
        raise ValueError("QS_MASTER_KEY must decode to exactly 32 bytes.")
    engine = db_engine(url)
    password_hasher = PasswordHasher()
    dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))
    limiter = RateLimiter()
    cookie = "__Host-qs_session" if secure else "qs_session"

    @asynccontextmanager
    async def lifespan(_):
        await run_in_threadpool(crypto.key_material, master, "startup-test", 1)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="QuantumShield", lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url=None)
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(origins), allow_credentials=True,
                           allow_methods=["GET", "POST", "DELETE"], allow_headers=["X-QS-Request", "Content-Type"])

    @app.middleware("http")
    async def headers(request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.headers.get("X-QS-Request") != "1":
            response = JSONResponse({"detail": "Missing request verification header."}, status_code=403)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; sandbox"
        return response

    @app.exception_handler(422)
    async def invalid_input(_, exc):
        detail = getattr(exc, "detail", "Input validation failed.")
        return JSONResponse({"detail": detail}, status_code=422)

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def request_validation(_, _exc):
        return JSONResponse({"detail": "Invalid or missing input."}, status_code=422)

    def database():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    DB = Annotated[Session, Depends(database)]

    def record(db, name, actor=None, resource=None, subject=None):
        db.add(Audit(at=now(), actor=actor, subject=subject, event=name, resource=resource))

    def current(request: Request, db: DB):
        token = request.cookies.get(cookie, "")
        session = db.get(LoginSession, digest(token)) if len(token) == 43 else None
        user = db.get(Account, session.user_id) if session and session.expires > now() else None
        if user is None:
            raise HTTPException(401, "Sign in to continue.")
        return user

    User = Annotated[Account, Depends(current)]

    def admin(user: User):
        if user.role != "admin":
            raise HTTPException(403, "Administrator access required.")

    def limit(request, action, count):
        limiter.check((action, request.client.host if request.client else "unknown"), count)

    def account_info(user):
        return {"id": user.id, "handle": user.handle, "role": user.role,
                "key_version": user.key_version, "used_bytes": user.used_bytes, "quota": QUOTA}

    def lock_account(db, user):
        db.execute(update(Account).where(Account.id == user.id).values(used_bytes=Account.used_bytes))
        db.refresh(user)

    def directory(db, user, version=None):
        keys = db.get(Keyset, (user.id, version if version is not None else user.key_version))
        return {"id": user.id, "handle": user.handle, "version": keys.version, "suite": crypto.SUITE,
                "fingerprint": crypto.fingerprint(keys),
                "kem_public": base64.b64encode(keys.kem_public).decode(),
                "sign_public": base64.b64encode(keys.sign_public).decode()}

    def grant_for(db, file_id, user_id):
        return db.scalar(select(Grant).where(
            Grant.file_id == file_id, Grant.recipient == user_id, Grant.revoked.is_(None),
            or_(Grant.expires.is_(None), Grant.expires > now()),
        ).order_by(Grant.issued.desc(), Grant.id.desc()).limit(1))

    def missing(db, user, file_id):
        try:
            resource = str(UUID(file_id))
        except ValueError:
            resource = None
        record(db, "access_denied", user.id, resource)
        db.commit()
        raise HTTPException(404, "File or grant unavailable.")

    def storage_failure(db, user, file_id):
        record(db, "integrity_failure", user.id, file_id)
        db.commit()
        raise HTTPException(409, "Stored data failed cryptographic verification.")

    def owner_file(db, user, file_id):
        item = db.get(VaultFile, file_id)
        if item is None or item.owner != user.id:
            missing(db, user, file_id)
        return item

    def file_info(item):
        return {"id": item.id, "name": item.name, "size": item.size, "created": item.created,
                "media_type": item.media_type, "suite": item.suite}

    def new_grant(db, item, keys, dek, expires):
        grant_id = uid()
        capsule, wrapped = crypto.wrap(keys, dek, item.id, grant_id)
        grant = Grant(id=grant_id, file_id=item.id, recipient=keys.user_id, key_version=keys.version,
                      issued=now(), expires=expires, capsule=capsule, wrapped=wrapped)
        db.add(grant)
        return grant

    @app.get("/api/health")
    def health(db: DB):
        db.execute(text("SELECT 1 FROM accounts LIMIT 1"))
        return {"status": "ok"}

    @app.post("/api/register", status_code=201)
    def register(values: Credentials, request: Request, db: DB):
        limit(request, "registration", 5)
        user = Account(id=uid(), handle=values.handle, password_hash=password_hasher.hash(values.password))
        db.add(user)
        try:
            db.flush()
            db.add(Keyset(user_id=user.id, version=1, **crypto.key_material(master, user.id, 1)))
            record(db, "registration", user.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Handle unavailable.") from None
        return account_info(user)

    @app.post("/api/login")
    def login(values: Credentials, request: Request, response: Response, db: DB):
        limit(request, "login", 12)
        limiter.check(("handle", values.handle), 8)
        user = db.scalar(select(Account).where(Account.handle == values.handle))
        try:
            matches = password_hasher.verify(user.password_hash if user else dummy_hash, values.password)
        except VerifyMismatchError:
            matches = False
        if user is None or not matches:
            record(db, "login_failed", user.id if user else None)
            db.commit()
            raise HTTPException(401, "Invalid handle or password.")
        verified_hash = user.password_hash
        lock_account(db, user)
        if user.password_hash != verified_hash:
            record(db, "login_failed", user.id)
            db.commit()
            raise HTTPException(401, "Invalid handle or password.")
        if password_hasher.check_needs_rehash(user.password_hash):
            user.password_hash = password_hasher.hash(values.password)
        old_token = request.cookies.get(cookie, "")
        old_session = db.get(LoginSession, digest(old_token)) if len(old_token) == 43 else None
        if old_session is not None:
            db.delete(old_session)
        token = secrets.token_urlsafe(32)
        db.add(LoginSession(digest=digest(token), user_id=user.id, expires=now() + SESSION_SECONDS))
        record(db, "login", user.id)
        db.commit()
        response.set_cookie(cookie, token, max_age=SESSION_SECONDS, httponly=True, secure=secure, samesite="strict")
        return account_info(user)

    @app.post("/api/logout", status_code=204)
    def logout(request: Request, db: DB):
        token = request.cookies.get(cookie, "")
        stored = db.get(LoginSession, digest(token)) if len(token) == 43 else None
        if stored:
            record(db, "logout", stored.user_id)
            db.delete(stored)
            db.commit()
        response = Response(status_code=204)
        response.delete_cookie(cookie, httponly=True, secure=secure, samesite="strict")
        return response

    @app.get("/api/me")
    def me(user: User):
        return account_info(user)

    @app.post("/api/me/password", status_code=204)
    def change_password(values: PasswordChange, db: DB, user: User):
        limiter.check(("password_change", user.id), 5)
        lock_account(db, user)
        try:
            password_hasher.verify(user.password_hash, values.current_password)
        except VerifyMismatchError:
            record(db, "password_change_failed", user.id)
            db.commit()
            raise HTTPException(401, "Current password did not match.") from None
        if values.new_password == values.current_password:
            raise HTTPException(422, "Choose a different password.")
        user.password_hash = password_hasher.hash(values.new_password)
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        record(db, "password_changed", user.id)
        db.commit()
        response = Response(status_code=204)
        response.delete_cookie(cookie, httponly=True, secure=secure, samesite="strict")
        return response

    @app.get("/api/keys")
    def keys(db: DB, user: User):
        versions = db.scalars(select(Keyset.version).where(Keyset.user_id == user.id).order_by(Keyset.version.desc()))
        return [directory(db, user, version) for version in versions]

    @app.post("/api/keys/rotate", status_code=201)
    def rotate(request: Request, db: DB, user: User):
        limiter.check(("rotate", user.id), 3)
        lock_account(db, user)
        user.key_version += 1
        db.add(Keyset(user_id=user.id, version=user.key_version,
                      **crypto.key_material(master, user.id, user.key_version)))
        record(db, "keys_rotated", user.id)
        db.commit()
        return directory(db, user)

    @app.get("/api/directory/{handle}")
    def public_keys(handle: Handle, db: DB, user: User):
        recipient = db.scalar(select(Account).where(Account.handle == handle))
        if recipient is None:
            raise HTTPException(404, "Account unavailable.")
        return directory(db, recipient)

    @app.get("/api/keys/qr")
    def qr(db: DB, user: User, v: int | None = Query(None, ge=1)):
        if v is not None and v > user.key_version:
            raise HTTPException(404, "Key version unavailable.")
        card = directory(db, user, v)
        payload = f"quantumshield:v1:{card['handle']}:{card['version']}:{card['fingerprint']}"
        image = qrcode.make(payload, image_factory=SvgPathImage)
        output = io.BytesIO()
        image.save(output)
        return Response(output.getvalue(), media_type="image/svg+xml")

    @app.get("/api/files")
    def files(db: DB, user: User):
        items = db.scalars(select(VaultFile).where(VaultFile.owner == user.id).order_by(VaultFile.created.desc()))
        return [file_info(item) for item in items]

    def store(db, user, name, media, data):
        lock_account(db, user)
        if user.used_bytes + len(data) > QUOTA:
            raise HTTPException(409, "Storage quota exceeded.")
        item = VaultFile(id=uid(), owner=user.id, name=name, media_type=media, created=now(),
                         size=len(data), suite=crypto.SUITE, signing_version=user.key_version)
        keys = db.get(Keyset, (user.id, user.key_version))
        dek = AESGCM.generate_key(bit_length=256)
        item.encrypted = crypto.seal(dek, data, item.aad())
        item.signature = crypto.sign(master, keys, item.aad(), item.encrypted)
        db.add(item)
        db.flush()
        new_grant(db, item, keys, dek, None)
        user.used_bytes += len(data)
        record(db, "file_uploaded", user.id, item.id)
        db.commit()
        return file_info(item)

    @app.post("/api/files", status_code=201)
    async def upload(request: Request, db: DB, user: User, name: str = Query(max_length=180)):
        limiter.check(("upload", user.id), 12)
        media = file_name(name)
        if request.headers.get("Content-Type") != "application/octet-stream":
            raise HTTPException(415, "Send an octet-stream body.")
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > FILE_LIMIT:
                raise HTTPException(413, "Maximum upload size is 10 MiB.")
            data.extend(chunk)
        if not data:
            raise HTTPException(422, "The file is empty.")
        validate_contents(media, data)
        return await run_in_threadpool(store, db, user, name, media, bytes(data))

    def verified_dek(db, item, grant):
        if item.suite != crypto.SUITE:
            raise ValueError("Unsupported ciphertext suite.")
        if grant is None:
            raise ValueError("Missing key envelope.")
        signer = db.get(Keyset, (item.owner, item.signing_version))
        recipient = db.get(Keyset, (grant.recipient, grant.key_version))
        if signer is None or recipient is None:
            raise ValueError("Missing key version.")
        crypto.verify(signer, item.signature, item.aad(), item.encrypted)
        return crypto.unwrap(master, recipient, grant)

    @app.get("/api/files/{file_id}/download")
    def download(file_id: str, db: DB, user: User):
        grant = grant_for(db, file_id, user.id) if len(file_id) == 36 else None
        if grant is None:
            missing(db, user, file_id)
        item = db.get(VaultFile, file_id, options=[undefer(VaultFile.encrypted), undefer(VaultFile.signature)])
        if item is None:
            missing(db, user, file_id[:36])
        try:
            clear = crypto.unseal(verified_dek(db, item, grant), item.encrypted, item.aad())
        except (InvalidTag, InvalidSignature, ValueError):
            storage_failure(db, user, file_id)
        record(db, "file_downloaded", user.id, file_id)
        db.commit()
        return Response(clear, media_type="application/octet-stream",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(item.name)}"})

    @app.delete("/api/files/{file_id}", status_code=204)
    def delete_file(file_id: Annotated[str, StringConstraints(max_length=36)], db: DB, user: User):
        lock_account(db, user)
        item = owner_file(db, user, file_id)
        user.used_bytes -= item.size
        db.delete(item)
        record(db, "file_deleted", user.id, file_id)
        db.commit()

    @app.post("/api/files/{file_id}/shares", status_code=201)
    def share(file_id: Annotated[str, StringConstraints(max_length=36)], values: ShareRequest, db: DB, user: User):
        limiter.check(("share", user.id), 30)
        lock_account(db, user)
        item = owner_file(db, user, file_id)
        recipient = db.scalar(select(Account).where(Account.handle == values.handle))
        if recipient is None or recipient.id == user.id:
            raise HTTPException(422, "Choose another registered account.")
        keys = db.get(Keyset, (recipient.id, recipient.key_version))
        if not hmac.compare_digest(crypto.fingerprint(keys), values.fingerprint):
            raise HTTPException(409, "Fingerprint changed or did not match.")
        if grant_for(db, file_id, recipient.id):
            raise HTTPException(409, "Revoke the existing active share first.")
        owner_grant = grant_for(db, file_id, user.id)
        try:
            dek = verified_dek(db, item, owner_grant)
        except (InvalidTag, InvalidSignature, ValueError):
            storage_failure(db, user, file_id)
        grant = new_grant(db, item, keys, dek, now() + values.hours * 3600)
        record(db, "share_created", user.id, file_id, recipient.id)
        db.commit()
        return {"id": grant.id, "expires": grant.expires}

    @app.get("/api/shares")
    def shares(db: DB, user: User):
        query = select(Grant, VaultFile, Account.handle).join(VaultFile, Grant.file_id == VaultFile.id).join(
            Account, Grant.recipient == Account.id
        ).where(Grant.expires.is_not(None), or_(VaultFile.owner == user.id, Grant.recipient == user.id))
        return [dict(file_info(item), grant_id=grant.id, recipient=handle, outgoing=item.owner == user.id,
                     expires=grant.expires, revoked=grant.revoked,
                     active=grant.revoked is None and grant.expires > now())
                for grant, item, handle in db.execute(query.order_by(Grant.issued.desc()))]

    @app.delete("/api/shares/{grant_id}", status_code=204)
    def revoke(grant_id: Annotated[str, StringConstraints(max_length=36)], db: DB, user: User):
        lock_account(db, user)
        grant = db.get(Grant, grant_id)
        if grant is None or grant.expires is None:
            missing(db, user, grant_id)
        owner_file(db, user, grant.file_id)
        if grant.revoked is None:
            grant.revoked = now()
            record(db, "share_revoked", user.id, grant.file_id, grant.recipient)
            db.commit()

    @app.get("/api/audit")
    def audit(db: DB, user: User, event_name: str = Query("", max_length=40),
              event_type: str = Query("", max_length=40), before: int | None = None):
        actor = aliased(Account)
        subject = aliased(Account)
        query = (select(Audit, actor.handle, subject.handle)
                 .outerjoin(actor, Audit.actor == actor.id)
                 .outerjoin(subject, Audit.subject == subject.id)
                 .order_by(Audit.id.desc()).limit(100))
        if user.role != "admin":
            query = query.where(or_(Audit.actor == user.id, Audit.subject == user.id))
        if event_name:
            query = query.where(Audit.event.contains(event_name, autoescape=True))
        if event_type:
            query = query.where(Audit.event == event_type)
        if before is not None:
            query = query.where(Audit.id < before)
        return [{"id": row.id, "at": row.at, "event": row.event, "actor": row.actor,
                 "actor_handle": actor_handle, "subject": row.subject, "subject_handle": subject_handle,
                 "resource": row.resource} for row, actor_handle, subject_handle in db.execute(query)]

    @app.get("/api/overview")
    def overview(db: DB, user: User):
        return dict(account_info(user), files=db.scalar(select(func.count()).select_from(VaultFile).where(
            VaultFile.owner == user.id)), active_shares=db.scalar(
                select(func.count()).select_from(Grant).join(VaultFile, Grant.file_id == VaultFile.id).where(
                    or_(VaultFile.owner == user.id, Grant.recipient == user.id),
                    Grant.expires > now(), Grant.revoked.is_(None))))

    @app.get("/api/admin", dependencies=[Depends(admin)])
    def admin_dashboard(db: DB):
        groups = db.execute(select(Audit.event, func.count()).group_by(Audit.event)).all()
        return {"accounts": db.scalar(select(func.count()).select_from(Account)),
                "files": db.scalar(select(func.count()).select_from(VaultFile)),
                "events": dict(groups)}

    @app.post("/api/lab")
    def lab(user: User, runs: int = Query(10, ge=3, le=50)):
        limiter.check(("lab", user.id), 4)
        return benchmark(runs)

    return app


def application():
    return create_app(os.environ["QS_DATABASE_URL"], base64.b64decode(os.environ["QS_MASTER_KEY"], validate=True),
                      secure=os.getenv("QS_INSECURE_HTTP") != "1",
                      origins=tuple(filter(None, os.getenv("QS_ALLOWED_ORIGINS", "").split(","))))
