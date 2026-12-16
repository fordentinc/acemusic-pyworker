"""Song adapter for the Vast Serverless worker.

Listens on 127.0.0.1:23900 (internal only). The PyWorker forwards each request here.
  GET  /health    200 when the acemusic engine on 127.0.0.1:23765 is ready, else 503
  POST /generate  JSON {caption, lyrics?, duration?, seed?, bpm?, keyscale?, timesignature?, format?}
                  -> starts a song, waits until it is finished, returns the audio file
                     (audio/mpeg by default; FLAC only when format == "flac", and FLAC replies over ~20 MB fail through Vast)
Writes "ACEMUSIC ADAPTER READY" to stdout (the model log) once the engine is ready.
"""
import json, sys, threading, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACE = "http://127.0.0.1:23765"
FIELDS = ("caption", "lyrics", "duration", "seed", "bpm", "keyscale", "timesignature")
LOCK = threading.Lock()  # one song at a time per GPU


def call(path, body=None, timeout=30):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(ACE + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")


def readiness():
    try:
        return json.loads(call("/api/info", timeout=5)[0]).get("readiness")
    except Exception:
        return None


def make_song(p):
    body = {k: p[k] for k in FIELDS if k in p and p[k] not in (None, "")}
    if not body.get("caption"):
        raise ValueError("caption is required")
    body["streaming"] = False
    sid = json.loads(call("/api/sessions", body)[0])["id"]
    t0 = time.time()
    while True:
        st = json.loads(call(f"/api/sessions/{sid}")[0])["status"]
        if st == "complete":
            break
        if st in ("failed", "stopped"):
            raise RuntimeError(f"song {sid} ended with status {st}")
        if time.time() - t0 > 900:
            call(f"/api/sessions/{sid}/stop", {})
            raise TimeoutError(f"song {sid} took over 900 s")
        time.sleep(1)
    fmt = "flac" if p.get("format") == "flac" else "mp3"  # FLAC (20-26 MB) does not survive the Vast reply path; MP3 default
    audio, ctype = call(f"/api/sessions/{sid}/{fmt}", timeout=120)
    return audio, ctype or ("audio/mpeg" if fmt == "mp3" else "audio/flac"), sid, time.time() - t0


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, data, ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            ok = readiness() == "ready"
            return self.reply(200 if ok else 503, json.dumps({"ready": ok}).encode())
        self.reply(404, b'{"error":"not found"}')

    def do_POST(self):
        if self.path != "/generate":
            return self.reply(404, b'{"error":"not found"}')
        try:
            p = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
            with LOCK:
                audio, ctype, sid, secs = make_song(p)
            print(f"song {sid} done in {secs:.1f} s, {len(audio)} bytes", flush=True)
            self.reply(200, audio, ctype, {"X-Song-Id": sid, "X-Render-Seconds": f"{secs:.1f}"})
        except ValueError as e:
            self.reply(400, json.dumps({"error": str(e)}).encode())
        except Exception as e:
            print(f"generate error: {e}", flush=True)
            self.reply(500, json.dumps({"error": str(e)}).encode())


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        print(f"client {client_address[0]} dropped the connection: {sys.exc_info()[1]!r}", flush=True)


def announce_ready():
    while readiness() != "ready":
        time.sleep(3)
    print("ACEMUSIC ADAPTER READY", flush=True)


if __name__ == "__main__":
    threading.Thread(target=announce_ready, daemon=True).start()
    Server(("127.0.0.1", 23900), H).serve_forever()
