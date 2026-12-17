import json
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import dev_server as dev  # noqa: E402
import stubs  # noqa: E402


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    dev.DATA = tmp_path_factory.mktemp("data"); stubs.install(dev)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), dev.H); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def call(base, path, method="GET", body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers or {})
    try:
        r = urllib.request.urlopen(req); code = r.status
    except urllib.error.HTTPError as e:
        r, code = e, e.code
    raw_body = r.read()
    try:
        return code, json.loads(raw_body), r
    except ValueError:
        return code, raw_body, r


def test_full_live_flow(base):
    c, j, _ = call(base, "/stories", "POST", {"content_type": "audio/mp4;codecs=x", "grandparent_name": "Dadi", "grandchild_name": "Aarav"})
    assert c == 200 and j["upload_url"].startswith("/upload/")
    sid = j["story_id"]
    assert call(base, f"/stories/{sid}/start", "POST")[0] == 409           # nothing uploaded yet
    audio = bytes(range(256)) * 40
    assert call(base, j["upload_url"], "PUT", raw=audio, headers=j["upload_headers"])[0] == 200
    assert call(base, f"/stories/{sid}/start", "POST")[0] == 202
    assert call(base, f"/stories/{sid}/start", "POST")[1].get("already_started")  # idempotent

    for _ in range(100):
        g = call(base, f"/stories/{sid}")[1]
        if g["status"] in ("READY", "FAILED"):
            break
        time.sleep(.1)
    assert g["status"] == "READY", g
    S = g["story"]
    assert len(S["scenes"]) == 6 and S["grandparent"]["grandparent_name"] == "Dadi"
    assert S["grandparent"]["opening"] and S["grandparent"]["audio_url"].endswith("original.m4a")
    assert sum(1 for s in S["scenes"] if s["image_url"]) == 4              # 2 stubbed picture failures are non-fatal
    assert all(s["audio_url"] for s in S["scenes"])

    # served files, incl. HTTP Range (needed to seek into the grandparent's recording)
    c, body, _ = call(base, S["grandparent"]["audio_url"])
    assert c == 200 and body == audio
    c, body, r = call(base, S["grandparent"]["audio_url"], headers={"Range": "bytes=10-19"})
    assert c == 206 and body == audio[10:20] and r.headers["Content-Range"] == f"bytes 10-19/{len(audio)}"
    assert call(base, f"/files/{sid}/../../etc/passwd")[0] == 404

    assert call(base, f"/stories/{sid}/finish", "POST", {"path": ["s1", "end_a"]})[0] == 400   # forged path
    assert call(base, f"/stories/{sid}/approve", "POST", {})[1]["approved"] is True
    c, j2, _ = call(base, f"/stories/{sid}/finish", "POST", {"path": ["s1", "a1", "end_a"]})
    assert c == 200 and j2["recorded"] is True and j2["notified"] is False  # no SNS topic in tests
    g = call(base, f"/stories/{sid}")[1]
    assert g["play_count"] == 1 and g["plays"][0]["choices"] == ["Follow the smell of hot chai", "Sit by the warm bonfire"]


def test_bad_inputs(base):
    assert call(base, "/stories", "POST", {"content_type": "video/mp4"})[0] == 400
    assert call(base, "/stories/nope")[0] == 404
    assert call(base, "/")[0] == 200                                        # serves the website
    assert call(base, "/health")[1]["ok"] is True
