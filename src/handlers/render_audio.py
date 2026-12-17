from kahaani import polly, store


def handler(event, _ctx):
    key = f"stories/{event['story_id']}/audio/{event['scene_id']}.mp3"
    store.put_bytes(key, polly.synthesize(event["text"], event["language"]), "audio/mpeg")
    return {"scene_id": event["scene_id"], "audio_key": key}
