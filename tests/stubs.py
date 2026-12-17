"""Test-only stand-ins for AWS so the server/API logic can be exercised offline."""
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def install(dev):
    from kahaani import agent as agent_mod, images, polly
    from kahaani.schema import check_story

    golden = json.loads((ROOT / "samples" / "golden_story_en.json").read_text())

    words = [{"type": "pronunciation", "start_time": str(i * .5), "end_time": str(i * .5 + .4),
              "alternatives": [{"content": f"w{i}"}]} for i in range(60)]
    for i in (9, 19, 29, 39, 49, 59):
        words.insert(i + 1 + (i // 10), {"type": "punctuation", "alternatives": [{"content": "."}]})
    fake_json = {"results": {"transcripts": [{"transcript": " ".join(f"w{i}" for i in range(60))}],
                             "items": words, "language_code": "en-IN"}}
    from kahaani import transcript as tx
    dev.transcribe_audio = lambda sid: tx.parse_transcribe_json(fake_json)
    agent_mod.weave_story = lambda *a, **k: {**check_story(golden), "attempts": 1}
    polly.synthesize = lambda text, lang: b"ID3" + text.encode()[:50]
    images.generate = lambda prompt, seed: None if "banyan" in prompt else PNG
