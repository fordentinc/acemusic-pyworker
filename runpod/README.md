# Ford Music worker for RunPod Serverless

- `Dockerfile.baked` (image `ghcr.io/fordentinc/fordmusic-runpod:0.3.x`): venv + engine and the per-GPU warm caches
  (`warm-cache-sm86` 3090/A5000, `warm-cache-sm89` 4090) built in. Build:
  `docker build -f Dockerfile.baked --build-context bundle=<dir with sw.tar.zst.part-00 and warm-cache-*.tar.zst> -t ... .`
- `Dockerfile`: small image; `start.sh` unpacks the software from the cached HF repo at start (slow, fallback).
- Models come from the endpoint's RunPod cached model `Fordentinc/fordmusic-worker` (private; the read-only HF token
  goes in the endpoint's Hugging Face Access Token field, never a write token).
- Handler input: song fields (caption, lyrics, duration, seed, ...) or `{"op": "cache_chunk", "index": n}` to export the
  engine's compiled-kernel caches for a new GPU generation.
- Measured 2026-12-16 on a 4090: cold song 93-109 s, warm 44-50 s.
