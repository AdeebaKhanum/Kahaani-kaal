"""Validate and describe a finished play-through (shared by Lambda and the local dev server)."""
import re
import time


def first_sentence(text):
    return re.split(r"(?<=[.!?।])\s", text.strip(), maxsplit=1)[0]


def make_play(story, path, now=None):
    """Re-validate the client's path against the real story graph. Raises ValueError if invalid.
    Choice labels come from the story, never from the client."""
    by_id = {s["id"]: s for s in story["scenes"]}
    if not isinstance(path, list) or not path or path[0] != story["start_scene"] or len(path) > 12:
        raise ValueError("invalid path")
    labels = []
    for a, b in zip(path, path[1:]):
        match = next((c for c in by_id.get(a, {}).get("choices", []) if c["next"] == b), None)
        if not match:
            raise ValueError(f"invalid step {a} -> {b}")
        labels.append(match["label"])
    ending = by_id.get(path[-1])
    if not ending or not ending["is_ending"]:
        raise ValueError("path does not reach an ending")
    return {"at": int(now or time.time()), "ending": ending["id"], "choices": labels,
            "ending_line": first_sentence(ending["text"])[:200]}
