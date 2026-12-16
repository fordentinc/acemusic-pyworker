"""Vast Serverless PyWorker for the ACE Music engine (Ford Music).

The song adapter (adapter.py, started by provision.sh) listens on 127.0.0.1:23900 and logs to MODEL_LOG.
One song at a time per worker; every song costs 100 load units.
"""
import os
from vastai import Worker, WorkerConfig, HandlerConfig, LogActionConfig, BenchmarkConfig

SONG_COST = 100.0

Worker(WorkerConfig(
    model_server_url="http://127.0.0.1",
    model_server_port=23900,
    model_log_file=os.environ.get("MODEL_LOG", "/var/log/acemusic.log"),
    model_healthcheck_url="/health",
    handlers=[HandlerConfig(
        route="/generate",
        allow_parallel_requests=False,
        max_queue_time=300.0,
        workload_calculator=lambda payload: SONG_COST,
        benchmark_config=BenchmarkConfig(
            dataset=[{"caption": "warm acoustic guitar, soft male vocal, 90 BPM", "duration": 20, "seed": 7}],
            runs=1,
            concurrency=1,
        ),
    )],
    log_action_config=LogActionConfig(
        on_load=["ACEMUSIC ADAPTER READY"],
        on_error=["ACEMUSIC ADAPTER FATAL"],  # not "Traceback": a client dropping a reply (BrokenPipe) printed one and Vast destroyed the worker
    ),
)).run()
