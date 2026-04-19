# Production image for Render (or any host without a GPU).
# Install CPU-only PyTorch before other deps: default `torch` on Linux pulls CUDA libraries (multi‑GB, useless here).

FROM python:3.11-slim-bookworm

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    # Optional: set in Render if you add a persistent disk for model cache
    # HF_HOME=/data/hf
    PYTHONDONTWRITEBYTECODE=1

# ffmpeg: pydub decodes gTTS MP3 (Urdu path)
# libsndfile1: soundfile (Kokoro WAV)
# espeak-ng: Kokoro / phonemizer English fallback (recommended upstream)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    espeak-ng \
    && rm -rf /var/lib/apt/lists/*

# Matches transformers 4.46.3 + Kokoro on CPU; `kokoro` will not upgrade this.
RUN pip install --no-cache-dir torch==2.2.2 --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Preload Kokoro + Hugging Face weights (and spaCy assets pulled by misaki) at build time
# so the service does not depend on a successful first-request download.
# If Render build times out or OOMs, remove this RUN and rely on runtime download instead.
RUN python -c "from kokoro import KPipeline; KPipeline(lang_code='a')"

COPY . .

# Render overrides PORT; 8000 is fine for local `docker run -p 8000:8000`
EXPOSE 8000

# Single worker: each worker would load the full model into RAM.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
