import json
import os
from pathlib import Path
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
AUDIO_CACHE_DIR = DATA_DIR / "audio_cache"
SETTINGS_FILE = DATA_DIR / "settings.json"
DB_FILE = DATA_DIR / "cinevocab.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)

PROVIDER_PRESETS = {
    "openrouter": {
        "name": "OpenRouter（官方永久免费 · 智能路由）",
        "base_url": "https://openrouter.ai/api/v1",
        "models": [
            {"id": "openrouter/free", "label": "OpenRouter 免费智能路由（自动挑最快可用 · 推荐）"},
            {"id": "nvidia/nemotron-3-ultra-550b-a55b:free", "label": "NVIDIA Nemotron 3 Ultra 550B（免费高质）"},
            {"id": "google/gemma-4-31b-it:free", "label": "Google Gemma 4 31B（免费）"},
            {"id": "z-ai/glm-5.3:free", "label": "智谱 GLM 5.3（免费）"},
        ],
    },
    "groq": {
        "name": "Groq（官方免费高速 · Llama 3.3 70B）",
        "base_url": "https://api.groq.com/openai/v1",
        "models": [
            {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B（免费高质推荐）"},
            {"id": "llama-3.1-8b-instant", "label": "Llama 3.1 8B（免费极速）"},
        ],
    },
    "zhipu": {
        "name": "智谱 BigModel（官方免费模型 · 国内直连）",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": [
            {"id": "glm-4-flash", "label": "GLM-4-Flash（官方免费高速）"},
            {"id": "glm-4-plus", "label": "GLM-4-Plus（进阶高质）"},
        ],
    },
    "deepseek": {
        "name": "DeepSeek（深度求索 · 英文解析极佳）",
        "base_url": "https://api.deepseek.com/v1",
        "models": [
            {"id": "deepseek-chat", "label": "DeepSeek-V3 (deepseek-chat · 推荐)"},
            {"id": "deepseek-reasoner", "label": "DeepSeek-R1 (deepseek-reasoner · 深度推理)"},
        ],
    },
    "qwen": {
        "name": "阿里云百炼（通义千问 · 国内直连）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": [
            {"id": "qwen-plus", "label": "Qwen-Plus（推荐）"},
            {"id": "qwen-turbo", "label": "Qwen-Turbo（快速低价）"},
        ],
    },
    "gemini": {
        "name": "Google Gemini API",
        "base_url": "",
        "models": [
            {"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen（均衡高质）"},
            {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite（极速）"},
            {"id": "gemini-4-argon", "label": "Gemini 4 Argon（深度推理）"},
        ],
    },
    "custom": {
        "name": "自定义 OpenAI 兼容接口",
        "base_url": "https://api.openai.com/v1",
        "models": [],
    },
}


class UserSettings(BaseModel):
    provider: str = "deepseek"  # deepseek | zhipu | qwen | gemini | custom
    api_key: str = ""
    api_base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    # Legacy field kept for backward compatibility
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    vocab_level: str = "5000-6000"
    focus_mode: str = "phrases_first"
    estimated_vocab_size: int = 0
    custom_zipf_cutoff: float = 0.0
    target_items: int = 24
    tts_voice: str = "en-US-AriaNeural"
    spoiler_shield_default: bool = True


def load_settings() -> UserSettings:
    if SETTINGS_FILE.exists():
        try:
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            settings = UserSettings(**raw)
        except Exception:
            settings = UserSettings()
    else:
        settings = UserSettings()

    # Migrate legacy gemini_api_key if api_key is empty and provider is gemini
    if not settings.api_key and settings.provider == "gemini" and settings.gemini_api_key:
        settings.api_key = settings.gemini_api_key

    # Environment variable fallback
    if not settings.api_key:
        if settings.provider == "deepseek":
            settings.api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        elif settings.provider == "gemini":
            settings.api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    return settings


def save_settings(settings: UserSettings) -> UserSettings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(settings.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return settings


def mask_api_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 10:
        return "*" * len(key)
    return f"{key[:6]}...{key[-4:]}"
