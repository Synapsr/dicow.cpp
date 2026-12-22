"""Answers as sondine-dicow-worker.cpp does, one segment per turn, no model."""
import json
import sys


def put(message):
    print(json.dumps(message), flush=True)


put({"type": "ready"})
for line in sys.stdin:
    message = json.loads(line)
    if message["type"] != "transcribe":
        continue
    if message.get("language") == "xx":
        put({"type": "error", "id": "1", "error": {"message": "this model does not take that language"}})
        continue
    turns = message["turns"]
    first = {}
    for voice, start, _ in turns:
        first[voice] = min(start, first.get(voice, start))
    order = sorted(first, key=lambda voice: (first[voice], voice))
    put({"type": "progress", "id": "1", "done": 0.5})
    put({"type": "end", "id": "1", "languages": ["en"],
         "segments": [{"start": a, "end": b, "text": "two words", "speaker": order.index(v)} for v, a, b in turns],
         "tokens": [token for _, a, b in turns for token in (
             {"start": a, "end": (a + b) / 2, "text": "two"}, {"start": (a + b) / 2, "end": b, "text": " words"})]})
