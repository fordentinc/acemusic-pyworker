#!/bin/bash
# Vast Serverless worker start: install the ACE Music engine once (kept on disk across cold restarts),
# then run the engine (127.0.0.1:23765) and the song adapter (127.0.0.1:23900, logs to $MODEL_LOG).
# Same engine, models and serve flags as the Ford Music Vast 3090 render boxes.
set -uo pipefail
D=/workspace/fordmusic
LOG=${MODEL_LOG:-/var/log/acemusic.log}
REPO_RAW=https://raw.githubusercontent.com/fordentinc/acemusic-pyworker/main
ENGINE_URL=https://github.com/fordentinc/acemusic-pyworker/releases/download/engine-v0.2.0/acemusic-engine.tgz
ENGINE_SHA=b035037e35e0a9bf75b10f3e13f6721543d20322f56d277955420de3609fbd67
export PATH="$HOME/.local/bin:$PATH"
mkdir -p /workspace "$(dirname "$LOG")"
exec >> /workspace/provision.log 2>&1
echo "=== provision start $(date -u +%FT%TZ)"

if [ ! -f $D/.installed ]; then
  mkdir -p $D && cd $D
  curl -fsSL -o /workspace/acemusic-engine.tgz "$ENGINE_URL" || { echo "ENGINE DOWNLOAD FAILED"; exit 1; }
  echo "$ENGINE_SHA  /workspace/acemusic-engine.tgz" | sha256sum -c || { echo "ENGINE CHECKSUM FAILED"; exit 1; }
  tar xzf /workspace/acemusic-engine.tgz && rm -f /workspace/acemusic-engine.tgz
  command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
  uv venv --python 3.12 .venv
  . .venv/bin/activate
  uv pip install -e ".[pytorch,vllm]" 2>&1 | tail -3
  uv cache clean >/dev/null 2>&1 || true
  deactivate
  ACEMUSIC_PYTHON=$D/.venv/bin/python ./bin/acemusic download --models $D/models --precision bf16 -q || { echo "MODEL DOWNLOAD FAILED"; exit 1; }
  touch $D/.installed
  echo "=== install done $(date -u +%FT%TZ)"
fi

cd $D
curl -fsSL -o /workspace/adapter.py "$REPO_RAW/adapter.py"
mkdir -p songs
export ACEMUSIC_PYTHON=$D/.venv/bin/python
nohup ./bin/acemusic serve --precision bf16 --models $D/models --out $D/songs --port 23765 \
  --gpu-memory-utilization 0.45 > /workspace/serve.log 2>&1 < /dev/null &
nohup python3 -u /workspace/adapter.py >> "$LOG" 2>&1 < /dev/null &
echo "=== engine + adapter started $(date -u +%FT%TZ)"
