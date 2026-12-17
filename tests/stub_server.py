"""Launch the REAL dev server with AWS stubbed (used by tests/ui_smoke.js). Usage: stub_server.py PORT"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import dev_server as dev, stubs
from http.server import ThreadingHTTPServer
dev.DATA = Path(tempfile.mkdtemp()); stubs.install(dev)
srv = ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), dev.H); srv.daemon_threads = True
print("ready", flush=True); srv.serve_forever()
