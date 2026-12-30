"""Turns scenes.yaml into the voice-over, the subtitles and the readable script.

    python documentation/video/voice.py                 # subtitles and script, on every system
    python documentation/video/voice.py --voice Aman    # also the audio; macOS only
"""

import argparse
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
RATE = 44100
LEAD = 0.6                 # seconds of picture before the voice of a scene begins
WORDS_PER_SECOND = 2.6     # for the subtitles if there is no audio to measure


def for_people(text: str, written: dict[str, str]) -> str:
    """The text without pauses, and with names as they are written."""
    text = re.sub(r"\s+", " ", re.sub(r"\[\[.*?\]\]", " ", text))
    for sound, name in written.items():
        text = text.replace(sound, name)
    return text.strip()


def speak(text: str, voice: str, speed: int, folder: Path) -> np.ndarray:
    aiff, wav = folder / "line.aiff", folder / "line.wav"
    subprocess.run(["say", "-v", voice, "-r", str(speed), "-o", str(aiff), text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1", str(aiff),
                    str(wav)], check=True)
    with wave.open(str(wav)) as sound:
        return np.frombuffer(sound.readframes(sound.getnframes()), dtype=np.int16)


def stamp(seconds: float, comma: str = ",") -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{comma}{ms % 1000:03}"


def captions(text: str, start: float, length: float) -> list[tuple[float, float, str]]:
    """One caption per sentence, timed by its share of the letters."""
    parts = re.split(r"(?<=[.?:]) ", text)
    letters = sum(map(len, parts))
    out = []
    for part in parts:
        end = start + length * len(part) / letters
        out.append((start, end, part))
        start = end
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", help="a name from: say -v '?'")
    parser.add_argument("--speed", type=int, default=150, help="words per minute")
    args = parser.parse_args()
    plan = yaml.safe_load((HERE / "scenes.yaml").read_text("utf-8"))
    total = sum(s["seconds"] for s in plan["scenes"])
    track = np.zeros(total * RATE, dtype=np.int16)
    lines = [f"# {plan['title']}", "",
             f"The narration of the explainer video, {total // 60}:{total % 60:02} minutes. "
             "Written by `voice.py` from `scenes.yaml`; change the text there.", "",
             "| Time | On the screen | Algorithm | Narration |", "|---|---|---|---|"]
    subtitles, start = [], 0
    with tempfile.TemporaryDirectory() as folder:
        for scene in plan["scenes"]:
            text, room = for_people(scene["say"], plan["written"]), scene["seconds"] - LEAD
            length = len(text.split()) / WORDS_PER_SECOND
            if args.voice:
                sound = speak(scene["say"], args.voice, args.speed, Path(folder))
                length = len(sound) / RATE
                if length > room:
                    raise SystemExit(f"'{scene['name']}' needs {length:.1f} s, has {room:.1f} s")
                at = round((start + LEAD) * RATE)
                track[at:at + len(sound)] = sound
            print(f"{start:4d} s  {scene['name']:<22} speaks {length:4.1f} of {room:.1f} s")
            subtitles += captions(text, start + LEAD, min(length, room))
            lines.append(f"| {start // 60}:{start % 60:02} | **{scene['name']}.** "
                         f"{scene['screen']} | {scene.get('algorithm', '')} | {text} |")
            start += scene["seconds"]
        (HERE / "script.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (HERE / "subtitles.srt").write_text("\n".join(
            f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n"
            for i, (a, b, text) in enumerate(subtitles, 1)), encoding="utf-8")
        if args.voice:
            wav = Path(folder) / "all.wav"
            with wave.open(str(wav), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(RATE)
                out.writeframes(track.tobytes())
            subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "96000", str(wav),
                            str(HERE / "voice-over.m4a")], check=True)


if __name__ == "__main__":
    main()
