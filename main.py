import os
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from models.request import TTSRequest
from services.tts import generate_speech

# Kokoro loads lazily on first English /tts request (see get_pipeline in services/tts.py).

app = FastAPI(title="TTS Microservice", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Detected-Language", "Content-Length", "Content-Disposition"],
)


def verify_tts_api_key(
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
) -> None:
    expected = os.environ.get("TTS_API_KEY", "").strip()
    if not expected:
        return
    if x_api_key is None:
        raise HTTPException(status_code=401, detail="Missing x-api-key header")
    if not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid x-api-key")


@app.get("/health")
async def health():
    return {"status": "ok", "model": "kokoro-82M - two"}

@app.post("/tts", dependencies=[Depends(verify_tts_api_key)])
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
