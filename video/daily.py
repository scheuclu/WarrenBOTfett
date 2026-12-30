"""Make the day's video and, if every check passes, put it on YouTube.

    uv run python video/daily.py                       makes the video that is due, publishes nothing
    uv run python video/daily.py --publish             the same, then publishes it
    uv run python video/daily.py --date 2026-12-29     makes that day's video
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import facts
import publish
import timeline
import voice
import write

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "dashboard/data/dashboard.json"
LENGTH = (24, 70)  # seconds a finished video may have
KEEP = 7  # earlier episodes the writer must not repeat


def home() -> Path:
    """Where episodes are kept. The runner sets VIDEO_HOME, because its checkout is wiped every time."""
    return Path(os.environ.get("VIDEO_HOME") or HERE / "out/episodes").expanduser()


def due(data: dict[str, Any], now: datetime) -> str | None:
    """The day whose video can be made now: its work is done, and that was not long ago."""
    ready = {}
    for r in data["recent_runs"]:
        if r["status"] != "COMPLETED":
            continue
        start = datetime.fromisoformat(r["started_at"])
        closed = r["run_mode"] == "SNAPSHOT_ONLY" and start.weekday() < 5 and start.hour >= 21
        if closed or r["run_mode"] == "DEEP_RESEARCH" and start.weekday() == 6:
            ready[start.date().isoformat()] = start
    day = max(ready, default=None)
    return day if day and now - ready[day] < timedelta(hours=10) else None


def node(folder: Path, *args: str) -> str:
    done = subprocess.run(["node", HERE / "render.mjs", folder, *args], capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"Rendering failed:\n{done.stderr[-2000:]}")
    return done.stdout


def fits(folder: Path, script: dict, stage: dict) -> list[str]:
    (folder / "timeline.json").write_text(json.dumps(timeline.sketch(script, stage)))
    return json.loads(node(folder, "check"))


def inspect(path: Path, frames: int) -> None:
    """The finished file must have every frame, the right shape and an audible voice."""
    probe = ["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=codec_name,width,height,nb_read_packets:format=duration", "-of", "json", path]
    seen = json.loads(subprocess.run(probe, capture_output=True, text=True, check=True).stdout)
    video, audio = seen["streams"]
    volume = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-vn", "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    mean = float(volume.split("mean_volume:")[1].split()[0])
    wrong = [
        name
        for name, ok in {
            "video format": (video["codec_name"], video["width"], video["height"]) == ("h264", 1080, 1920),
            "sound format": audio["codec_name"] == "aac",
            "missing frames": int(video["nb_read_packets"]) == frames,
            f"length {seen['format']['duration']} s": LENGTH[0] <= float(seen["format"]["duration"]) <= LENGTH[1],
            f"volume {mean} dB": -26 < mean < -10,
        }.items()
        if not ok
    ]
    if wrong:
        sys.exit(f"The finished video is not right: {', '.join(wrong)}")
    print(f"video: {float(seen['format']['duration']):.0f} seconds, {frames} frames, {mean} dB")


def make(data: dict[str, Any], day: str) -> Path:
    folder = home() / day
    folder.mkdir(parents=True, exist_ok=True)
    known = facts.build(data, day)
    if not known["worked"]:
        sys.exit(f"The bot completed no session on {day}, so there is nothing to tell.")
    api, written = voice.client(), folder / "script.json"
    if not written.exists():
        old = sorted(p for p in home().glob("*/script.json") if p.parent.name < day)[-KEEP:]
        earlier = [{"date": s["date"], **s["draft"]} for s in (json.loads(p.read_text()) for p in old)]
        script = write.write(api, known, earlier, lambda s: fits(folder, s, known["stage"]))
        written.write_text(json.dumps(script, indent=1, ensure_ascii=False))
    script = json.loads(written.read_text())

    plan: dict[str, Any] = {}
    for attempt in range(3):
        clips = voice.record(api, folder, script["lines"])
        plan, wrong = timeline.build(api, folder, script, known["stage"], clips)
        if not wrong:
            break
        print("voice: not heard as written:", *wrong.values(), sep="\n  - ")
        if attempt == 2:
            sys.exit("Some lines were still not clear after three recordings.")
        for n in wrong:
            voice.take(folder, script["lines"][n]).unlink()
    print(f"voice: all {sum(len(line['phrases']) for line in script['lines'])} captions match what is heard")

    (folder / "timeline.json").write_text(json.dumps(plan))
    if problems := json.loads(node(folder, "check")):
        sys.exit("The layout does not fit: " + " ".join(problems))
    node(folder)
    inspect(folder / "video.mp4", plan["frames"])
    return folder


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--date")
    options.add_argument("--data", type=Path, default=DATA)
    options.add_argument("--publish", action="store_true")
    options.add_argument("--due", action="store_true", help="only print the day whose video is still to be made")
    chosen = options.parse_args()
    data = json.loads(chosen.data.read_text())
    day = chosen.date or due(data, datetime.now(UTC))
    if chosen.due:
        print(day if day and not publish.known(home() / day) else "")
    elif day is None:
        print("No video is due.")
    elif chosen.publish and publish.known(home() / day):
        print(f"The video for {day} was already handled.")
    else:
        if chosen.publish:
            publish.check()  # before anything is written or recorded
        folder = make(data, day)
        print(folder / "video.mp4")
        if chosen.publish:
            publish.publish(folder, facts.session(data, day))


if __name__ == "__main__":
    main()
