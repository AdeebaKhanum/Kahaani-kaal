"""Best effort: an image failure must never fail the story (player shows a placeholder)."""
import logging

from kahaani import images, store

log = logging.getLogger(__name__)


def handler(event, _ctx):
    out = {"scene_id": event["scene_id"], "image_key": None}
    try:
        png = images.generate(event["image_prompt"], event["seed"])
        if png:
            key = f"stories/{event['story_id']}/img/{event['scene_id']}.png"
            store.put_bytes(key, png, "image/png")
            out["image_key"] = key
    except Exception:  # noqa: BLE001
        log.exception("image render failed for %s", event.get("scene_id"))
    return out
