import copy
import json
from pathlib import Path

import pytest

from kahaani.schema import StoryValidationError, check_story, normalize_story, validate_story

GOLDEN = json.loads((Path(__file__).parent.parent / "samples" / "golden_story_en.json").read_text())


def errs(story):
    return validate_story(normalize_story(story))


def test_golden_story_is_valid():
    assert check_story(GOLDEN)["start_scene"] == "s1"


def mutate(fn):
    s = copy.deepcopy(GOLDEN); fn(s); return errs(s)


def test_unknown_choice_target():
    assert any("unknown scene" in e for e in mutate(lambda s: s["scenes"][0]["choices"][0].update(next="nope")))


def test_cycle_detected():
    def f(s):
        s["scenes"][1]["choices"][0]["next"] = "s1"
    assert any("cycle" in e for e in mutate(f))


def test_unreachable_scene():
    def f(s):
        s["scenes"][0]["choices"][1]["next"] = "a1"  # b1 becomes unreachable
        s["scenes"][2]["id"] = "b1"
    assert any("unreachable" in e for e in mutate(f))


def test_ending_with_choices_rejected():
    assert any("no choices" in e for e in mutate(lambda s: s["scenes"][3].update(choices=[{"label": "x", "next": "s1"}])))


def test_non_ending_needs_two_choices():
    assert any("2-3 choices" in e for e in mutate(lambda s: s["scenes"][0].update(choices=s["scenes"][0]["choices"][:1])))


def test_safety_blocklist():
    def f(s): s["scenes"][0]["text"] += " The sparrow found a knife."
    assert any("child-safety" in e for e in mutate(f))


def test_hindi_must_be_devanagari():
    assert any("Devanagari" in e for e in mutate(lambda s: s.update(language="hi")))


def test_english_must_not_be_devanagari():
    def f(s): s["scenes"][0]["text"] = "चिंटू गौरैया सुबह कोहरे में पेड़ पर बैठी थी और बहुत ठंड थी उसे सूरज की तलाश थी" 
    assert any("contains Devanagari" in e for e in mutate(f))


def test_image_prompt_too_long():
    assert any("image_prompt over" in e for e in mutate(lambda s: s["scenes"][0].update(image_prompt="a" * 700)))


def test_non_dict_rejected():
    with pytest.raises(StoryValidationError):
        check_story("not a story")


def test_missing_is_ending_inferred_from_choices():
    s = copy.deepcopy(GOLDEN)
    for sc in s["scenes"]:
        sc.pop("is_ending")
    assert check_story(s)


def test_finish_path_logic_uses_valid_graph_edges():
    # every consecutive pair on every root->ending path must exist as a choice
    story = check_story(GOLDEN)
    by_id = {s["id"]: s for s in story["scenes"]}
    def walk(n, path):
        if by_id[n]["is_ending"]:
            yield path; return
        for c in by_id[n]["choices"]:
            yield from walk(c["next"], path + [c["next"]])
    paths = list(walk("s1", ["s1"]))
    assert len(paths) == 4 and all(by_id[p[-1]]["is_ending"] for p in paths)
