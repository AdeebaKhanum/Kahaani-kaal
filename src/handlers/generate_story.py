"""Run the Strands agent, persist the story graph, emit per-scene render jobs."""
from kahaani import images, store
from kahaani.agent import StoryGenerationError, weave_story  # noqa: F401  (error type surfaces by name)

import json


def handler(event, _ctx):
    story_id = event["story_id"]
    item = store.get_item(story_id)
    story = weave_story(
        item["transcript"], item.get("language_hint", "en"),
        item.get("grandparent_name"), item.get("grandchild_name"),
    )
    story["story_id"] = story_id
    store.update(story_id, story=json.dumps(story, ensure_ascii=False))
    seed = images.seed_for(story_id)
    return {"scenes": [
        {"story_id": story_id, "scene_id": s["id"], "text": s["text"],
         "image_prompt": s["image_prompt"], "language": story["language"], "seed": seed}
        for s in story["scenes"]
    ]}
