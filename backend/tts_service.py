import hashlib
from pathlib import Path
import edge_tts

from backend.config import AUDIO_CACHE_DIR

AVAILABLE_VOICES = [
    {"id": "en-US-AriaNeural", "label": "美音女声 · Aria（自然日常）"},
    {"id": "en-US-GuyNeural", "label": "美音男声 · Guy（清晰沉稳）"},
    {"id": "en-US-JennyNeural", "label": "美音女声 · Jenny（温和标准）"},
    {"id": "en-GB-SoniaNeural", "label": "英音女声 · Sonia（英剧风味）"},
    {"id": "en-GB-RyanNeural", "label": "英音男声 · Ryan（英伦口音）"},
]


def _cache_path(text: str, voice: str, rate: str) -> Path:
    digest = hashlib.sha256(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:24]
    return AUDIO_CACHE_DIR / f"{digest}.mp3"


async def synthesize_speech(text: str, voice: str = "en-US-AriaNeural", slow: bool = False) -> Path:
    clean_text = " ".join(text.strip().split())
    if not clean_text:
        raise ValueError("Empty text for TTS")

    rate = "-22%" if slow else "+0%"
    out_path = _cache_path(clean_text, voice, rate)
    if out_path.exists() and out_path.stat().st_size > 200:
        return out_path

    communicate = edge_tts.Communicate(clean_text, voice=voice, rate=rate)
    await communicate.save(str(out_path))
    return out_path
