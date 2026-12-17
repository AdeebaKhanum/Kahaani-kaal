"""Step Functions helper: set status/progress, or mark FAILED with a friendly message."""
import json

from kahaani import store

FRIENDLY = {
    "TranscriptTooShort": "We couldn't hear enough of the story. Please record at least a few sentences.",
    "StoryGenerationError": "We couldn't turn this recording into a safe story. Please try again.",
}


def handler(event, _ctx):
    story_id = event["story_id"]
    err = event.get("error")
    if err:
        code = err.get("Error", "Error")
        # Custom Lambda errors carry their type in 'Error'; fall back to a generic message.
        msg = FRIENDLY.get(code, "Something went wrong while making the story. Please try again.")
        detail = err.get("Cause", "")
        try:
            detail = json.loads(detail).get("errorMessage", detail)
        except (ValueError, AttributeError):
            pass
        store.update(story_id, status=store.FAILED, progress="Failed", error=msg, error_detail=str(detail)[:500])
        return {"ok": True}
    store.update(story_id, status=event["status"], progress=event.get("progress", ""))
    return {"ok": True}
