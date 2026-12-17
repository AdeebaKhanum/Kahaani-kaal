#!/usr/bin/env python3
"""Kahaani-Kaal LIVE local server.

Serves the website AND the same API as the deployed backend, but runs on your laptop.
Every step is a REAL AWS call: Transcribe (speech->text), Bedrock via Strands (story),
Polly (narration), Nova Canvas (pictures), SNS (email to the grandparent).
No fixed/sample data anywhere. Stories are saved in ./.devdata

    python scripts/dev_server.py            # then open http://localhost:8000
"""
import argparse
import json
import logging
import mimetypes
import os
import re
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

os.environ.setdefault("AWS_REGION", "ap-south-1")
os.environ.setdefault("AWS_DEFAULT_REGION", os.environ["AWS_REGION"])
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from kahaani import agent as agent_mod  # noqa: E402
from kahaani import config, images, notify, plays, polly  # noqa: E402
from kahaani import transcript as tx  # noqa: E402

log = logging.getLogger("kahaani.dev")
WEB, DATA = ROOT / "web", ROOT / ".devdata"
LOCK = threading.RLock()
ITEMS = {}
STATE = {"bucket": None, "topic": None, "polly": True, "transcribe": True}
MIME = {".webm": "audio/webm", ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav",
        ".ogg": "audio/ogg", ".flac": "audio/flac", ".png": "image/png"}


class UserError(Exception):
    """Failure with a message safe to show to the grandparent."""


# ---------------------------------------------------------------- storage
def save(sid):
    (DATA / sid).mkdir(parents=True, exist_ok=True)
    (DATA / sid / "item.json").write_text(json.dumps(ITEMS[sid], ensure_ascii=False), encoding="utf-8")


def upd(sid, **kw):
    with LOCK:
        ITEMS[sid].update(kw)
        save(sid)


def load_all():
    for f in DATA.glob("*/item.json"):
        try:
            ITEMS[f.parent.name] = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    for it in ITEMS.values():  # a restart kills in-flight pipelines
        if it["status"] in ("QUEUED", "TRANSCRIBING", "WRITING", "RENDERING"):
            it.update(status="FAILED", error="The server restarted while this story was being made. Please record it again.")


# ---------------------------------------------------------------- pipeline (real AWS)
def transcribe_audio(sid):
    import boto3
    item, bucket = ITEMS[sid], STATE["bucket"]
    if not bucket:
        raise UserError("AWS S3/Transcribe is blocked by your account policy — please speak in Chrome/Edge or enter 20+ words in Story text.")
    path = DATA / sid / f"original.{item['ext']}"
    s3, tr = boto3.client("s3"), boto3.client("transcribe")
    key = f"dev/{sid}/original.{item['ext']}"
    s3.upload_file(str(path), bucket, key)
    job = f"kk-dev-{sid}-{int(time.time())}"
    tr.start_transcription_job(
        TranscriptionJobName=job, Media={"MediaFileUri": f"s3://{bucket}/{key}"},
        IdentifyLanguage=True, LanguageOptions=["en-IN", "hi-IN"],
        OutputBucketName=bucket, OutputKey=f"dev/{sid}/transcript.json")
    for _ in range(100):  # up to ~5 minutes
        j = tr.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]
        if j["TranscriptionJobStatus"] == "COMPLETED":
            data = json.loads(s3.get_object(Bucket=bucket, Key=f"dev/{sid}/transcript.json")["Body"].read())
            return tx.parse_transcribe_json(data)
        if j["TranscriptionJobStatus"] == "FAILED":
            raise UserError("We couldn't understand that recording: " + j.get("FailureReason", "unknown audio problem"))
        time.sleep(3)
    raise UserError("Transcription took too long. Please try a shorter recording.")


def render_scene(sid, scene, language, seed):
    d = DATA / sid
    (d / "audio").mkdir(exist_ok=True); (d / "img").mkdir(exist_ok=True)
    scene["audio_key"] = None
    if STATE.get("polly", True):
        try:
            (d / "audio" / f"{scene['id']}.mp3").write_bytes(polly.synthesize(scene["text"], language))
            scene["audio_key"] = f"audio/{scene['id']}.mp3"
        except Exception as e:  # noqa: BLE001
            log.warning("polly failed for %s (%s); browser speech fallback will be used", scene["id"], type(e).__name__)
    scene["image_key"] = None
    try:  # pictures are best-effort; a failed picture never kills the story
        png = images.generate(scene["image_prompt"], seed)
        if png:
            (d / "img" / f"{scene['id']}.png").write_bytes(png)
            scene["image_key"] = f"img/{scene['id']}.png"
        else:
            log.warning("no picture for scene %s (is Nova Canvas enabled in %s?)", scene["id"], config.IMAGE_MODEL_REGION)
    except Exception:  # noqa: BLE001
        log.exception("picture failed for %s", scene["id"])


def run_pipeline(sid):
    try:
        item = ITEMS[sid]
        upd(sid, status="TRANSCRIBING", progress="Listening to the story…")
        if not STATE.get("transcribe", True) and item.get("browser_transcript"):
            txt = item["browser_transcript"]
            audio_file = DATA / sid / f"original.{item['ext']}"
            has_voice = audio_file.exists() and audio_file.stat().st_size > 500
            opening = {"start": 0.0, "end": 12.0, "text": ""} if has_voice else None
            info = {"text": txt, "language_code": "en-IN", "word_count": len(txt.split()), "opening": opening, "closing": None}
        else:
            info = transcribe_audio(sid)
        log.info("[%s] transcript: %d words, %s", sid, info["word_count"], info["language_code"])
        if info["word_count"] < config.MIN_TRANSCRIPT_WORDS:
            raise UserError("We couldn't hear enough of the story. Please record at least a few sentences.")
        upd(sid, status="WRITING", progress="Writing the adventure…",
            segments={"opening": info["opening"], "closing": info["closing"]})

        story = None
        for attempt in (1, 2):
            try:
                story = agent_mod.weave_story(info["text"], tx.language_hint(info["language_code"]),
                                              item.get("grandparent_name"), item.get("grandchild_name"))
                break
            except agent_mod.StoryGenerationError:
                log.warning("[%s] story attempt %d failed", sid, attempt)
        if not story:
            raise UserError("We couldn't turn this recording into a safe story. Please try again.")
        log.info("[%s] story '%s' (%d scenes)", sid, story["title"], len(story["scenes"]))

        upd(sid, status="RENDERING", progress="Painting pictures and recording narration…")
        seed = images.seed_for(sid)
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(lambda sc: render_scene(sid, sc, story["language"], seed), story["scenes"]))
        upd(sid, story=story, status="READY", progress="Your story is ready!")
        log.info("[%s] READY", sid)
    except UserError as e:
        upd(sid, status="FAILED", progress="Failed", error=str(e))
    except Exception as e:  # noqa: BLE001
        log.exception("[%s] pipeline failed", sid)
        upd(sid, status="FAILED", progress="Failed", error="Something went wrong while making the story. Please try again.",
            error_detail=f"{type(e).__name__}: {str(e)[:400]}")


# ---------------------------------------------------------------- API (same shapes as the Lambda backend)
def api_create(body):
    ctype = str(body.get("content_type", "audio/webm")).split(";")[0].strip().lower()
    if ctype not in config.AUDIO_EXT:
        return 400, {"error": f"unsupported content_type; use one of {sorted(config.AUDIO_EXT)}"}
    sid = uuid.uuid4().hex[:12]
    item = {"story_id": sid, "status": "UPLOAD_PENDING", "progress": "Waiting for the recording…",
            "ext": config.AUDIO_EXT[ctype], "approved": False, "plays": [], "created_at": int(time.time())}
    for k in ("grandparent_name", "grandchild_name"):
        v = body.get(k)
        if isinstance(v, str) and v.strip():
            item[k] = v.strip()[:40]
    if isinstance(body.get("transcript"), str) and body["transcript"].strip():
        item["browser_transcript"] = body["transcript"].strip()[:8000]
    email, sent = str(body.get("grandparent_email", "")).strip().lower(), False
    if STATE["topic"] and notify.valid_email(email):
        item["grandparent_email"] = email
        try:
            notify.subscribe(STATE["topic"], email); sent = True
        except Exception:  # noqa: BLE001
            log.exception("SNS subscribe failed")
    with LOCK:
        ITEMS[sid] = item; save(sid)
    return 200, {"story_id": sid, "upload_url": f"/upload/{sid}", "upload_headers": {"Content-Type": ctype},
                 "notify_confirmation_sent": sent}


def api_start(sid):
    item = ITEMS.get(sid)
    if not item:
        return 404, {"error": "story not found"}
    f = DATA / sid / f"original.{item['ext']}"
    if not f.exists() or f.stat().st_size == 0:
        return 409, {"error": "audio not uploaded yet"}
    with LOCK:
        if item["status"] != "UPLOAD_PENDING":
            return 200, {"story_id": sid, "status": item["status"], "already_started": True}
        item["status"] = "QUEUED"; save(sid)
    threading.Thread(target=run_pipeline, args=(sid,), daemon=True).start()
    return 202, {"story_id": sid, "status": "QUEUED"}


def api_get(sid):
    item = ITEMS.get(sid)
    if not item:
        return 404, {"error": "story not found"}
    out = {"story_id": sid, "status": item["status"], "progress": item.get("progress", ""),
           "approved": bool(item.get("approved")), "error": item.get("error"),
           "plays": item.get("plays", [])[-10:], "play_count": len(item.get("plays", []))}
    if item["status"] == "READY" and item.get("story"):
        S, seg = item["story"], item.get("segments", {})
        url = lambda k: f"/files/{sid}/{k}" if k else None  # noqa: E731
        out["story"] = {
            "title": S["title"], "language": S["language"], "moral": S["moral"], "start_scene": S["start_scene"],
            "scenes": [{"id": s["id"], "text": s["text"], "is_ending": s["is_ending"], "choices": s["choices"],
                        "audio_url": url(s.get("audio_key")), "image_url": url(s.get("image_key"))} for s in S["scenes"]],
            "grandparent": {"grandparent_name": item.get("grandparent_name"), "grandchild_name": item.get("grandchild_name"),
                            "audio_url": url(f"original.{item['ext']}"),
                            "opening": seg.get("opening"), "closing": seg.get("closing")}}
    return 200, out


def api_approve(sid, body):
    item = ITEMS.get(sid)
    if not item:
        return 404, {"error": "story not found"}
    if item["status"] != "READY":
        return 409, {"error": "story is not ready yet"}
    upd(sid, approved=body.get("approved", True) is not False)
    return 200, {"story_id": sid, "approved": ITEMS[sid]["approved"]}


def api_finish(sid, body):
    item = ITEMS.get(sid)
    if not item or item["status"] != "READY":
        return 404, {"error": "story not found or not ready"}
    try:
        play = plays.make_play(item["story"], body.get("path"))
    except ValueError as e:
        return 400, {"error": str(e)}
    with LOCK:
        item["plays"].append(play); save(sid)
    notified, email = False, item.get("grandparent_email")
    if STATE["topic"] and email and len(item["plays"]) <= 10:
        subject, msg = notify.compose(item.get("grandchild_name") or "Your grandchild", item["story"]["title"],
                                      play["choices"], play["ending_line"], item["story"]["moral"])
        try:
            notify.publish(STATE["topic"], email, subject, msg); notified = True
        except Exception:  # noqa: BLE001
            log.exception("SNS publish failed")
    return 200, {"recorded": True, "notified": notified}


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        if "/stories/" not in self.path:  # keep the console readable (the UI polls)
            log.debug(fmt, *a)

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); self.wfile.write(b)

    def _body(self):
        try:
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return {}

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in (("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Methods", "GET,POST,PUT,OPTIONS"),
                     ("Access-Control-Allow-Headers", "*"), ("Content-Length", "0")):
            self.send_header(k, v)
        self.end_headers()

    def do_PUT(self):
        m = re.fullmatch(r"/upload/([\w-]+)", urlparse(self.path).path)
        item = ITEMS.get(m.group(1)) if m else None
        n = int(self.headers.get("Content-Length") or 0)
        if not item or not 0 < n <= config.MAX_AUDIO_BYTES:
            return self._json(400, {"error": "bad upload"})
        d = DATA / m.group(1); d.mkdir(parents=True, exist_ok=True)
        (d / f"original.{item['ext']}").write_bytes(self.rfile.read(n))
        self._json(200, {"ok": True})

    def do_POST(self):
        p = urlparse(self.path).path.rstrip("/")
        if p == "/stories":
            return self._json(*api_create(self._body()))
        m = re.fullmatch(r"/stories/([\w-]+)/(start|approve|finish)", p)
        if not m:
            return self._json(404, {"error": "not found"})
        sid, act = m.groups()
        if act == "start":
            return self._json(*api_start(sid))
        return self._json(*(api_approve if act == "approve" else api_finish)(sid, self._body()))

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/health":
            return self._json(200, {"ok": True, "region": config.REGION, "text_model": config.TEXT_MODEL_ID})
        m = re.fullmatch(r"/stories/([\w-]+)", p)
        if m:
            return self._json(*api_get(m.group(1)))
        m = re.fullmatch(r"/files/([\w-]+)/(.+)", p)
        if m:
            return self._file((DATA / m.group(1) / m.group(2)), DATA / m.group(1))
        rel = "index.html" if p in ("/", "") else p.lstrip("/")
        return self._file(WEB / rel, WEB)

    def _file(self, path, root):
        try:
            path = path.resolve(); path.relative_to(root.resolve())  # no path traversal
        except (ValueError, OSError):
            return self._json(404, {"error": "not found"})
        if not path.is_file():
            return self._json(404, {"error": "not found"})
        size = path.stat().st_size
        ctype = MIME.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        start, end, code = 0, size - 1, 200
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if rng and (rng.group(1) or rng.group(2)):  # Range support => the grandparent-voice clips can seek
            a, b = rng.groups()
            start, end = (max(0, size - int(b)), size - 1) if not a else (int(a), min(int(b), size - 1) if b else size - 1)
            if start > end or start >= size:
                self.send_response(416); self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0"); self.end_headers(); return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", ctype); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1)); self.send_header("Cache-Control", "no-cache")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start); left = end - start + 1
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk); left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


# ---------------------------------------------------------------- startup checks (real AWS)
def startup_checks():
    import boto3
    from kahaani import models
    print("\nChecking your AWS setup…")
    try:
        acct = boto3.client("sts").get_caller_identity()["Account"]
    except Exception as e:  # noqa: BLE001
        sys.exit(f"\n[FAIL] No AWS credentials ({type(e).__name__}). Run `aws configure` first.")
    print(f"   [ OK ] AWS account {acct}, region {config.REGION}")

    bucket = os.environ.get("KK_BUCKET") or f"kahaani-dev-{acct}-{config.REGION}"
    s3 = boto3.client("s3")
    try:
        kw = {} if config.REGION == "us-east-1" else {"CreateBucketConfiguration": {"LocationConstraint": config.REGION}}
        s3.create_bucket(Bucket=bucket, **kw)
        STATE["bucket"] = bucket
        print(f"   [ OK ] S3 bucket for Transcribe: {bucket}")
    except Exception as e:  # noqa: BLE001
        if "BucketAlready" in type(e).__name__ or "BucketAlready" in str(e):
            STATE["bucket"] = bucket
            print(f"   [ OK ] S3 bucket for Transcribe: {bucket}")
        else:
            print(f"   [ -- ] S3 bucket unavailable ({type(e).__name__}); using local storage + browser speech/text")

    found = models.find_working_text_model()
    if not found:
        sys.exit("\n[FAIL] No Bedrock text model is usable. In the AWS console open Bedrock -> Model access,\n"
                 "       enable Anthropic Claude (or Amazon Nova), then run this again.")
    config.TEXT_MODEL_ID, config.TEXT_MODEL_REGION = found

    try:
        v = boto3.client("polly").describe_voices(Engine="neural", LanguageCode="hi-IN")["Voices"]
        print(f"   [ OK ] Polly voices (hi-IN): {[x['Id'] for x in v]}")
    except Exception as e:  # noqa: BLE001
        STATE["polly"] = False
        print(f"   [ -- ] Polly unavailable ({type(e).__name__}); player will use browser speech synthesis")
    try:
        boto3.client("transcribe").list_transcription_jobs(MaxResults=1)
        print("   [ OK ] Transcribe access")
    except Exception as e:  # noqa: BLE001
        STATE["transcribe"] = False
        print(f"   [ -- ] Transcribe unavailable ({type(e).__name__}); live browser speech/text fallback enabled")
    print(f"   [ i  ] Pictures use Nova Canvas in {config.IMAGE_MODEL_REGION}; if they don't appear, enable it in Bedrock -> Model access there.")

    try:
        STATE["topic"] = boto3.client("sns").create_topic(Name="kahaani-dev-notify")["TopicArn"]
        print("   [ OK ] SNS topic for grandparent emails")
    except Exception as e:  # noqa: BLE001
        print(f"   [ -- ] SNS unavailable ({type(e).__name__}); emails to the grandparent are disabled")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to open it from your phone on the same Wi-Fi")
    ap.add_argument("--port", type=int, default=int(os.environ.get("KK_PORT", 8000)))
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    startup_checks()
    DATA.mkdir(exist_ok=True); load_all()
    srv = ThreadingHTTPServer((a.host, a.port), H); srv.daemon_threads = True
    print(f"\n✅ LIVE at http://localhost:{a.port}   (Ctrl+C to stop)\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
