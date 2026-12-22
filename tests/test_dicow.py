"""Everything that needs no model, no whisper.cpp and no network: `python3 tests/test_dicow.py`."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from importlib.machinery import SourceFileLoader
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
loader = SourceFileLoader("dicow", str(ROOT / "dicow"))
dicow = importlib.util.module_from_spec(importlib.util.spec_from_loader("dicow", loader))
loader.exec_module(dicow)

RTTM = """\
SPEAKER meeting 1 0.50 4.20 <NA> <NA> Alice <NA> <NA>
SPEAKER meeting 1 3.90 2.10 <NA> <NA> Bob <NA> <NA>
SPEAKER meeting 1 6.40 1.00 <NA> <NA> Alice <NA> <NA>
"""


class SharedSources(unittest.TestCase):
    def test_turns_and_masks_in_c(self):
        """Sondine's own test of the turns, the STNO masks and the choice of the language."""
        with tempfile.TemporaryDirectory() as out:
            binary = Path(out) / "dicow-turns-test"
            sources = [ROOT / "sondine" / name for name in ("dicow-turns-test.c", "dicow-turns.c", "worker-io.c")]
            subprocess.run([shutil.which("cc") or "clang", "-std=gnu17", "-Wall", "-Wextra", "-o", binary,
                            *sources, "-lm", "-lpthread"], check=True)
            fixtures = ("transcribe-turns.jsonl", "transcribe-turns-invalid.jsonl", "language.tsv", "language-windows.tsv")
            subprocess.run([binary, *(ROOT / "sondine" / name for name in fixtures)], check=True)

    def test_patch_is_the_pinned_one(self):
        self.assertEqual(dicow.sha256(ROOT / "sondine" / "whisper-cpp-dicow.patch"), dicow.pins()["patch_sha256"])
        self.assertRegex((ROOT / "sondine" / "COMMIT").read_text(), r"^[0-9a-f]{40}\n$")


class Turns(unittest.TestCase):
    def test_rttm(self):
        turns = dicow.read_rttm(";; a comment\n" + RTTM, "meeting")
        self.assertEqual([turn[0] for turn in turns], ["Alice", "Bob", "Alice"])
        self.assertAlmostEqual(turns[0][2], 4.70)
        self.assertEqual(dicow.by_appearance(turns), ["Alice", "Bob"])

    def test_rttm_of_several_recordings(self):
        both = RTTM + "SPEAKER other 1 0 1 <NA> <NA> Carol <NA> <NA>\n"
        self.assertEqual(dicow.read_rttm(both, "other"), [("Carol", 0.0, 1.0)])
        with self.assertRaisesRegex(dicow.Failure, "none is named third"):
            dicow.read_rttm(both, "third")

    def test_rttm_refused(self):
        for text in ("", "SPEAKER meeting 1 zero 1 <NA> <NA> A\n", "SPEAKER meeting 1 0 1\n",
                     "SPEAKER meeting 1 -1 1 <NA> <NA> A\n", "SPEAKER meeting 1 nan 1 <NA> <NA> A\n"):
            with self.assertRaises(dicow.Failure, msg=text):
                dicow.read_rttm(text, "meeting")

    def test_turns_past_the_end(self):
        dicow.check_turns([("A", 0, 10.4)], 10)
        with self.assertRaisesRegex(dicow.Failure, "about this recording"):
            dicow.check_turns([("A", 0, 11)], 10)

    def test_long_recordings_are_cut_in_a_silence(self):
        turns = [("A", 0, 80), ("B", 79, 85), ("A", 91, 95), ("A", 96, 190)]
        self.assertEqual(dicow.cuts(turns, 90, limit=100, search=30), [(0.0, 90)])
        self.assertEqual(dicow.cuts(turns, 180, limit=100, search=30), [(0.0, 88.0), (88.0, 180)])
        # Nobody ever stops: cut at the limit.
        self.assertEqual(dicow.cuts([("A", 0, 250)], 250, limit=100, search=30),
                         [(0.0, 100.0), (100.0, 200.0), (200.0, 250)])


class Transcription(unittest.TestCase):
    def test_worker_protocol_and_parts(self):
        """A fake worker: the speakers and the times come back right across two parts."""
        worker = dicow.Worker([sys.executable, ROOT / "tests" / "fake_worker.py"])
        try:
            # Bob is alone in the second part, where the worker calls him voice 0.
            turns = [("Alice", 0.0, 4.0), ("Bob", 3.0, 5.0), ("Bob", 9.0, 15.0)]
            result = dicow.transcribe(worker, bytes(15 * dicow.RATE * 2), turns, limit=10, search=6)
        finally:
            worker.close()
        self.assertEqual(result["language"], "en")
        self.assertEqual([(s["speaker"], s["start"], s["end"]) for s in result["segments"]],
                         [("Alice", 0.0, 4.0), ("Bob", 3.0, 5.0), ("Bob", 9.0, 15.0)])
        self.assertEqual([w["text"] for w in result["segments"][2]["words"]], ["two", "words"])
        self.assertEqual(result["segments"][2]["words"][0]["start"], 9.0)

    def test_worker_errors_are_told(self):
        worker = dicow.Worker([sys.executable, ROOT / "tests" / "fake_worker.py"])
        try:
            with self.assertRaisesRegex(dicow.Failure, "does not take that language"):
                dicow.transcribe(worker, bytes(dicow.RATE * 2), [("A", 0, 1)], "xx")
        finally:
            worker.close()


class Output(unittest.TestCase):
    RESULT = {"language": "en", "duration": 3725.0, "segments": [
        {"start": 1.5, "end": 2.25, "speaker": "Alice", "text": "invented words",
         "words": [{"start": 1.5, "end": 1.9, "text": "invented"}, {"start": 1.9, "end": 2.25, "text": "words"}]},
        {"start": 3723.004, "end": 3724.9996, "speaker": "Bob", "text": "déjà", "words": []}]}

    def test_text(self):
        self.assertEqual(dicow.as_text(self.RESULT), "[00:00:01] Alice: invented words\n[01:02:03] Bob: déjà\n")

    def test_srt(self):
        self.assertEqual(dicow.as_srt(self.RESULT),
                         "1\n00:00:01,500 --> 00:00:02,250\nAlice: invented words\n\n"
                         "2\n01:02:03,004 --> 01:02:05,000\nBob: déjà\n\n")

    def test_json(self):
        self.assertEqual(json.loads(dicow.as_json(self.RESULT)), self.RESULT)


class Audio(unittest.TestCase):
    def test_wave(self):
        with tempfile.TemporaryDirectory() as out:
            path = Path(out) / "a.wav"
            for rate, fits in ((dicow.RATE, True), (44100, False)):
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, 2, rate, 0, "NONE", ""))
                    file.writeframes(b"\1\2" * 100)
                if fits:
                    self.assertEqual(dicow.read_wave(path), b"\1\2" * 100)
                else:
                    self.assertRaises(wave.Error, dicow.read_wave, path)


class Pins(unittest.TestCase):
    def test_every_download_is_pinned(self):
        for item in (*dicow.MODEL.values(), dicow.DIARIZER, dicow.SPEECH_ZIP, dicow.DEMO):
            self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", item["sha256"]), item["name"])


if __name__ == "__main__":
    unittest.main()
