# The explainer video

**[The Night Shift](the-night-shift.mp4)**, 3 minutes. Six robots work through the night, and each scene introduces the algorithm that is at work.

| File | Content |
|---|---|
| `the-night-shift.mp4` | The video in full quality, with captions |
| `poster.jpg` | Preview picture |
| [`script.md`](script.md) | The narration with times, scenes and algorithms |
| `scenes.yaml` | The source of the narration. Change the text here |
| `voice.py` | Makes script, subtitles and voice-over from it |
| `subtitles.srt`, `voice-over.m4a` | Subtitles and sound track on their own |

## What you see

It is one uncut run of the real dashboard, simulated in real time: six robot programs, 100 jobs, seed 12. Three things were done by hand:
two cells were blocked (1:13), a person was sent through the hall (1:57), and R03 was broken down (2:15) and repaired (2:28). Everything else,
such as the new routes, the deadlocks and the job that R04 takes over from R03, was decided by the robots.

The run's data was recorded first and then drawn again by the dashboard, picture by picture, so that the video is smooth. The titles, the
algorithm names, the captions, the pointer and the chart were added for the video. The chart shows the numbers in
[`comparisons.csv`](../results/comparisons.csv).

## How to run

In a terminal in the project's main folder, with the environment active (`. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`):

```bash
python documentation/video/voice.py                 # script and subtitles, on every system
python documentation/video/voice.py --voice Aman    # also the voice-over, macOS only
```

The video itself is not made by a command. Record the screen while you use `./start.sh`, and put the voice-over under it with any video editor.

**A real voice sounds better.** Read [`script.md`](script.md) aloud and replace the sound track. The computer voice belongs to macOS. Apple's
licence allows it for personal, non-commercial use, so check the terms before you use the video for anything else.
