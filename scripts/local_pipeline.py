#!/usr/bin/env python3
"""Run the whole story pipeline locally (no deploy needed). Day-1 workhorse.

Examples
  # from a transcript text file (skips Transcribe)
  python scripts/local_pipeline.py --transcript samples/sample_transcript_en.txt --out out/demo1

  # from a real recording (uses S3 + Transcribe; needs --bucket)
  python scripts/local_pipeline.py --audio my_story.m4a --bucket my-bucket --out out/demo2

  # open the result
  cd out/demo1 && python -m http.server 8000   # then visit http://localhost:8000/preview.html
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from kahaani import images, polly, transcript as tx  # noqa: E402
from kahaani.agent import weave_story  # noqa: E402


def transcribe(audio_path, bucket, region):
    import boto3
    s3 = boto3.client("s3", region_name=region)
    tr = boto3.client("transcribe", region_name=region)
    job = f"kk-local-{int(time.time())}"
    key = f"local/{job}/{audio_path.name}"
    s3.upload_file(str(audio_path), bucket, key)
    tr.start_transcription_job(
        TranscriptionJobName=job, Media={"MediaFileUri": f"s3://{bucket}/{key}"},
        IdentifyLanguage=True, LanguageOptions=["en-IN", "hi-IN"],
        OutputBucketName=bucket, OutputKey=f"local/{job}/transcript.json")
    print("transcribing", end="", flush=True)
    while True:
        st = tr.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]["TranscriptionJobStatus"]
        if st in ("COMPLETED", "FAILED"):
            break
        print(".", end="", flush=True); time.sleep(4)
    print(f" {st}")
    if st == "FAILED":
        sys.exit("Transcribe failed")
    data = json.loads(s3.get_object(Bucket=bucket, Key=f"local/{job}/transcript.json")["Body"].read())
    return tx.parse_transcribe_json(data)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--transcript", type=Path)
    g.add_argument("--audio", type=Path)
    ap.add_argument("--bucket")
    ap.add_argument("--lang", default="en", choices=["en", "hi"], help="language hint for --transcript")
    ap.add_argument("--grandparent"); ap.add_argument("--grandchild")
    ap.add_argument("--out", type=Path, default=Path("out/story"))
    ap.add_argument("--no-images", action="store_true")
    a = ap.parse_args()
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1"

    out = a.out; (out / "audio").mkdir(parents=True, exist_ok=True); (out / "img").mkdir(exist_ok=True)
    grandparent = {"grandparent_name": a.grandparent, "grandchild_name": a.grandchild,
                   "audio_url": None, "opening": None, "closing": None}

    if a.transcript:
        text, hint = a.transcript.read_text(encoding="utf-8").strip(), a.lang
    else:
        if not a.bucket:
            sys.exit("--audio needs --bucket")
        info = transcribe(a.audio, a.bucket, region)
        text, hint = info["text"], tx.language_hint(info["language_code"])
        shutil.copy(a.audio, out / a.audio.name)
        grandparent.update(audio_url=a.audio.name, opening=info["opening"], closing=info["closing"])
    print(f"transcript: {len(text.split())} words, language hint: {hint}")

    t0 = time.time()
    story = weave_story(text, hint, a.grandparent, a.grandchild)
    print(f"story: '{story['title']}' ({len(story['scenes'])} scenes, {story['attempts']} attempt(s), {time.time()-t0:.0f}s)")

    seed = images.seed_for(story["title"])
    for s in story["scenes"]:
        (out / "audio" / f"{s['id']}.mp3").write_bytes(polly.synthesize(s["text"], story["language"]))
        s["audio_url"] = f"audio/{s['id']}.mp3"
        s["image_url"] = None
        if not a.no_images:
            png = images.generate(s["image_prompt"], seed)
            if png:
                (out / "img" / f"{s['id']}.png").write_bytes(png); s["image_url"] = f"img/{s['id']}.png"
            else:
                print(f"  ! no image for {s['id']} (placeholder will be used)")
        print(f"  rendered {s['id']}")

    story["grandparent"] = grandparent
    (out / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
    html = (ROOT / "scripts" / "preview_template.html").read_text(encoding="utf-8")
    payload = json.dumps(story, ensure_ascii=False).replace("</", "<\\/")
    (out / "preview.html").write_text(html.replace("__STORY_JSON__", payload), encoding="utf-8")
    print(f"\nDone. cd {out} && python -m http.server 8000  ->  http://localhost:8000/preview.html")


if __name__ == "__main__":
    main()
