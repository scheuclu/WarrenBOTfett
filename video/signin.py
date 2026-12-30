"""Connect the YouTube channel, once: `uv run python video/signin.py`.

Asks once for the two values of the Google client, then opens Google's sign-in in your browser. You choose the WarrenBOTfett channel and allow two
things: uploading, and seeing which channel it is. Any other channel is refused.
Everything is written straight into the encrypted secrets.sops.yaml.
"""

import base64
import hashlib
import json
import re
import secrets
import subprocess
import sys
import webbrowser
from getpass import getpass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
from publish import CHANNEL, CHANNEL_ID, ROOT, TOKEN, channel

from warrenbot.config import (
    default_home_dir,
    find_sops_binary,
    load_secrets,
    resolve_age_key_env,
    resolve_sops_secrets_file,
)

ALLOW = "https://accounts.google.com/o/oauth2/v2/auth"
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def save(sops: str, store: Path, name: str, value: str) -> None:
    env = resolve_age_key_env(default_home_dir(), workspace_dir=ROOT)
    subprocess.run([sops, "set", "--value-stdin", str(store), f'["{name}"]'], input=json.dumps(value), text=True, check=True, env=env)


def clean(secret: str) -> str:
    """The secret alone. The prompt is hidden, so nobody sees a stray key press before the paste."""
    found = re.search(r"GOCSPX-[\w-]+", secret)
    return found[0] if found else secret.strip()


def accepted(client: str, secret: str) -> bool:
    """Whether Google knows this pair. The code is made up: a good pair is only told that the code is wrong."""
    form = {"client_id": client, "client_secret": secret, "code": "check", "grant_type": "authorization_code", "redirect_uri": "http://127.0.0.1"}
    return httpx.post(TOKEN, data=form, timeout=30).json().get("error") != "invalid_client"


def main() -> None:
    home = default_home_dir()
    known, store, sops = load_secrets(home, ROOT), resolve_sops_secrets_file(home, workspace_dir=ROOT), find_sops_binary()
    if not (store and sops):
        sys.exit("secrets.sops.yaml or the sops program is missing.")
    stored = known.youtube_client_id or "", known.youtube_client_secret.get_secret_value() if known.youtube_client_secret else ""
    client, secret = stored[0], clean(stored[1])
    while not (client and secret and accepted(client, secret)):
        if client or secret:
            print("Google does not accept this client ID and secret. Copy both again. A new client can also take a few minutes to work.")
        client = input("Paste the client ID: ").strip()
        secret = clean(getpass("Paste the client secret (it stays hidden): "))
    if (client, secret) != stored:
        save(sops, store, "YOUTUBE_CLIENT_ID", client)
        save(sops, store, "YOUTUBE_CLIENT_SECRET", secret)

    came: dict[str, str] = {}

    class Reply(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            came.update({k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            """The address holds a one-time code, so it is not printed."""

    # Browsers open spare connections that stay silent. Threads and a timeout keep those from blocking.
    server = ThreadingHTTPServer(("127.0.0.1", 0), Reply)
    server.timeout = 0.5
    back, state, proof = f"http://127.0.0.1:{server.server_port}", secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).rstrip(b"=").decode()
    ask = {"client_id": client, "redirect_uri": back, "response_type": "code", "scope": SCOPE, "state": state}
    ask |= {"code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"}
    print(f"Your browser opens now. Choose the {CHANNEL} channel, not your personal one, and allow both permissions.")
    webbrowser.open(f"{ALLOW}?{urlencode(ask)}")
    while "code" not in came and "error" not in came:
        server.handle_request()
    if came.get("state") != state or "code" not in came:
        sys.exit(f"Sign-in was not completed: {came.get('error', 'the answer did not match')}")

    form = {"client_id": client, "client_secret": secret}
    form |= {"code": came["code"], "code_verifier": proof, "grant_type": "authorization_code", "redirect_uri": back}
    answer = httpx.post(TOKEN, data=form, timeout=30)
    if answer.status_code != 200 or "refresh_token" not in answer.json():
        sys.exit(f"Google did not grant the permission: {answer.json().get('error', 'no lasting permission in the answer')}")
    with httpx.Client(timeout=30) as http:
        found, name = channel(http, answer.json()["access_token"])
    if found != CHANNEL_ID:
        sys.exit(f"You chose {name}, not {CHANNEL}. Nothing was saved. Run this again and choose {CHANNEL}.")
    save(sops, store, "YOUTUBE_REFRESH_TOKEN", answer.json()["refresh_token"])
    print(f"YouTube is connected to {name}. The permission is saved, encrypted, in {store.name}.")


if __name__ == "__main__":
    main()
