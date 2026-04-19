FROM python:3.10-slim

WORKDIR /app

# Install system deps for soundfile/audio
RUN apt-get update && apt-get install -y \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the model at BUILD time
# So Render doesn't download on cold start
RUN python -c "from kokoro import KPipeline; KPipeline(lang_code='a')"

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
