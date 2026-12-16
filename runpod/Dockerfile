# Ford Music engine worker for RunPod Serverless. Small image: no model, no venv, no secrets.
# start.sh unpacks the venv + engine from the cached HF repo. The venv expects /usr/bin/python3.12
# (Ubuntu 24.04), and the torch wheels in it bring their own CUDA 13 libraries.
FROM ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      python3.12 python3.12-dev python3-pip gcc libc6-dev zstd curl ca-certificates ffmpeg libsndfile1 libgomp1 >/dev/null \
 && rm -rf /var/lib/apt/lists/* \
 && python3 -m pip install --no-cache-dir --break-system-packages -q runpod==2.4.1
COPY start.sh handler.py /
RUN chmod +x /start.sh
CMD ["/start.sh"]
