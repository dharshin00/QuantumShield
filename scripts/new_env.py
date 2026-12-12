from base64 import b64encode
from os import O_CREAT, O_EXCL, O_WRONLY, fdopen, open as open_descriptor
from pathlib import Path
from secrets import token_bytes, token_urlsafe

output = Path(__file__).resolve().parents[1] / ".env"
with fdopen(open_descriptor(output, O_WRONLY | O_CREAT | O_EXCL, 0o600), "w",
            encoding="utf-8") as environment:
    environment.write(f"QS_DB_PASSWORD={token_urlsafe(32)}\n")
    environment.write(f"QS_MASTER_KEY={b64encode(token_bytes(32)).decode()}\n")
    environment.write("QS_INSECURE_HTTP=1\n")
print("Created .env for localhost development.")
