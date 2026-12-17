import json
from pathlib import Path

import pytest

from kahaani.plays import make_play
from kahaani.schema import check_story

S = check_story(json.loads((Path(__file__).parent.parent / "samples" / "golden_story_en.json").read_text()))


def test_valid_path_labels_come_from_server():
    p = make_play(S, ["s1", "b1", "end_b"], now=1)
    assert p["choices"] == ["Follow the sound of the bell", "Ask the banyan tree for help"]
    assert p["ending"] == "end_b" and p["ending_line"].startswith("The old banyan")


@pytest.mark.parametrize("path", [["a1", "end_a"], ["s1", "end_a"], ["s1", "a1"], [], "x", ["s1"] + ["a1"] * 12])
def test_invalid_paths_rejected(path):
    with pytest.raises(ValueError):
        make_play(S, path)
