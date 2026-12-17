"""Illustration generation with Amazon Nova Canvas. Best-effort: returns None on failure."""
import base64
import hashlib
import json
import logging
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from . import config

log = logging.getLogger(__name__)

STYLE_PREFIX = (
    "Gentle watercolor children's picture-book illustration, cozy Indian winter, "
    "warm lantern glow, soft fog, rich warm colors, friendly rounded characters, "
)
NEGATIVE = (
    "text, letters, words, watermark, signature, scary, dark, violence, blood, "
    "photorealistic, deformed, extra limbs, ugly, blurry"
)
SAFE_FALLBACK = "a cozy winter night in a small Indian village, warm glowing windows, soft fog, a tiny lantern"

_client = None


def _brt():
    global _client
    if _client is None:
        _client = boto3.client(
            "bedrock-runtime",
            region_name=config.IMAGE_MODEL_REGION,
            config=Config(read_timeout=120, retries={"max_attempts": 2, "mode": "standard"}),
        )
    return _client


def seed_for(story_id):
    """Per-story seed: scenes of one story share a seed for a more coherent look."""
    return int(hashlib.sha256(story_id.encode()).hexdigest(), 16) % 858993460


def build_prompt(image_prompt):
    return (STYLE_PREFIX + image_prompt)[:1000]


def _invoke(prompt, seed):
    body = {
        "taskType": "TEXT_IMAGE",
        "textToImageParams": {"text": prompt, "negativeText": NEGATIVE},
        "imageGenerationConfig": {
            "numberOfImages": 1, "width": 1024, "height": 768, "cfgScale": 7.0, "seed": seed,
        },
    }
    resp = _brt().invoke_model(
        modelId=config.IMAGE_MODEL_ID, body=json.dumps(body),
        accept="application/json", contentType="application/json",
    )
    data = json.loads(resp["body"].read())
    if data.get("error") or not data.get("images"):
        raise ValueError(f"image blocked/empty: {data.get('error')}")
    return base64.b64decode(data["images"][0])


def generate(image_prompt, seed):
    """Returns PNG bytes or None. Retries throttling; falls back to a safe prompt if filtered."""
    prompts = [build_prompt(image_prompt), build_prompt(SAFE_FALLBACK)]
    for p_idx, prompt in enumerate(prompts):
        for attempt in range(4):
            try:
                return _invoke(prompt, seed)
            except ClientError as e:
                code = e.response["Error"]["Code"]
                if code in ("ThrottlingException", "ServiceUnavailableException", "ModelTimeoutException"):
                    time.sleep(2 ** attempt)
                    continue
                log.error("image ClientError %s: %s", code, e)
                break
            except ValueError as e:  # content filter / empty -> try next (safer) prompt
                log.warning("image prompt %d rejected: %s", p_idx, e)
                break
    return None
