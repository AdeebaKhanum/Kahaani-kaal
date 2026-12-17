"""After Transcribe: parse output, pick grandparent voice clips, save to DynamoDB."""
import json

from kahaani import config, store
from kahaani.transcript import language_hint, parse_transcribe_json


class TranscriptTooShort(Exception):
    pass


def handler(event, _ctx):
    story_id = event["story_id"]
    obj = store.s3().get_object(Bucket=config.BUCKET_NAME, Key=f"transcripts/{story_id}.json")
    info = parse_transcribe_json(json.loads(obj["Body"].read()))
    if info["word_count"] < config.MIN_TRANSCRIPT_WORDS:
        raise TranscriptTooShort(f"only {info['word_count']} words transcribed")
    store.update(
        story_id,
        transcript=info["text"], language_code=info["language_code"],
        language_hint=language_hint(info["language_code"]),
        segments=json.dumps({"opening": info["opening"], "closing": info["closing"]}),
    )
    return {"language_code": info["language_code"], "word_count": info["word_count"]}
