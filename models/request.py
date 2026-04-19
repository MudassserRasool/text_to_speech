from pydantic import BaseModel, Field
from typing import Literal

class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str = Field(default="af_heart")   # used only for English/Kokoro
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    language: Literal["auto", "ur", "en"] = Field(default="auto")
    # auto = detect from text, ur = force Urdu, en = force English