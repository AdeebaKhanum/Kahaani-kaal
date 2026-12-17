#!/usr/bin/env python3
"""Day-1 preflight: confirms your AWS account can actually run every service we need.
Usage: python scripts/check_env.py [--images]   (--images makes one ~$0.04 Nova Canvas call)
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import boto3  # noqa: E402
from kahaani import config, images, models  # noqa: E402


def step(name, fn):
    try:
        print(f"[ OK ] {name}: {fn()}")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[FAIL] {name}: {type(e).__name__}: {str(e)[:300]}")
        return False


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--images", action="store_true")
    a = ap.parse_args()
    r = config.REGION
    print(f"region={r} text_model={config.TEXT_MODEL_ID}@{config.TEXT_MODEL_REGION} image={config.IMAGE_MODEL_ID}@{config.IMAGE_MODEL_REGION}\n")
    ok = [
        step("credentials", lambda: boto3.client("sts").get_caller_identity()["Arn"]),
        step("polly Kajal hi-IN", lambda: [v["Id"] for v in boto3.client("polly", region_name=r).describe_voices(
            Engine="neural", LanguageCode="hi-IN")["Voices"]]),
        step("polly Kajal en-IN", lambda: [v["Id"] for v in boto3.client("polly", region_name=r).describe_voices(
            Engine="neural", LanguageCode="en-IN")["Voices"]]),
        step("transcribe access", lambda: f"{len(boto3.client('transcribe', region_name=r).list_transcription_jobs(MaxResults=1)['TranscriptionJobSummaries'])} jobs visible"),
        step("bedrock text model", lambda: models.find_working_text_model() or (_ for _ in ()).throw(
            RuntimeError("no usable model; enable access in Bedrock console -> Model access"))),
    ]
    if a.images:
        ok.append(step("nova canvas", lambda: f"{len(images.generate('a small sparrow in a red scarf', 1) or b'')} bytes"))
    sys.exit(0 if all(ok) else 1)


if __name__ == "__main__":
    main()
