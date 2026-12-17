"""GET /stories/{id} -> status + (when READY) the story with presigned asset URLs."""
import json

from kahaani import store
from ._http import resp, story_id_of


def handler(event, _ctx):
    story_id = story_id_of(event)
    item = store.get_item(story_id) if story_id else None
    if not item:
        return resp(404, {"error": "story not found"})

    out = {
        "story_id": story_id, "status": item["status"], "progress": item.get("progress", ""),
        "approved": bool(item.get("approved")), "error": item.get("error"),
        "plays": [json.loads(x) for x in item.get("plays", [])][-10:],
        "play_count": len(item.get("plays", [])),
    }
    story = store.load_story(item)
    if item["status"] == store.READY and story:
        scenes = []
        for s in story["scenes"]:
            scenes.append({
                "id": s["id"], "text": s["text"], "is_ending": s["is_ending"], "choices": s["choices"],
                "audio_url": store.presign_get(s["audio_key"]) if s.get("audio_key") else None,
                "image_url": store.presign_get(s["image_key"]) if s.get("image_key") else None,
            })
        segs = json.loads(item.get("segments", "{}"))
        out["story"] = {
            "title": story["title"], "language": story["language"], "moral": story["moral"],
            "start_scene": story["start_scene"], "scenes": scenes,
            "grandparent": {
                "grandparent_name": item.get("grandparent_name"),
                "grandchild_name": item.get("grandchild_name"),
                "audio_url": store.presign_get(item["audio_key"]),
                "opening": segs.get("opening"), "closing": segs.get("closing"),
            },
        }
    return resp(200, out)
