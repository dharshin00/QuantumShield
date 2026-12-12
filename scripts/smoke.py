"""Create disposable accounts and verify the live workspace via its web origin."""
import argparse
import secrets
from urllib.parse import urlparse

import httpx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("origin", help="Loopback origin of the running frontend")
args = parser.parse_args()
if urlparse(args.origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
    parser.error("Use a disposable loopback deployment.")
suffix = secrets.token_hex(4)
alice_handle = "smoke-a-" + suffix
bob_handle = "smoke-b-" + suffix
password = secrets.token_urlsafe(24)
header = {"X-QS-Request": "1"}
message = b"QuantumShield loopback smoke test"
with httpx.Client(base_url=args.origin, headers=header) as alice, httpx.Client(
    base_url=args.origin, headers=header
) as bob:
    assert "QuantumShield" in alice.get("/").raise_for_status().text
    assert alice.get("/api/health").raise_for_status().json()["status"] == "ok"
    for client, handle in ((alice, alice_handle), (bob, bob_handle)):
        credentials = {"handle": handle, "password": password}
        client.post("/api/register", json=credentials).raise_for_status()
        client.post("/api/login", json=credentials).raise_for_status()
    uploaded = alice.post("/api/files", params={"name": "smoke.txt"}, content=message,
                          headers={"Content-Type": "application/octet-stream"}).raise_for_status().json()
    resource = "/api/files/" + uploaded["id"]
    assert alice.get(resource + "/download").raise_for_status().content == message
    assert bob.get(resource + "/download").status_code == 404
    directory = alice.get("/api/directory/" + bob_handle).raise_for_status().json()
    share = alice.post(resource + "/shares", json={
        "handle": bob_handle, "fingerprint": directory["fingerprint"], "hours": 1,
    }).raise_for_status().json()
    assert bob.get(resource + "/download").raise_for_status().content == message
    alice.delete("/api/shares/" + share["id"]).raise_for_status()
    assert bob.get(resource + "/download").status_code == 404
    assert alice.post("/api/lab?runs=3").raise_for_status().json()["tamper_rejected"]
    alice.delete(resource).raise_for_status()
    alice.post("/api/logout").raise_for_status()
    bob.post("/api/logout").raise_for_status()
print("Live web origin verified registration, login, upload, download, sharing, denial, revocation, lab and logout.")
