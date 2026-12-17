"""POST /stories/{id}/finish {path:[scene ids]} -> records the play and emails the grandparent."""
import json

from kahaani import config, notify, plays, store
from ._http import body_of, resp, story_id_of

MAX_NOTIFIED_PLAYS = 10


def handler(event, _ctx):
    story_id = story_id_of(event)
    item = store.get_item(story_id) if story_id else None
    if not item or item["status"] != store.READY:
        return resp(404, {"error": "story not found or not ready"})
    story = store.load_story(item)
    try:
        play = plays.make_play(story, body_of(event).get("path"))
    except ValueError as e:
        return resp(400, {"error": str(e)})
    store.table().update_item(
        Key={"story_id": story_id},
        UpdateExpression="SET plays = list_append(if_not_exists(plays, :e), :p)",
        ExpressionAttributeValues={":e": [], ":p": [json.dumps(play, ensure_ascii=False)]})

    notified, email = False, item.get("grandparent_email")
    if config.TOPIC_ARN and email and len(item.get("plays", [])) + 1 <= MAX_NOTIFIED_PLAYS:
        subject, message = notify.compose(item.get("grandchild_name") or "Your grandchild",
                                          story["title"], play["choices"], play["ending_line"], story["moral"])
        try:
            notify.publish(config.TOPIC_ARN, email, subject, message)
            notified = True
        except Exception:  # noqa: BLE001
            pass
    return resp(200, {"recorded": True, "notified": notified})
