"""Work out what is on screen when, from the times at which the words are really heard.

The finished track is transcribed with a time for every word. That places each caption, and
it is the listening test: a line whose words or numbers are not heard has to be recorded again.
"""

import base64
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import numpy as np
from facts import ONES, TENS
from voice import RATE, save

FPS = 30
LEAD, GAP, TAIL = 0.25, 0.2, 1.3
LISTENER = "gemini-transcribe-1"
DIGITS: dict[str, str] = {w: str(n) for n, w in enumerate(ONES)} | {w: str(n * 10) for n, w in enumerate(TENS) if n > 1}
Heard = list[tuple[str, float, float]]


def track(clips: list[np.ndarray]) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """All lines end to end, and when each one starts and ends."""
    parts, spans, clock = [np.zeros(int(LEAD * RATE))], [], LEAD
    for x in clips:
        spans.append((clock, clock + x.size / RATE))
        parts += [x, np.zeros(int(GAP * RATE))]
        clock += (x.size + int(GAP * RATE)) / RATE
    return np.concatenate([*parts, np.zeros(int(TAIL * RATE))]), spans


def simple(text: str) -> list[str]:
    """Bare words, so that "$1,050", "1,050 euros" and "Day ten" compare as they sound."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower().replace("’", "'").replace("s and p", "s&p"))
    found = [w.rstrip(".") for w in re.findall(r"[a-z0-9&'.]+", text.replace("-", " "))]
    return [DIGITS[w] if w in DIGITS else w for w in found if w and w not in ("percent", "dollars", "euros", "euro", "us")]


def hear(api: Any, wav: Path, names: list[str]) -> Heard:
    mode = {"type": "verbatim", "timestamp_granularities": ["word"]}
    result = api.interactions.create(
        model=LISTENER,
        input=[{"type": "audio", "data": base64.b64encode(wav.read_bytes()).decode(), "mime_type": "audio/wav"}],
        generation_config={"transcription_config": {"language_codes": ["en-US"], "custom_vocabulary": ["S&P 500", *names], "mode": mode}},
    )
    notes = [a for s in result.steps for c in (getattr(s, "content", None) or []) for a in (getattr(c, "annotations", None) or [])]
    seconds = lambda offset: float(str(offset).rstrip("s"))  # noqa: E731
    return [(a.text, seconds(a.start_offset), seconds(a.end_offset)) for a in notes if a.type == "word_info"]


def align(lines: list[dict], spans: list[tuple[float, float]], heard: Heard) -> tuple[list[list[float]], dict[int, str]]:
    """When each phrase starts, and which lines were not heard as written."""
    starts, wrong = [], {}
    for n, (line, (begin, end)) in enumerate(zip(lines, spans, strict=True)):
        inside = [(w, a) for text, a, b in heard if begin - 0.1 <= (a + b) / 2 <= end + 0.15 for w in simple(text)]
        script = [(w, k) for k, p in enumerate(line["phrases"]) for w in simple(p["show"])]
        match = SequenceMatcher(None, [w for w, _ in script], [w for w, _ in inside], autojunk=False)
        times: dict[int, float] = {}
        for i, j, size in match.get_matching_blocks():
            times |= {i + s: inside[j + s][1] for s in range(size)}
        first = [next(i for i, (_, k) in enumerate(script) if k == p) for p in range(len(line["phrases"]))]
        lost = [w for i, (w, _) in enumerate(script) if i not in times]
        numbers = [w for w in lost if re.search(r"\d", w)]
        unplaced = [i for i in first[1:] if i not in times and i + 1 not in times]
        if match.ratio() < 0.86 or numbers or unplaced:
            wrong[n] = f"wrote {' '.join(w for w, _ in script)!r}, heard {' '.join(w for w, _ in inside)!r}"
        placed = [begin]
        for i in first[1:]:
            if i in times:
                placed.append(times[i])
            elif i + 1 in times:  # the first word was not heard clearly, the second was
                placed.append(times[i + 1] - 0.15)
            else:
                placed.append(begin + (end - begin) * i / len(script))
        starts.append(placed)
    return starts, wrong


def energy(voice: np.ndarray) -> list[float]:
    size = RATE // FPS
    loud = np.sqrt(np.mean(voice[: voice.size // size * size].reshape(-1, size) ** 2, axis=1))
    loud = np.convolve(np.clip(loud / np.percentile(loud, 95), 0, 1), [0.2, 0.6, 0.2], mode="same")
    return [round(float(v), 3) for v in loud]


def lay(script: dict, stage: dict, spans: list[tuple[float, float]], starts: list[list[float]], loud: list[float]) -> dict:
    lines = []
    for line, (begin, end), at in zip(script["lines"], spans, starts, strict=True):
        phrases = [{"at": a, "text": p["show"], "keys": p["keys"]} for a, p in zip(at, line["phrases"], strict=True)]
        made = {**line, "start": begin, "end": end, "phrases": phrases}
        if "keptKey" in line:
            made["keptAt"] = next((p["at"] for p in phrases if line["keptKey"] in p["keys"]), None)
        lines.append(made)
    return {"fps": FPS, "frames": len(loud), "lines": lines, "energy": loud, "facts": stage}


def sketch(script: dict, stage: dict) -> dict:
    """The same timeline before anything is recorded, at 0.38 seconds a word, to test the layout."""
    spans, starts, clock = [], [], LEAD
    for line in script["lines"]:
        at = []
        begin = clock
        for p in line["phrases"]:
            at.append(clock)
            clock += 0.38 * len(p["say"].split())
        spans.append((begin, clock))
        starts.append(at)
        clock += GAP
    return lay(script, stage, spans, starts, [0.5] * int((clock + TAIL) * FPS))


def build(api: Any, folder: Path, script: dict, stage: dict, clips: list[np.ndarray]) -> tuple[dict, dict[int, str]]:
    voice, spans = track(clips)
    save(folder / "voice.wav", voice)
    starts, wrong = align(script["lines"], spans, hear(api, folder / "voice.wav", [c["name"] for c in stage["companies"].values()]))
    return lay(script, stage, spans, starts, energy(voice)), wrong
