"""Turns scenes.yaml into the voice-over, the subtitles and the readable script.

    python documentation/video/voice.py          # subtitles and script; estimated times
    python documentation/video/voice.py --model kokoro-v1.0.onnx --voices voices-v1.0.bin

The second form also speaks the text, with the free Kokoro voices. See README.md in this folder.
"""

import argparse
import re
import wave
from pathlib import Path
from typing import Any

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
RATE = 24000               # samples per second of the Kokoro model
LEAD = 0.6                 # seconds of picture before the voice of a scene begins
WORDS_PER_SECOND = 2.6     # for the subtitles if there is no audio to measure
FRAME = RATE // 100        # loudness is measured every 10 ms


def for_people(text: str, written: dict[str, str]) -> str:
    """The text with names as they are written, not as they are spelled for the voice."""
    for sound, name in written.items():
        text = text.replace(sound, name)
    return text


def boundaries(sound: np.ndarray, lengths: list[float]) -> list[float]:
    """Where the sentences meet, in seconds.

    ``lengths`` are the lengths of the sentences spoken alone. They tell roughly where each one
    ends; the longest silence near that place is the real boundary.
    """
    frames = len(sound) // FRAME
    loud = np.abs(sound[:frames * FRAME]).reshape(frames, FRAME).max(axis=1) > 0.01
    pauses, begin = [], None
    for i, on in enumerate([*loud, True]):
        if not on and begin is None:
            begin = i
        elif on and begin is not None:
            pauses.append((begin / 100, i / 100))
            begin = None
    total, expected, out = sum(lengths), 0.0, [0.0]
    for length in lengths[:-1]:
        expected += length * len(sound) / RATE / total
        near = [p for p in pauses if p[0] > out[-1] and abs(sum(p) / 2 - expected) < 1.2]
        if not near:
            raise SystemExit(f"No pause near {expected:.1f} s")
        out.append(max(near, key=lambda p: p[1] - p[0] - 0.15 * abs(sum(p) / 2 - expected))[1])
    return out


def stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="the Kokoro model, an .onnx file")
    parser.add_argument("--voices", help="the file with the Kokoro voices")
    parser.add_argument("--voice", default="am_michael")
    parser.add_argument("--speed", type=float, default=1.05)
    args = parser.parse_args()
    kokoro: Any = None
    if args.model:
        from kokoro_onnx import Kokoro  # only needed for the sound
        kokoro = Kokoro(args.model, args.voices)

    def speak(text: str) -> np.ndarray:
        samples, _ = kokoro.create(text, voice=args.voice, speed=args.speed, lang="en-us")
        return np.asarray(samples).squeeze()

    plan = yaml.safe_load((HERE / "scenes.yaml").read_text("utf-8"))
    total = sum(s["seconds"] for s in plan["scenes"])
    track = np.zeros(total * RATE, dtype=np.float32)
    lines = [f"# {plan['title']}", "",
             f"The narration of the explainer video, {total // 60}:{total % 60:02} minutes. "
             "Written by `voice.py` from `scenes.yaml`; change the text there.", "",
             "| Time | On the screen | Algorithm | Narration |", "|---|---|---|---|"]
    subtitles, start = [], 0
    for scene in plan["scenes"]:
        parts = re.split(r"(?<=[.?:])\s+", scene["say"].strip())
        lengths = [len(p.split()) / WORDS_PER_SECOND for p in parts]
        begins, length = [sum(lengths[:i]) for i in range(len(parts))], sum(lengths)
        if kokoro:
            sound = speak(" ".join(parts))  # all at once, which sounds more natural
            begins = boundaries(sound, [len(speak(p)) / RATE for p in parts])
            length = len(sound) / RATE
            if LEAD + length > scene["seconds"]:
                raise SystemExit(f"'{scene['name']}' needs {LEAD + length:.1f} s")
            first = round((start + LEAD) * RATE)
            track[first:first + len(sound)] = sound
        for text, a, b in zip(parts, begins, [*begins[1:], length], strict=True):
            subtitles.append((start + LEAD + a, start + LEAD + b,
                              for_people(text, plan["written"])))
        print(f"{start:4d} s  {scene['name']:<22} ends after {LEAD + length:4.1f} "
              f"of {scene['seconds']} s")
        lines.append(f"| {start // 60}:{start % 60:02} | **{scene['name']}** "
                     f"{scene['screen']} | {scene.get('algorithm', '')} | "
                     f"{for_people(' '.join(parts), plan['written'])} |")
        start += scene["seconds"]
    (HERE / "script.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (HERE / "subtitles.srt").write_text("\n".join(
        f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n"
        for i, (a, b, text) in enumerate(subtitles, 1)), encoding="utf-8")
    if kokoro:
        with wave.open(str(HERE / "voice-over.wav"), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes((0.9 * track / np.abs(track).max() * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    main()
