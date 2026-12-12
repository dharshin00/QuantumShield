from sqlalchemy import ForeignKey, Index, LargeBinary, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    handle: Mapped[str] = mapped_column(String(32), unique=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(16), default="member")
    key_version: Mapped[int] = mapped_column(default=1)
    used_bytes: Mapped[int] = mapped_column(default=0)


class Keyset(Base):
    __tablename__ = "keysets"
    user_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    kem_public: Mapped[bytes] = mapped_column(LargeBinary)
    sign_public: Mapped[bytes] = mapped_column(LargeBinary)
    kem_secret: Mapped[bytes] = mapped_column(LargeBinary)
    sign_secret: Mapped[bytes] = mapped_column(LargeBinary)


class LoginSession(Base):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int] = mapped_column(index=True)


class VaultFile(Base):
    __tablename__ = "vault_files"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    media_type: Mapped[str] = mapped_column(String(80))
    created: Mapped[int]
    size: Mapped[int]
    suite: Mapped[str] = mapped_column(String(100))
    signing_version: Mapped[int]
    encrypted: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    signature: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)

    def aad(self):
        from .crypto import context
        return context("file", self.suite, self.id, self.owner, self.name, self.media_type,
                       self.created, self.size, self.signing_version)


class Grant(Base):
    __tablename__ = "grants"
    __table_args__ = (Index("ix_grants_lookup", "file_id", "recipient", "revoked", "expires"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    file_id: Mapped[str] = mapped_column(ForeignKey("vault_files.id", ondelete="CASCADE"))
    recipient: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    key_version: Mapped[int]
    issued: Mapped[int]
    expires: Mapped[int | None]
    revoked: Mapped[int | None]
    capsule: Mapped[bytes] = mapped_column(LargeBinary)
    wrapped: Mapped[bytes] = mapped_column(LargeBinary)


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[int] = mapped_column(index=True)
    actor: Mapped[str | None] = mapped_column(String(36), index=True)
    subject: Mapped[str | None] = mapped_column(String(36), index=True)
    event: Mapped[str] = mapped_column(String(40))
    resource: Mapped[str | None] = mapped_column(String(36))
