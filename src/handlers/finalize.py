"""Merge per-scene asset keys into the story and mark it READY."""
import json

from kahaani import store


def handler(event, _ctx):
    story_id = event["story_id"]
    story = store.load_story(store.get_item(story_id))
    audio, image = {}, {}
    for branch_results in event["rendered"]:          # one [audio, image] pair per scene
        for r in branch_results:
            if r.get("audio_key"):
                audio[r["scene_id"]] = r["audio_key"]
            if "image_key" in r and r["image_key"]:
                image[r["scene_id"]] = r["image_key"]
    for s in story["scenes"]:
        s["audio_key"] = audio.get(s["id"])
        s["image_key"] = image.get(s["id"])
    missing_audio = [s["id"] for s in story["scenes"] if not s["audio_key"]]
    if missing_audio:
        raise RuntimeError(f"missing narration for scenes {missing_audio}")
    store.update(story_id, story=json.dumps(story, ensure_ascii=False),
                 status=store.READY, progress="Your story is ready!")
    return {"story_id": story_id, "status": store.READY}
