"""Amazon Polly narration (Kajal: bilingual en-IN / hi-IN neural voice)."""
import re
import time
from xml.sax.saxutils import escape

import boto3
from botocore.exceptions import ClientError

from . import config

_polly = None
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _client():
    global _polly
    if _polly is None:
        _polly = boto3.client("polly", region_name=config.REGION)
    return _polly


def language_code_for(story_language):
    return "en-IN" if story_language == "en" else "hi-IN"


def build_ssml(text):
    clean = _CTRL.sub(" ", text or "").strip()
    return f'<speak><prosody rate="{config.POLLY_RATE}">{escape(clean)}</prosody></speak>'


def synthesize(text, story_language):
    ssml = build_ssml(text)
    lang = language_code_for(story_language)
    for attempt in range(4):
        try:
            resp = _client().synthesize_speech(
                Text=ssml,
                TextType="ssml",
                OutputFormat="mp3",
                VoiceId=config.POLLY_VOICE,
                Engine="neural",
                LanguageCode=lang,
            )
            return resp["AudioStream"].read()
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code in ("ThrottlingException", "ServiceUnavailableException") and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise
