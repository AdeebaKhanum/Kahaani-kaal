from kahaani.transcript import parse_transcribe_json, pick_segments


def _data(words, punct_after):
    items, t = [], 0.0
    for i, w in enumerate(words):
        items.append({"type": "pronunciation", "start_time": str(t), "end_time": str(t + 0.4),
                      "alternatives": [{"content": w}]})
        t += 0.5
        if i in punct_after:
            items.append({"type": "punctuation", "alternatives": [{"content": "."}]})
    return {"results": {"transcripts": [{"transcript": " ".join(words)}], "items": items, "language_code": "hi-IN"}}


def test_opening_and_closing_picked_and_ordered():
    words = [f"w{i}" for i in range(120)]            # ~60 seconds
    ends = {i for i in range(9, 120, 10)}            # a sentence every 10 words (5s)
    info = parse_transcribe_json(_data(words, ends))
    o, c = info["opening"], info["closing"]
    assert o["start"] == 0.0 and 8.0 <= o["end"] <= 20.5
    assert c["start"] > o["end"] and c["end"] <= 60.5
    assert info["language_code"] == "hi-IN" and info["word_count"] == 120


def test_no_punctuation_is_capped():
    words = [f"w{i}" for i in range(200)]            # 100s, no punctuation at all
    info = parse_transcribe_json(_data(words, set()))
    assert info["opening"]["end"] - info["opening"]["start"] <= 20.6
    c = info["closing"]                              # still gets a capped closing clip from the end
    assert c["end"] - c["start"] <= 20.6 and c["start"] > info["opening"]["end"]


def test_short_story_has_no_closing():
    info = parse_transcribe_json(_data(["a", "b", "c", "d"], {3}))
    assert info["opening"] and info["closing"] is None


def test_empty_items():
    assert pick_segments([]) == (None, None)
