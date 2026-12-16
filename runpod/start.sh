#!/bin/bash
# RunPod worker start: the private HF repo Fordentinc/fordmusic-worker is attached to the endpoint as a
# CACHED MODEL, so RunPod has it on the host's disk before we start. Unpack the software from it and link
# the model files; if the cache is missing, download from HF with the READ-ONLY token (HF_READ_TOKEN).
set -uo pipefail
exec > >(tee -a /tmp/start.log) 2>&1
D=/workspace/fordmusic
SNAP=$(ls -d /runpod-volume/huggingface-cache/hub/models--Fordentinc--fordmusic-worker/snapshots/*/ 2>/dev/null | head -1)
echo "=== start $(date -u +%FT%TZ) cache=${SNAP:-none}"
# Baked image: software (venv + engine) is already in /workspace/fordmusic; only link the cached models.
if [ -f $D/.baked ] && [ -n "$SNAP" ] && [ ! -e $D/models/config.json ]; then
  mkdir -p $D/models && for f in config.json decoder dit lm; do cp -rs "$SNAP/$f" $D/models/ || exit 1; done \
    && touch $D/.installed && echo "=== baked software, models linked $(date -u +%FT%TZ)"
fi
if [ ! -f $D/.installed ]; then
  rm -rf $D; mkdir -p $D
  if [ -n "$SNAP" ]; then
    cat "$SNAP"/software/sw.tar.zst.part-* | zstd -dc | tar -xf - -C / \
      && mkdir -p $D/models && for f in config.json decoder dit lm; do cp -rs "$SNAP/$f" $D/models/ || exit 1; done \
      && touch $D/.installed && echo "=== unpacked from cache $(date -u +%FT%TZ)"
  else
    H=$(mktemp); printf 'Authorization: Bearer %s' "${HF_READ_TOKEN:-}" > $H
    BASE=https://huggingface.co/Fordentinc/fordmusic-worker/resolve/main
    curl -fsSL -H @$H "$BASE/software/parts.txt" -o /tmp/parts.txt && curl -fsSL -H @$H "$BASE/models.txt" -o /tmp/models.txt \
      && { for f in $(cat /tmp/parts.txt); do curl -fsSL --retry 3 -H @$H "$BASE/software/$f" || exit 1; done | zstd -dc | tar -xf - -C / ; } \
      && mkdir -p $D/models \
      && xargs -P 8 -I{} sh -c 'mkdir -p "$(dirname "'$D'/models/{}")" && curl -fsSL --retry 3 -H @'$H' -o "'$D'/models/{}" "'$BASE'/{}"' < /tmp/models.txt \
      && touch $D/.installed && echo "=== downloaded from HF $(date -u +%FT%TZ)"
    rm -f $H
  fi
fi
# Engine warm cache (compiled kernels), one per GPU generation: warm-cache-sm86 (3090/A5000), warm-cache-sm89 (4090).
CAP=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -1 | tr -d ' .')
WC="$SNAP/software/warm-cache-sm$CAP.tar.zst"
[ -f "/opt/warm/warm-cache-sm$CAP.tar.zst" ] && WC="/opt/warm/warm-cache-sm$CAP.tar.zst"
if [ -f "$WC" ]; then
  zstd -dc "$WC" | tar -xf - -C / && echo "=== warm cache sm$CAP restored from $WC $(date -u +%FT%TZ)"
elif [ -n "$CAP" ] && [ -n "${HF_READ_TOKEN:-}" ]; then
  # RunPod's cached snapshot can lag the repo; this file is small (~12 MB), so fetch it directly.
  H=$(mktemp); printf 'Authorization: Bearer %s' "$HF_READ_TOKEN" > $H
  curl -fsSL --retry 3 -H @$H "https://huggingface.co/Fordentinc/fordmusic-worker/resolve/main/software/warm-cache-sm$CAP.tar.zst" \
    | zstd -dc | tar -xf - -C / && echo "=== warm cache sm$CAP restored from HF $(date -u +%FT%TZ)" || echo "=== no warm cache for sm$CAP"
  rm -f $H
fi
echo "=== gpu compute_cap=$CAP snapshot=$(basename "${SNAP:-none}") software=[$(ls "${SNAP:-/nonexistent}/software" 2>/dev/null | tr "\n" " ")]"
cd $D || exit 1
export ACEMUSIC_PYTHON=$D/.venv/bin/python
mkdir -p /tmp/songs
nohup ./bin/acemusic serve --precision bf16 --models $D/models --out /tmp/songs --port 23765 \
  --gpu-memory-utilization 0.45 > /tmp/serve.log 2>&1 < /dev/null &
echo "=== engine started $(date -u +%FT%TZ)"
exec python3 -u /handler.py
