# acemusic-pyworker

Vast.ai Serverless worker for the ACE Music V1 Flash engine (v0.2.0, Apache-2.0).
`provision.sh` installs the engine (release asset `engine-v0.2.0`) and models once per worker,
`adapter.py` turns one JSON request into one finished song, `worker.py` is the PyWorker.

Request: `POST /generate {"caption": "...", "lyrics": "...", "duration": 180, "seed": 1, "format": "flac|mp3"}`
Reply: the audio file.
