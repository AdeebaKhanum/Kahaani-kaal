"""POST /stories -> {story_id, upload_url, upload_headers}. Client PUTs audio to upload_url."""
import time

from kahaani import config, notify, store
from ._http import body_of, resp

EXT = config.AUDIO_EXT


def _name(v):
    return v.strip()[:40] if isinstance(v, str) and v.strip() else None


def handler(event, _ctx):
    body = body_of(event)
    ctype = str(body.get("content_type", "audio/webm")).split(";")[0].strip().lower()
    if ctype not in EXT:
        return resp(400, {"error": f"unsupported content_type; use one of {sorted(EXT)}"})

    story_id = store.new_story_id()
    audio_key = f"uploads/{story_id}/original.{EXT[ctype]}"
    item = {
        "story_id": story_id, "status": store.UPLOAD_PENDING, "progress": "Waiting for the recording…",
        "audio_key": audio_key, "approved": False, "created_at": int(time.time()),
        "expires_at": int(time.time()) + 30 * 24 * 3600,
    }
    for k in ("grandparent_name", "grandchild_name"):
        if _name(body.get(k)):
            item[k] = _name(body[k])
    email = str(body.get("grandparent_email", "")).strip().lower()
    notify_ok = False
    if config.TOPIC_ARN and notify.valid_email(email):
        item["grandparent_email"] = email
        try:
            notify.subscribe(config.TOPIC_ARN, email)
            notify_ok = True
        except Exception:  # noqa: BLE001  never block story creation on notifications
            pass
    store.table().put_item(Item=item)
    return resp(200, {"notify_confirmation_sent": notify_ok,
        "story_id": story_id,
        "upload_url": store.presign_put(audio_key, ctype),
        "upload_headers": {"Content-Type": ctype},
    })
