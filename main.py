from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from models.request import TTSRequest
from services.tts import generate_speech, get_pipeline

# Warm up model on startup — not on first request
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Warming up Kokoro model...")
    get_pipeline()  # loads model into memory now
    print("Ready.")
    yield

app = FastAPI(title="TTS Microservice", version="1.0.0", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok", "model": "kokoro-82M"}

@app.post("/tts")
async def text_to_speech(body: TTSRequest):
    try:
        audio_bytes, detected_lang = generate_speech(
            body.text, body.voice, body.speed, body.language
        )
        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "inline; filename=speech.wav",
                "Content-Length": str(len(audio_bytes)),
                "X-Detected-Language": detected_lang,
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))