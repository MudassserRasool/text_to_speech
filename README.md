# TTS Microservice

A small [FastAPI](https://fastapi.tiangolo.com/) HTTP service that converts text to speech. English uses the local **Kokoro** model (~82M); Urdu uses **Google Text-to-Speech (gTTS)** with MP3 decoded and normalized to WAV.

Designed for CPU-only deployment (for example [Render](https://render.com/) or any host without a GPU).

## Features

- **English** — [Kokoro](https://github.com/hexgrad/kokoro) (`kokoro` on PyPI), voices such as `af_heart` (default).
- **Urdu** — gTTS (`lang='ur'`), audio converted to mono WAV at 24 kHz via **pydub** (requires **ffmpeg**).
- **Language handling** — `language` can be `auto` (detect Urdu script vs Latin), `ur`, or `en`.
- **Warm start** — the Kokoro pipeline loads at startup so the first client request is not stuck on model initialization.

## Requirements

- **Python** 3.11+ recommended (matches the Docker image).
- **System packages** (local install):
  - **ffmpeg** — decode gTTS MP3 for Urdu.
  - **libsndfile** — WAV I/O via `soundfile`.
  - **espeak-ng** — recommended for Kokoro / phonemizer English fallback (same as Dockerfile).

On Debian/Ubuntu-style systems:

```bash
sudo apt-get update && sudo apt-get install -y ffmpeg libsndfile1 espeak-ng
```

### PyTorch

- **Docker / Linux:** The Dockerfile installs CPU-only `torch==2.2.2` before other dependencies to avoid pulling multi‑GB CUDA wheels.
- **Local:** Install a CPU build appropriate for your OS, then install `requirements.txt`. See [PyTorch install guide](https://pytorch.org/get-started/locally/).

## Quick start (local)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # adjust if needed
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The first startup may download Hugging Face weights and related assets used by Kokoro.

## API

Base URL: `http://localhost:8000` when running locally.

### `GET /health`

Liveness check.

**Response** (`200`)

```json
{ "status": "ok", "model": "kokoro-82M" }
```

### `POST /tts`

Synthesize speech from JSON body.

**Request body** (`application/json`)

| Field | Type | Default | Description |
|--------|------|---------|-------------|
| `text` | string | — | Required. Text to speak. Length 1–5000 characters. |
| `voice` | string | `af_heart` | Kokoro voice id (used for English only). |
| `speed` | number | `1.0` | Speech speed; range `0.5`–`2.0`. |
| `language` | string | `auto` | One of `auto`, `ur`, `en`. `auto` picks Urdu if enough Urdu script is present in `text`. |

**Response** (`200`)

- **Body:** Raw WAV (`audio/wav`).
- **Headers:**
  - `Content-Disposition: inline; filename=speech.wav`
  - `Content-Length`
  - `X-Detected-Language`: `ur` or `en` (reflects the branch used after detection or forcing).

**Errors**

- **422** — Validation error (e.g. empty `text`, invalid `language`).
- **500** — Synthesis or internal error; detail in JSON body.

### Example: English

```bash
curl -sS -X POST http://localhost:8000/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello, this is a test.", "voice": "af_heart"}' \
  --output speech.wav
```

### Example: force Urdu

```bash
curl -sS -X POST http://localhost:8000/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "آپ کیسے ہیں؟", "language": "ur"}' \
  --output speech.wav
```

Playback (examples):

```bash
aplay speech.wav    # Linux (ALSA)
afplay speech.wav   # macOS
```

## Docker

Build and run:

```bash
docker build -t tts-microservice .
docker run --rm -p 8000:8000 -e PORT=8000 tts-microservice
```

The image runs a **single** Uvicorn worker (`--workers 1`) because each worker would load the full Kokoro model into RAM.

### Environment variables

| Variable | Description |
|----------|-------------|
| `PORT` | HTTP port inside the container (default `8000`). |
| `HF_HOME` | Optional. Hugging Face cache directory (see Dockerfile comment for persistent disks). |

The Dockerfile includes a build step that imports Kokoro (`KPipeline`) so weights can be baked into the image; if builds time out or run out of memory, remove that `RUN` line and allow download on first runtime request instead.

## Project layout

```
├── main.py              # FastAPI app, routes, lifespan warmup
├── models/request.py    # Pydantic `TTSRequest`
├── services/tts.py    # Language detection, gTTS+Urdu, Kokoro+English
├── requirements.txt
├── Dockerfile
└── README.md
```

## License / upstream

Runtime behavior depends on **Kokoro**, **transformers**, **gTTS**, and other packages listed in `requirements.txt`. Check each upstream license for redistribution and usage terms.
