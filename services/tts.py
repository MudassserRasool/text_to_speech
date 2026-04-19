import io
import re
import numpy as np
import soundfile as sf
from gtts import gTTS
from kokoro import KPipeline
from pydub import AudioSegment

# ─── Kokoro singleton ────────────────────────────────────────────────────────

_pipeline: KPipeline | None = None

def get_pipeline() -> KPipeline:
    global _pipeline
    if _pipeline is None:
        print("Loading Kokoro model...")
        _pipeline = KPipeline(lang_code='a')
        print("Kokoro ready.")
    return _pipeline

# ─── Language detection ───────────────────────────────────────────────────────

URDU_UNICODE_RANGE = re.compile(
    r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]'
)

def detect_language(text: str) -> str:
    """Returns 'ur' if Urdu script is detected, else 'en'"""
    urdu_chars = len(URDU_UNICODE_RANGE.findall(text))
    total_chars = len(text.replace(" ", ""))
    if total_chars == 0:
        return 'en'
    ratio = urdu_chars / total_chars
    # If more than 15% of chars are Urdu script → treat as Urdu
    return 'ur' if ratio > 0.15 else 'en'

# ─── Urdu TTS via gTTS ────────────────────────────────────────────────────────

def generate_urdu_speech(text: str) -> bytes:
    tts = gTTS(text=text, lang='ur', slow=False)
    mp3_buffer = io.BytesIO()
    tts.write_to_fp(mp3_buffer)
    mp3_buffer.seek(0)

    # Convert mp3 → wav (16kHz, mono) using pydub
    audio = AudioSegment.from_mp3(mp3_buffer)
    audio = audio.set_frame_rate(24000).set_channels(1)

    wav_buffer = io.BytesIO()
    audio.export(wav_buffer, format="wav")
    wav_buffer.seek(0)
    return wav_buffer.read()

# ─── English TTS via Kokoro ───────────────────────────────────────────────────

def generate_english_speech(text: str, voice: str = "af_heart", speed: float = 1.0) -> bytes:
    pipeline = get_pipeline()
    chunks = []
    for _, _, audio in pipeline(text, voice=voice, speed=speed, split_pattern=r'\n+'):
        chunks.append(audio)

    full_audio = np.concatenate(chunks)
    buffer = io.BytesIO()
    sf.write(buffer, full_audio, samplerate=24000, format='WAV')
    buffer.seek(0)
    return buffer.read()

# ─── Main entry point ─────────────────────────────────────────────────────────

def generate_speech(
    text: str,
    voice: str = "af_heart",
    speed: float = 1.0,
    language: str = "auto"
) -> tuple[bytes, str]:
    """
    Returns (audio_bytes, detected_language)
    """
    lang = language if language != "auto" else detect_language(text)

    if lang == "ur":
        return generate_urdu_speech(text), "ur"
    else:
        return generate_english_speech(text, voice, speed), "en"