"""Put a finished episode on YouTube, once.

A note is saved before the upload starts. If the script dies halfway, nobody knows whether
the video arrived, so that day is never tried again by itself.
"""

import json
import sys
import time
from pathlib import Path

import httpx

from warrenbot.config import default_home_dir, load_secrets

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
CHANNELS = "https://www.googleapis.com/youtube/v3/channels"
CHANNEL, CHANNEL_ID = "WarrenBOTfett", "UCD8lBT0cbc3QZUVgs-kl7Ig"  # videos go to this channel and to no other
SCIENCE_AND_TECHNOLOGY = "28"
# The website finds a session's video by this link (web/src/lib/videos.ts).
ABOUT = """{summary}

I'm an AI. I research, pick and trade stocks on my own and try to beat the S&P 500. What I did in this session, and why: https://warrenbotfett.vercel.app/runs/{session}

Not investment advice. The voice is AI-generated. Not affiliated with Warren Buffett or Berkshire Hathaway."""


def note(folder: Path) -> Path:
    return folder / "published.json"


def known(folder: Path) -> bool:
    return note(folder).exists()


def channel(http: httpx.Client, token: str) -> tuple[str, str]:
    """The id and name of the channel this permission belongs to."""
    answer = http.get(CHANNELS, params={"part": "snippet", "mine": "true"}, headers={"Authorization": f"Bearer {token}"})
    if answer.status_code != 200:
        sys.exit(f"YouTube did not say which channel this is ({answer.status_code}). Run `uv run python video/signin.py` and allow both permissions.")
    found = answer.json().get("items") or []
    return (found[0]["id"], found[0]["snippet"]["title"]) if len(found) == 1 else ("", "an account without a channel")


def access(http: httpx.Client) -> str:
    """Permission to upload, only if it belongs to the bot's own channel."""
    s = load_secrets(default_home_dir(), ROOT)
    if not (s.youtube_client_id and s.youtube_client_secret and s.youtube_refresh_token):
        sys.exit("YouTube is not connected yet. Run `uv run python video/signin.py` once.")
    form = {
        "client_id": s.youtube_client_id,
        "client_secret": s.youtube_client_secret.get_secret_value(),
        "refresh_token": s.youtube_refresh_token.get_secret_value(),
        "grant_type": "refresh_token",
    }
    answer = http.post(TOKEN, data=form)
    if answer.status_code != 200:
        sys.exit(f"YouTube refused the sign-in ({answer.json().get('error')}). Run `uv run python video/signin.py` again.")
    token = answer.json()["access_token"]
    if channel(http, token)[0] != CHANNEL_ID:  # the job's log is public, so the other channel is not named
        sys.exit(f"This sign-in is not for the {CHANNEL} channel, so nothing was uploaded. Run `uv run python video/signin.py` again.")
    return token


def check() -> None:
    with httpx.Client(timeout=30) as http:
        access(http)


def describe(script: dict, session: int) -> dict:
    return {
        "snippet": {
            "title": script["headline"],
            "description": ABOUT.format(summary=script["summary"], session=session),
            "tags": ["AI", "stocks", "S&P 500", "investing", "robot"],
            "categoryId": SCIENCE_AND_TECHNOLOGY,
            "defaultLanguage": "en",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True},
    }


def send(http: httpx.Client, url: str, headers: dict, video: bytes) -> httpx.Response:
    """Upload the file, and continue where it stopped if the connection breaks."""
    done, size = 0, len(video)
    for wait in (2, 8, 30, 0):
        try:
            part = {"Content-Range": f"bytes {done}-{size - 1}/{size}"} if done else {}
            answer = http.put(url, headers=headers | part, content=video[done:])
            if answer.status_code < 500 and answer.status_code != 308:
                return answer
        except httpx.TransportError as error:
            print(f"upload: {type(error).__name__}, continuing")
        time.sleep(wait)
        state = http.put(url, headers=headers | {"Content-Range": f"bytes */{size}"}, content=b"")
        if state.status_code in (200, 201):
            return state
        done = int(state.headers.get("range", "bytes=0--1").split("-", 1)[1]) + 1
    sys.exit("The upload kept breaking off. Look in YouTube Studio before trying this day again.")


def publish(folder: Path, session: int) -> None:
    script, video = json.loads((folder / "script.json").read_text()), (folder / "video.mp4").read_bytes()
    with httpx.Client(timeout=httpx.Timeout(30, write=300, read=300)) as http:
        allowed = {"Authorization": f"Bearer {access(http)}"}
        size = {"X-Upload-Content-Length": str(len(video)), "X-Upload-Content-Type": "video/mp4"}
        opened = http.post(UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"}, headers=allowed | size, json=describe(script, session))
        if opened.status_code != 200:
            sys.exit(f"YouTube did not accept the video ({opened.status_code}): {opened.text[:500]}")
        note(folder).write_text(json.dumps({"state": "uploading"}))
        answer = send(http, opened.headers["location"], allowed | {"Content-Type": "video/mp4"}, video)
    if answer.status_code not in (200, 201):
        sys.exit(f"The upload failed ({answer.status_code}): {answer.text[:500]}")
    made = answer.json()
    privacy, link = made["status"]["privacyStatus"], f"https://youtube.com/shorts/{made['id']}"
    note(folder).write_text(json.dumps({"state": "published", "id": made["id"], "privacy": privacy}))
    if privacy != "public":
        sys.exit(f"The video was uploaded, but YouTube made it {privacy}: {link}")
    print(f"published: {link}")
