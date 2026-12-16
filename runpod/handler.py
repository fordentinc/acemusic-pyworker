"""RunPod Serverless handler for the Ford Music engine (acemusic on 127.0.0.1:23765).
input: {caption (required), lyrics, duration, seed, bpm, keyscale, timesignature}
output: {audio_b64 (MP3), song_id, render_seconds, engine_wait_seconds}"""
import base64, json, time, urllib.request
import runpod

ACE = "http://127.0.0.1:23765"
FIELDS = ("caption", "lyrics", "duration", "seed", "bpm", "keyscale", "timesignature")
BOOT = time.time()


def call(path, body=None, timeout=30):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(ACE + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def tail(path, n=25):
    try:
        return "\n".join(l for l in open(path, errors="replace").read().splitlines()[-200:] if "rror" in l or "ailed" in l)[-4000:]
    except OSError as e:
        return f"({e})"


def warm_log():
    try:
        keep = ("===", "loaded in", "ready", "loading the models", "took", "restored", "compute_cap")
        return [l[:160] for f in ("/tmp/start.log", "/tmp/serve.log") for l in open(f, errors="replace").read().splitlines() if any(k in l for k in keep)][:20]
    except OSError:
        return []


def wait_ready(limit=1200):
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            st = json.loads(call("/api/info", timeout=5)).get("readiness")
            if st == "ready":
                return time.time() - t0
            if st == "failed":
                raise RuntimeError("engine failed to initialize:\n" + tail("/tmp/serve.log") + "\n--- lm.log ---\n" + tail("/tmp/songs/logs/lm.log"))
        except (OSError, ValueError):
            pass
        time.sleep(2)
    raise TimeoutError("engine not ready")


CACHE_DIRS = ["root/.cache/vllm", "root/.cache/flashinfer", "root/.triton", "tmp/torchinductor_root", "root/.nv"]
CHUNK = 7 * 1024 * 1024


def cache_chunk(i):
    """Export the engine's compiled-kernel caches (no secrets) in base64 chunks, for the HF bundle."""
    import os, subprocess
    out = "/tmp/warm-cache.tar.zst"
    if i == 0 or not os.path.exists(out):
        dirs = [d for d in CACHE_DIRS if os.path.exists("/" + d)]
        subprocess.run(f"tar -cf - -C / {' '.join(dirs)} | zstd -6 -q -f -o {out}", shell=True, check=True)
    data = open(out, "rb").read()
    n = (len(data) + CHUNK - 1) // CHUNK
    return {"index": i, "chunks": n, "size": len(data), "data_b64": base64.b64encode(data[i * CHUNK:(i + 1) * CHUNK]).decode()}


def handler(job):
    p = job["input"]
    if p.get("op") == "cache_chunk":
        return cache_chunk(int(p.get("index", 0)))
    body = {k: p[k] for k in FIELDS if p.get(k) not in (None, "")}
    if not body.get("caption"):
        return {"error": "caption is required"}
    waited = wait_ready()
    body["streaming"] = False
    sid = json.loads(call("/api/sessions", body))["id"]
    t0 = time.time()
    while True:
        st = json.loads(call(f"/api/sessions/{sid}"))["status"]
        if st == "complete":
            break
        if st in ("failed", "stopped"):
            return {"error": f"song {sid} ended with status {st}"}
        if time.time() - t0 > 900:
            call(f"/api/sessions/{sid}/stop", {})
            return {"error": "song took over 900 s"}
        time.sleep(1)
    audio = call(f"/api/sessions/{sid}/mp3", timeout=120)
    return {"audio_b64": base64.b64encode(audio).decode(), "format": "mp3", "song_id": sid,
            "render_seconds": round(time.time() - t0, 1), "engine_wait_seconds": round(waited, 1),
            "worker_uptime_seconds": round(time.time() - BOOT, 1), "warmup_log": warm_log()}


runpod.serverless.start({"handler": handler})
