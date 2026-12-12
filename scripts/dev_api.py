"""Run the loopback-only development API with persistent SQLite storage."""
import base64
import os
import secrets
from pathlib import Path

from alembic import command
from alembic.config import Config
import uvicorn

root = Path(__file__).resolve().parents[1]
os.chdir(root)
runtime = root / ".runtime"
runtime.mkdir(exist_ok=True)
key = runtime / "master-key"
try:
    descriptor = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="ascii") as output:
        output.write(base64.b64encode(secrets.token_bytes(32)).decode())
except FileExistsError:
    pass

os.environ["QS_MASTER_KEY"] = key.read_text(encoding="ascii")
os.environ["QS_DATABASE_URL"] = "sqlite:///" + (runtime / "local.db").as_posix()
os.environ["QS_INSECURE_HTTP"] = "1"
command.upgrade(Config("alembic.ini"), "head")
uvicorn.run("backend.main:application", factory=True, host="127.0.0.1", port=8000,
            proxy_headers=False, access_log=False)
