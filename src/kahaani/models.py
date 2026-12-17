"""Find a Bedrock text model that actually works in THIS account (access + region differ per account)."""
import logging

import boto3

from . import config

log = logging.getLogger(__name__)

CANDIDATES = [
    (config.TEXT_MODEL_ID, config.TEXT_MODEL_REGION),
    ("apac.anthropic.claude-sonnet-4-20250514-v1:0", "ap-south-1"),
    ("apac.amazon.nova-pro-v1:0", "ap-south-1"),
    ("us.anthropic.claude-sonnet-4-20250514-v1:0", "us-east-1"),
    ("us.amazon.nova-pro-v1:0", "us-east-1"),
]


def find_working_text_model(verbose=True):
    """Returns (model_id, region) or None. Costs a fraction of a cent."""
    seen = set()
    for model_id, region in CANDIDATES:
        if (model_id, region) in seen:
            continue
        seen.add((model_id, region))
        try:
            boto3.client("bedrock-runtime", region_name=region).converse(
                modelId=model_id, messages=[{"role": "user", "content": [{"text": "Say hi."}]}],
                inferenceConfig={"maxTokens": 10})
            if verbose:
                print(f"   [ OK ] text model {model_id} @ {region}")
            return model_id, region
        except Exception as e:  # noqa: BLE001
            if verbose:
                print(f"   [ -- ] {model_id} @ {region}: {type(e).__name__}: {str(e)[:110]}")
    return None
