"""Amazon Polly narration (Kajal: bilingual en-IN / hi-IN neural voice)."""
from xml.sax.saxutils import escape

import boto3

from . import config

_polly = None


def _client():
    global _polly
    if _polly is None:
        _polly = boto3.client("polly", region_name=config.REGION)
    return _polly


def language_code_for(story_language):
    return "en-IN" if story_language == "en" else "hi-IN"


def synthesize(text, story_language):
    ssml = f'<speak><prosody rate="{config.POLLY_RATE}">{escape(text)}</prosody></speak>'
    resp = _client().synthesize_speech(
        Text=ssml,
        TextType="ssml",
        OutputFormat="mp3",
        VoiceId=config.POLLY_VOICE,
        Engine="neural",
        LanguageCode=language_code_for(story_language),
    )
    return resp["AudioStream"].read()
