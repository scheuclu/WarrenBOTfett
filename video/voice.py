"""Speak an episode with one of Gemini's natural stock voices.

The narrator is an original character and must never sound like a real person. Achird was
heard as a man of about 30 in blind tests, and matched to nobody. Test any other voice the
same way first. Never let it speak its own name either: out loud, "I'm WarrenBOTfett" is
heard as "I'm Warren Buffett". The name belongs on screen.
"""

import base64
import hashlib
import io
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from google import genai

from warrenbot.config import default_home_dir, load_secrets

ROOT = Path(__file__).resolve().parent.parent
MODEL, VOICE = "gemini-3.8-flash-tts", "Achird"
STYLE = "dry and wry, relaxed and conversational, like a sharp friend telling you about their day"
LONGEST_PAUSE = 0.36  # seconds
RATE = 24_000


def client() -> genai.Client:
    key = load_secrets(default_home_dir(), ROOT).gemini_api_key
    if key is None:
        sys.exit("No GEMINI_API_KEY. Run `uv run warrenbot secrets check`.")
    # Left alone, the library retries by itself and hides the message that a usage limit is reached.
    options: Any = {"api_version": "v1beta", "timeout": 60_000, "retry_options": {"attempts": 1}}
    return genai.Client(api_key=key.get_secret_value(), http_options=options)


def speak(api: genai.Client, text: str) -> np.ndarray:
    said = {"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": STYLE}]}
    result: Any = api.interactions.create(
        model=MODEL,
        input=[{"type": "user_input", "content": [said]}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": VOICE}]},
    )
    return read(io.BytesIO(base64.b64decode(result.output_audio.data)))


def read(source: io.BytesIO | str) -> np.ndarray:
    with wave.open(source) as clip:
        if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (RATE, 1, 2):
            sys.exit(f"Unexpected audio format: {clip.getparams()}")
        return np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2").astype(np.float64) / 32768


def load(path: Path) -> np.ndarray:
    return read(str(path))


def save(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(RATE)
        clip.writeframes((x * 32767).astype("<i2").tobytes())


def trim(x: np.ndarray, floor: float = 0.012) -> np.ndarray:
    loud = np.flatnonzero(np.abs(x) > floor)
    if loud.size == 0:
        raise ValueError("The voice came back silent.")
    pad = int(0.03 * RATE)
    return x[max(0, loud[0] - pad) : loud[-1] + 4 * pad]


def level(x: np.ndarray, rms: float = 0.13) -> np.ndarray:
    voiced = x[np.abs(x) > 0.02]
    return np.clip(x * rms / np.sqrt(np.mean(voiced**2)), -0.97, 0.97)


def tighten(x: np.ndarray) -> np.ndarray:
    """Cap long pauses. Nothing else about the voice is changed."""
    step = RATE // 100
    quiet = np.sqrt(np.mean(x[: x.size // step * step].reshape(-1, step) ** 2, axis=1)) < 0.006
    keep, run = [], 0
    for i, silent in enumerate(quiet):
        run = run + 1 if silent else 0
        if run <= LONGEST_PAUSE * 100:
            keep.append(x[i * step : (i + 1) * step])
    return np.concatenate(keep)


def words(line: dict) -> str:
    """The words to speak, with a breath wherever the caption changes."""
    return " <short pause> ".join(p["say"] for p in line["phrases"])


def take(folder: Path, line: dict) -> Path:
    """Where a line's recording is kept. Other words or another voice are another recording."""
    return folder / "takes" / f"{hashlib.sha256((MODEL + VOICE + STYLE + words(line)).encode()).hexdigest()[:12]}.wav"


def limited(error: Any) -> float:
    """Seconds until Google allows more. It allows 10 recordings a minute and 100 a day."""
    if getattr(error, "status_code", None) != 429:
        return 0
    return float(error.response.headers.get("retry-after", 3600)) + 1


def record(api: genai.Client, folder: Path, lines: list[dict]) -> list[np.ndarray]:
    (folder / "takes").mkdir(parents=True, exist_ok=True)

    def one(line: dict) -> np.ndarray:
        path = take(folder, line)
        for attempt in range(3):
            if path.exists():
                break
            try:
                save(path, level(trim(speak(api, words(line)))))
            except Exception as error:
                wait = limited(error)
                if wait > 90:
                    sys.exit(f"Google's daily limit for the voice is used up. It allows more in {wait / 3600:.1f} hours. No video was made.")
                if attempt == 2:
                    raise
                print(f"voice: {type(error).__name__}, trying again in {wait:.0f} seconds")
                time.sleep(wait)
        return tighten(load(path))

    with ThreadPoolExecutor(len(lines)) as pool:
        return list(pool.map(one, lines))
