"""The real thing on the demo: `python3 tests/full.py`, after `./dicow --demo` has set everything up.

Checks the shape of what comes out, never its words: no transcript is kept here.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import wave
from importlib.machinery import SourceFileLoader
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
loader = SourceFileLoader("dicow", str(ROOT / "dicow"))
dicow = importlib.util.module_from_spec(importlib.util.spec_from_loader("dicow", loader))
loader.exec_module(dicow)


def run(*arguments):
    return subprocess.run([ROOT / "dicow", *arguments], stdout=subprocess.PIPE, check=True).stdout.decode()


def check(what, right):
    print(("ok    " if right else "FAIL  ") + what)
    if not right:
        sys.exit(1)


def overlaps(result):
    """Pairs of segments of two speakers that share more than 0.2 s."""
    segments = result["segments"]
    return sum(a["speaker"] != b["speaker"] and min(a["end"], b["end"]) - max(a["start"], b["start"]) > 0.2
               for i, a in enumerate(segments) for b in segments[:i])


demo = json.loads(run("--demo", "--json"))
segments = demo["segments"]
check("English, 30 s", demo["language"] == "en" and demo["duration"] == 30)
check("at least two speakers", len({s["speaker"] for s in segments}) >= 2)
check("speakers who talk at the same time are both written", overlaps(demo) >= 1)
check("segments in order, inside the recording",
      all(0 <= s["start"] <= s["end"] <= 30 for s in segments)
      and [s["start"] for s in segments] == sorted(s["start"] for s in segments))
check("each segment's words are its text, in order, inside it",
      all(" ".join(w["text"] for w in s["words"]) == s["text"]
          and all(s["start"] <= w["start"] <= w["end"] <= s["end"] for w in s["words"]) for s in segments))
check("text: one line per segment", len(run("--demo").splitlines()) == len(segments))
check("SRT: one cue per segment", run("--demo", "--srt").count(" --> ") == len(segments))

pcm = dicow.demo_file().read_bytes()
with tempfile.TemporaryDirectory() as scratch:
    scratch = Path(scratch)
    turns = dicow.diarize(pcm, scratch)
    rttm = scratch / "demo.rttm"
    rttm.write_text("".join(f"SPEAKER demo 1 {a:.3f} {b - a:.3f} <NA> <NA> {name.replace('Speaker ', 'voice-')} "
                            "<NA> <NA>\n" for name, a, b in turns))
    audio = scratch / "demo.wav"
    with wave.open(str(audio), "wb") as file:
        file.setparams((1, 2, dicow.RATE, 0, "NONE", ""))
        file.writeframes(pcm)
    given = json.loads(run(str(audio), "--turns", str(rttm), "--json"))
check("the same turns given as RTTM: the same words, under the RTTM's names",
      [s["text"] for s in given["segments"]] == [s["text"] for s in segments]
      and {s["speaker"] for s in given["segments"]} == {s["speaker"].replace("Speaker ", "voice-") for s in segments})

# What a recording of more than 55 min goes through, with a limit of 20 s.
worker = dicow.Worker([dicow.WORKER, "worker", dicow.file_of(dicow.MODEL["q5"])])
try:
    parts = dicow.transcribe(worker, pcm, turns, limit=20, search=10)
finally:
    worker.close()
check("cut in two parts: the same speakers, up to the end",
      {s["speaker"] for s in parts["segments"]} == {s["speaker"] for s in segments}
      and parts["segments"][-1]["end"] > 25)
