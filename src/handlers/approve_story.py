"""POST /stories/{id}/approve -> grandparent approves the generated story for the child."""
from kahaani import store
from ._http import body_of, resp, story_id_of


def handler(event, _ctx):
    story_id = story_id_of(event)
    item = store.get_item(story_id) if story_id else None
    if not item:
        return resp(404, {"error": "story not found"})
    if item["status"] != store.READY:
        return resp(409, {"error": "story is not ready yet"})
    approved = body_of(event).get("approved", True) is not False
    store.update(story_id, approved=approved)
    return resp(200, {"story_id": story_id, "approved": approved})
