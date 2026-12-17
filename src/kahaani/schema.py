"""Story-graph schema, normalisation and validation.

Pure Python (no AWS deps) so it is fast to unit test. The same validator is used by
the Strands agent tool (so the model gets precise errors and retries) and by tests.
"""
import re

LANGS = {"en", "hi", "hi-en"}
MIN_SCENES, MAX_SCENES = 4, 10
MAX_DEPTH = 5  # max scenes along any path
TEXT_MIN_WORDS, TEXT_MAX_WORDS = 15, 130
LABEL_MAX_WORDS = 9
IMAGE_PROMPT_MAX = 600
ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}$")

# Defence in depth for a kids' product. The prompt is the primary control.
BLOCKLIST = {
    "kill", "killed", "killing", "murder", "blood", "bloody", "gun", "guns", "knife",
    "weapon", "weapons", "die", "died", "dies", "dead", "death", "suicide", "sex",
    "sexy", "naked", "drug", "drugs", "alcohol", "beer", "wine", "whisky", "cigarette",
    "खून", "हथियार", "बंदूक", "मौत", "मर", "मरा", "मारा", "शराब",
}
_SPLIT = re.compile(r"[\s.,!?;:\"'()\[\]।॥—–\-]+")


class StoryValidationError(Exception):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _s(v):
    return v.strip() if isinstance(v, str) else ""


def _bool(v, default):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no", ""):
            return False
    return default


def normalize_story(raw):
    """Coerce model output into the canonical shape; unknown keys are dropped."""
    if not isinstance(raw, dict):
        raise StoryValidationError(["story must be a JSON object"])
    characters = []
    for c in raw.get("characters") or []:
        if isinstance(c, dict):
            characters.append({"name": _s(c.get("name")), "look": _s(c.get("look"))})
    scenes = []
    for sc in raw.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        choices = []
        for ch in sc.get("choices") or []:
            if isinstance(ch, dict):
                choices.append({"label": _s(ch.get("label")), "next": _s(ch.get("next")).lower()})
        scenes.append({
            "id": _s(sc.get("id")).lower(),
            "text": _s(sc.get("text")),
            "image_prompt": _s(sc.get("image_prompt")),
            "is_ending": _bool(sc.get("is_ending"), not choices),
            "choices": choices,
        })
    return {
        "title": _s(raw.get("title")),
        "language": _s(raw.get("language")).lower(),
        "moral": _s(raw.get("moral")),
        "characters": characters,
        "start_scene": _s(raw.get("start_scene")).lower(),
        "scenes": scenes,
    }


def _devanagari_ratio(text):
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters)


def _unsafe_words(text):
    return sorted({t for t in _SPLIT.split(text.lower()) if t in BLOCKLIST})


def validate_story(story):
    """Return a list of human-readable errors (empty list == valid)."""
    errs = []
    if not story["title"]:
        errs.append("title is empty")
    if story["language"] not in LANGS:
        errs.append(f"language must be one of {sorted(LANGS)}")
    if not story["moral"]:
        errs.append("moral is empty")

    scenes = story["scenes"]
    if not (MIN_SCENES <= len(scenes) <= MAX_SCENES):
        errs.append(f"need {MIN_SCENES}-{MAX_SCENES} scenes, got {len(scenes)}")

    ids = [s["id"] for s in scenes]
    seen = set()
    for i in ids:
        if not ID_RE.match(i):
            errs.append(f"scene id '{i}' invalid (lowercase letters/digits/underscore, start with a letter)")
        if i in seen:
            errs.append(f"duplicate scene id '{i}'")
        seen.add(i)
    idset = set(ids)

    if story["start_scene"] not in idset:
        errs.append(f"start_scene '{story['start_scene']}' is not a scene id")

    all_text = [story["title"], story["moral"]]
    for s in scenes:
        sid = s["id"]
        n = len(s["text"].split())
        if not (TEXT_MIN_WORDS <= n <= TEXT_MAX_WORDS):
            errs.append(f"scene '{sid}' text has {n} words; need {TEXT_MIN_WORDS}-{TEXT_MAX_WORDS}")
        if not s["image_prompt"]:
            errs.append(f"scene '{sid}' image_prompt is empty")
        elif len(s["image_prompt"]) > IMAGE_PROMPT_MAX:
            errs.append(f"scene '{sid}' image_prompt over {IMAGE_PROMPT_MAX} chars")
        elif _devanagari_ratio(s["image_prompt"]) > 0.05:
            errs.append(f"scene '{sid}' image_prompt must be in English")

        if s["is_ending"]:
            if s["choices"]:
                errs.append(f"ending scene '{sid}' must have no choices")
        else:
            if not (2 <= len(s["choices"]) <= 3):
                errs.append(f"scene '{sid}' needs 2-3 choices, has {len(s['choices'])}")
            labels = set()
            for c in s["choices"]:
                w = len(c["label"].split())
                if not (1 <= w <= LABEL_MAX_WORDS):
                    errs.append(f"scene '{sid}' choice label must be 1-{LABEL_MAX_WORDS} words: '{c['label']}'")
                if c["label"] in labels:
                    errs.append(f"scene '{sid}' has duplicate choice label '{c['label']}'")
                labels.add(c["label"])
                if c["next"] not in idset:
                    errs.append(f"scene '{sid}' choice points to unknown scene '{c['next']}'")
                if c["next"] == sid:
                    errs.append(f"scene '{sid}' choice points to itself")
                all_text.append(c["label"])
        all_text.append(s["text"])

        # script check so Polly pronounces correctly
        ratio = _devanagari_ratio(s["text"])
        if story["language"] == "hi" and ratio < 0.5:
            errs.append(f"scene '{sid}': language is 'hi' so text must be written in Devanagari script")
        if story["language"] == "en" and ratio > 0.1:
            errs.append(f"scene '{sid}': language is 'en' but text contains Devanagari")

    if sum(1 for s in scenes if s["is_ending"]) < 2:
        errs.append("need at least 2 ending scenes")

    bad = _unsafe_words(" ".join(all_text))
    if bad:
        errs.append(f"child-safety: remove or rephrase these words: {bad}")

    # Graph checks only if references are sound.
    if not errs:
        by_id = {s["id"]: s for s in scenes}
        state, depth = {}, {}

        def dfs(n):
            if state.get(n) == 1:
                raise StoryValidationError([f"story graph has a cycle through '{n}'"])
            if state.get(n) == 2:
                return depth[n]
            state[n] = 1
            d = 1 + max([dfs(c["next"]) for c in by_id[n]["choices"]] or [0])
            state[n], depth[n] = 2, d
            return d

        try:
            longest = dfs(story["start_scene"])
            if longest > MAX_DEPTH:
                errs.append(f"longest path is {longest} scenes; max is {MAX_DEPTH}")
            unreachable = idset - set(state)
            if unreachable:
                errs.append(f"unreachable scenes: {sorted(unreachable)}")
        except StoryValidationError as e:
            errs.extend(e.errors)
    return errs


def check_story(raw):
    """Normalise + validate. Returns clean story or raises StoryValidationError."""
    story = normalize_story(raw)
    errs = validate_story(story)
    if errs:
        raise StoryValidationError(errs)
    return story
