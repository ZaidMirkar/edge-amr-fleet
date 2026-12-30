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
GAP = 0.32                 # seconds between two sentences
WORDS_PER_SECOND = 2.6     # for the subtitles if there is no audio to measure
QUIET = 60                 # samples below this count as silence
PAUSE = re.compile(r"\[\[slnc (\d+)\]\]")


def for_people(text: str, written: dict[str, str]) -> str:
    """The text without pauses, and with names as they are written."""
    text = re.sub(r"\s+", " ", PAUSE.sub(" ", text))
    for sound, name in written.items():
        text = text.replace(sound, name)
    return text.strip()


def sentences(text: str) -> list[tuple[float, str]]:
    """Each sentence with the extra pause before it, in seconds."""
    out = []
    for part in re.split(r"(?<=[.?:])\s+", text.strip()):
        extra = sum(int(ms) for ms in PAUSE.findall(part)) / 1000
        out.append((extra, PAUSE.sub("", part).strip()))
    return out


def speak(text: str, voice: str, speed: int, folder: Path) -> np.ndarray:
    """One sentence, without the silence around it, so that its subtitle fits exactly."""
    aiff, wav = folder / "line.aiff", folder / "line.wav"
    subprocess.run(["say", "-v", voice, "-r", str(speed), "-o", str(aiff), text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1", str(aiff),
                    str(wav)], check=True)
    with wave.open(str(wav)) as sound:
        samples = np.frombuffer(sound.readframes(sound.getnframes()), dtype=np.int16)
    loud = np.flatnonzero(np.abs(samples.astype(int)) > QUIET)
    return samples[loud[0]:loud[-1] + 1]


def stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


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
            at = start + LEAD
            for i, (extra, sentence) in enumerate(sentences(scene["say"])):
                at += extra + (GAP if i else 0)
                length = len(sentence.split()) / WORDS_PER_SECOND
                if args.voice:
                    sound = speak(sentence, args.voice, args.speed, Path(folder))
                    length = len(sound) / RATE
                    if at + length > start + scene["seconds"]:
                        raise SystemExit(f"'{scene['name']}' is too long for its scene")
                    first = round(at * RATE)
                    track[first:first + len(sound)] = sound
                subtitles.append((at, at + length, for_people(sentence, plan["written"])))
                at += length
            print(f"{start:4d} s  {scene['name']:<22} ends after {at - start:4.1f} "
                  f"of {scene['seconds']} s")
            text = for_people(scene["say"], plan["written"])
            lines.append(f"| {start // 60}:{start % 60:02} | **{scene['name']}** "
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
