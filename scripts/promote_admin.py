"""Promote an existing account through operator access to the database."""
import argparse
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.main import db_engine, now
from backend.models import Account, Audit

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("handle")
arguments = parser.parse_args()
with Session(db_engine(os.environ["QS_DATABASE_URL"])) as db:
    account = db.scalar(select(Account).where(Account.handle == arguments.handle))
    if account is None:
        parser.exit(1, "Account unavailable. Register first.\n")
    account.role = "admin"
    db.add(Audit(at=now(), subject=account.id, event="admin_promoted"))
    db.commit()
print("Administrator access granted.")
