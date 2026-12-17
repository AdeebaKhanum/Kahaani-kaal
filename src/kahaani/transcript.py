"""Parse Amazon Transcribe JSON and pick the grandparent's 'real voice' clips.

We never cut audio. We keep the original recording and store start/end offsets;
the player seeks to those offsets. No ffmpeg needed.
"""
SENT_END = {".", "?", "!", "।", "॥"}
OPEN_MIN, OPEN_MAX = 8.0, 20.0
CLOSE_MIN, CLOSE_MAX = 6.0, 20.0


def parse_transcribe_json(data):
    results = data["results"]
    text = (results["transcripts"][0]["transcript"] if results.get("transcripts") else "").strip()
    sentences, cur = [], []
    for item in results.get("items", []):
        content = item["alternatives"][0]["content"]
        if item["type"] == "pronunciation":
            cur.append((float(item["start_time"]), float(item["end_time"]), content))
        elif item["type"] == "punctuation" and content in SENT_END and cur:
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)
    opening, closing = pick_segments(sentences)
    return {
        "text": text,
        "language_code": results.get("language_code") or data.get("language_code") or "en-IN",
        "word_count": len(text.split()),
        "opening": opening,
        "closing": closing,
    }


def pick_segments(sentences):
    if not sentences:
        return None, None
    opening = _forward(sentences)
    closing = _backward(sentences)
    if opening and closing and closing["start"] < opening["end"] + 1.0:
        closing = None  # story too short to have distinct bookends
    return opening, closing


def _forward(sentences):
    picked = []
    for s in sentences:
        picked.extend(s)
        if picked[-1][1] - picked[0][0] >= OPEN_MIN:
            break
    t0 = picked[0][0]
    words = [w for w in picked if w[1] - t0 <= OPEN_MAX] or picked[:1]
    return _seg(words)


def _backward(sentences):
    picked = []
    for s in reversed(sentences):
        picked = s + picked
        if picked[-1][1] - picked[0][0] >= CLOSE_MIN:
            break
    t1 = picked[-1][1]
    words = [w for w in picked if t1 - w[0] <= CLOSE_MAX] or picked[-1:]
    return _seg(words)


def _seg(words):
    return {
        "start": round(max(0.0, words[0][0] - 0.15), 2),
        "end": round(words[-1][1] + 0.3, 2),
        "text": " ".join(w[2] for w in words),
    }


def language_hint(language_code):
    return "hi" if str(language_code).lower().startswith("hi") else "en"
