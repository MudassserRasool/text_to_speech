# TTS Microservice

HTTP API for **text-to-speech** synthesis with **English** (local [Kokoro](https://github.com/hexgrad/kokoro), ~82M parameters) and **Urdu** ([Google Text-to-Speech](https://github.com/pndurette/gTTS) over the network, decoded and normalized to WAV). Built with [FastAPI](https://fastapi.tiangolo.com/) and intended for **CPU-only** hosts (for example [Render](https://render.com/), VPS, or containers without a GPU).

---

## Table of contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Deployment](#deployment)
- [Operations](#operations)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)
- [License and upstream](#license-and-upstream)

---

## Overview

This service exposes a small REST surface: a health check and a single synthesis endpoint that returns **mono WAV audio at 24 kHz**. Language handling supports explicit selection or heuristic detection so mixed deployments can serve Latin-script English and Arabic-script Urdu without separate upstream services.

**Design goals:**

- Predictable first-request latency by **warming the Kokoro pipeline at startup** (model load is not deferred to the first `/tts` call).
- **Single-process inference** for English (one Uvicorn worker) so memory is not multiplied by worker count.
- **Minimal moving parts** for operators: one container, environment-driven port, optional Hugging Face cache path for persistent disks.

**Out of scope for this repository:** streaming TTS, SSML, voice cloning, GPU acceleration, or authentication (add at the edge or via a reverse proxy if required).

---

## Architecture

At runtime, JSON requests are validated, routed by `language`, and synthesized on one of two backends. Urdu requests depend on **ffmpeg** (via **pydub**) to decode gTTS MP3; English requests run entirely offline after weights are available.

```mermaid
flowchart LR
  Client["Client"]
  API["FastAPI /tts"]
  Det{"language"}
  GTTS["gTTS → MP3 → pydub → WAV"]
  Koko["Kokoro KPipeline → WAV"]

  Client --> API --> Det
  Det -->|"ur or auto→ur"| GTTS
  Det -->|"en or auto→en"| Koko
```

**Automatic language selection (`language: auto`):** the service counts characters in Urdu script ranges relative to non-space characters. If the ratio exceeds **15%**, the text is treated as Urdu; otherwise English. Forcing `language` to `ur` or `en` skips this heuristic.

---

## Features

| Area | Behavior |
|------|----------|
| **English** | [Kokoro](https://github.com/hexgrad/kokoro) `KPipeline` with configurable **voice** and **speed** (see request schema). |
| **Urdu** | gTTS with `lang='ur'`; output normalized to **mono, 24 kHz WAV** after MP3 decode. |
| **Language** | `auto` (script-based detection), or explicit `ur` / `en`. |
| **Warm start** | Kokoro is loaded during application lifespan startup via `get_pipeline()`. |
| **Response contract** | Successful synthesis returns `audio/wav` with `X-Detected-Language` set to `ur` or `en`. |

---

## Requirements

### Runtime

- **Python** 3.11+ (aligned with the production Docker image).
- **PyTorch (CPU)** — install a CPU wheel appropriate for your platform before or with application dependencies; see [PyTorch install guide](https://pytorch.org/get-started/locally/).

### System packages

| Package | Purpose |
|---------|---------|
| **ffmpeg** | Decode gTTS MP3 for the Urdu path (**pydub**). |
| **libsndfile** | WAV I/O through **soundfile** (`libsndfile1` on Debian/Ubuntu). |
| **espeak-ng** | Recommended for Kokoro / phonemizer-related English processing (matches Dockerfile). |

**Debian / Ubuntu example:**

```bash
sudo apt-get update && sudo apt-get install -y ffmpeg libsndfile1 espeak-ng
```

### Python dependencies

Pinned versions live in [`requirements.txt`](requirements.txt). Notable pins include **FastAPI**, **uvicorn**, **kokoro**, **transformers** (compatible with Kokoro), **gTTS**, **pydub**, and **soundfile**.

**Docker / Linux note:** the [`Dockerfile`](Dockerfile) installs **CPU-only** `torch==2.2.2` before other dependencies so `pip` does not pull multi-gigabyte CUDA wheels that are unused on CPU hosts.

---

## Installation

### Local development

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install torch --index-url https://download.pytorch.org/whl/cpu   # adjust for your platform
pip install -r requirements.txt

uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The first startup may download Hugging Face weights and related assets used by Kokoro (unless weights were already cached or baked into an image).

### Docker

```bash
docker build -t tts-microservice .
docker run --rm -p 8000:8000 -e PORT=8000 tts-microservice
```

The image runs **one** Uvicorn worker (`--workers 1`). Additional workers would each load the full Kokoro model into RAM; scale horizontally with multiple containers if needed, not multiple workers per process.

---

## Configuration

### Environment variables

| Variable | Description |
|----------|-------------|
| `PORT` | HTTP listen port inside the container. Defaults to **8000** when unset (`${PORT:-8000}` in the image `CMD`). |
| `HF_HOME` | Optional Hugging Face cache directory. Set this when attaching a persistent volume so model downloads survive restarts (see comments in the Dockerfile). |

### Docker build: preloading weights

The Dockerfile includes a build step that imports `KPipeline` so weights can be **baked into the image**, reducing reliance on a successful first-request download in production. If builds **time out** or **OOM**, remove that `RUN` line and allow download on first runtime startup instead.

---

## API reference

Base URL when running locally: `http://localhost:8000`.

### `GET /health`

**Purpose:** Liveness probe for orchestrators and load balancers.

**Response** `200` — `application/json`

```json
{ "status": "ok", "model": "kokoro-82M" }
```

---

### `POST /tts`

**Purpose:** Synthesize speech and return a WAV payload.

**Headers**

- `Content-Type: application/json`

**Request body**

| Field | Type | Constraints | Default | Notes |
|-------|------|-------------|---------|-------|
| `text` | string | Required. Length **1–5000** characters. | — | Empty or over-long input fails validation. |
| `voice` | string | — | `af_heart` | Kokoro voice identifier; **English path only** (ignored for Urdu). |
| `speed` | number | **0.5**–**2.0** | `1.0` | Speech rate; **English path only**. |
| `language` | string | One of `auto`, `ur`, `en` | `auto` | `auto` applies script-based detection; `ur` / `en` force the backend. |

**Success** `200`

- **Body:** Raw WAV (`audio/wav`).
- **Headers:**
  - `Content-Disposition: inline; filename=speech.wav`
  - `Content-Length`
  - `X-Detected-Language`: `ur` or `en` (branch used after detection or explicit choice).

**Errors**

| Status | Meaning |
|--------|---------|
| **422** | Request validation failed (for example empty `text`, invalid `language`, or speed out of range). |
| **500** | Synthesis or internal failure; JSON `detail` carries the error message from the server. |

**Examples**

English:

```bash
curl -sS -X POST http://localhost:8000/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello, this is a test.", "voice": "af_heart"}' \
  --output speech.wav
```

Urdu (forced):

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

---

## Deployment

**Suggested checks before production:**

1. **Health checks** — point your orchestrator at `GET /health`.
2. **Resources** — budget RAM for a loaded Kokoro pipeline; monitor RSS after deploy.
3. **Urdu availability** — gTTS requires outbound HTTPS to Google’s service; verify network policy and rate limits.
4. **Single worker** — keep `--workers 1` unless you refactor model loading to a shared process (not provided here).

**Horizontal scaling:** prefer multiple container instances behind a load balancer over raising Uvicorn workers on one host.

---

## Operations

| Topic | Guidance |
|-------|----------|
| **Startup time** | First boot may download models; use `HF_HOME` on persistent storage to amortize across restarts. |
| **Urdu path** | Depends on **ffmpeg** and external gTTS; failures often surface as 500s with pydub or network detail. |
| **English path** | Offline after weights are present; CPU-bound latency scales with text length and hardware. |
| **Security** | No authentication is implemented; terminate TLS and enforce auth at the gateway if exposed publicly. |

---

## Troubleshooting

| Symptom | Likely cause | What to check |
|---------|----------------|---------------|
| Urdu requests fail with decode or ffmpeg errors | **ffmpeg** missing or not on `PATH` | Install ffmpeg; rebuild the image if containerized. |
| `soundfile` / WAV errors on English | **libsndfile** missing | Install `libsndfile1` (Debian) or equivalent. |
| Very slow or hung first English request | Model download or cold pipeline | Ensure disk space and network; consider baking weights in the image or warming with `HF_HOME` on fast storage. |
| Docker build fails at Kokoro import | Build timeout or OOM during weight fetch | Remove the Dockerfile `RUN` that pre-imports `KPipeline`; allow runtime download. |
| Urdu fails with network errors | gTTS blocked or unreachable | Firewall, DNS, proxy settings; outbound HTTPS to Google. |

---

## Repository layout

```
├── main.py              # FastAPI app, routes, lifespan warmup
├── models/request.py    # Pydantic TTSRequest schema
├── services/tts.py      # Language detection, Urdu (gTTS), English (Kokoro)
├── requirements.txt
├── Dockerfile
└── README.md
```

---

## License and upstream

Runtime behavior depends on **Kokoro**, **transformers**, **gTTS**, **pydub**, **soundfile**, and other packages declared in `requirements.txt`. Review each upstream license for redistribution, attribution, and usage terms before shipping derivative works or commercial deployments.
