import base64
import io
import os
import socket
from typing import Any, Dict, List, Optional

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import auth as auth_lib
from backend import database as db
from backend.ai_service import (
    annotate_speakers_with_ai,
    generate_episode_analysis,
    lookup_term_in_context,
    resolve_show_title,
    test_connection,
    translate_script_lines_with_ai,
)
from backend.config import (
    BASE_DIR,
    PROVIDER_PRESETS,
    UserSettings,
    load_settings,
    mask_api_key,
    save_settings,
)
from backend.placement_test import (
    get_corpus_size,
    start_placement_session,
    submit_stage1,
    submit_stage2_answer,
)
from backend.script_fetcher import (
    fetch_full_episode_script,
    parse_plain_or_labeled_text,
)
from backend.transcript import (
    clean_subtitle_text,
    is_mostly_ascii,
    lookup_tvmaze_metadata,
    quick_translate_show_name,
)
from backend.tts_service import AVAILABLE_VOICES, synthesize_speech

FRONTEND_DIR = BASE_DIR / "frontend"
REQUIRE_AUTH = os.environ.get("BINGEFLUENT_REQUIRE_AUTH", "0").strip() == "1"

app = FastAPI(title="刷剧英语 BingeFluent API", version="2.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


# ---------- Auth Dependency & Per-User Settings ----------
def get_optional_user(request: Request) -> Optional[Dict[str, Any]]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        payload = auth_lib.decode_access_token(token)
        if payload and payload.get("sub"):
            user = db.get_user_by_id(int(payload["sub"]))
            if user:
                return user
    return None


def get_current_user_id(request: Request) -> int:
    user = get_optional_user(request)
    if user:
        return int(user["id"])
    if REQUIRE_AUTH:
        raise HTTPException(status_code=401, detail="请先登录账号以同步你的学习数据")
    return 0


def _get_server_free_ai_config() -> Optional[Dict[str, str]]:
    """
    Resolve server-wide FREE cloud AI credentials from environment variables.
    Priority:
      1. Generic DEFAULT_FREE_API_KEY (+ optional DEFAULT_FREE_PROVIDER / DEFAULT_FREE_BASE_URL / DEFAULT_FREE_MODEL)
      2. DEFAULT_GROQ_API_KEY (Groq free tier: llama-3.3-70b-versatile)
      3. DEFAULT_ZHIPU_API_KEY (Zhipu free model: glm-4-flash)
      4. Legacy DEFAULT_DEEPSEEK_API_KEY (if explicitly configured by host)
    """
    free_key = os.environ.get("DEFAULT_FREE_API_KEY", "").strip()
    if free_key:
        prov = os.environ.get("DEFAULT_FREE_PROVIDER", "groq").strip() or "groq"
        preset = PROVIDER_PRESETS.get(prov, {})
        base_url = os.environ.get("DEFAULT_FREE_BASE_URL", "").strip() or preset.get("base_url", "")
        default_model = (preset.get("models") or [{}])[0].get("id", "llama-3.3-70b-versatile")
        model = os.environ.get("DEFAULT_FREE_MODEL", "").strip() or default_model
        return {"provider": prov, "api_key": free_key, "api_base_url": base_url, "model": model, "label": f"云端免费 AI ({model})"}

    groq_key = os.environ.get("DEFAULT_GROQ_API_KEY", "").strip()
    if groq_key:
        return {
            "provider": "groq",
            "api_key": groq_key,
            "api_base_url": "https://api.groq.com/openai/v1",
            "model": os.environ.get("DEFAULT_GROQ_MODEL", "llama-3.3-70b-versatile").strip(),
            "label": "云端免费 AI (Groq Llama 3.3 70B)",
        }

    zhipu_key = os.environ.get("DEFAULT_ZHIPU_API_KEY", "").strip()
    if zhipu_key:
        return {
            "provider": "zhipu",
            "api_key": zhipu_key,
            "api_base_url": "https://open.bigmodel.cn/api/paas/v4",
            "model": os.environ.get("DEFAULT_ZHIPU_MODEL", "glm-4-flash").strip(),
            "label": "云端免费 AI (智谱 GLM-4-Flash)",
        }

    ds_key = os.environ.get("DEFAULT_DEEPSEEK_API_KEY", "").strip()
    if ds_key:
        return {
            "provider": "deepseek",
            "api_key": ds_key,
            "api_base_url": "https://api.deepseek.com/v1",
            "model": "deepseek-chat",
            "label": "云端内置 AI (DeepSeek)",
        }

    return None


def get_effective_settings(user_id: int) -> UserSettings:
    base = load_settings()
    server_free = _get_server_free_ai_config()

    # Check if this logged-in user has their own personal API key saved
    if user_id > 0:
        u_dict = db.get_user_settings_dict(user_id) or {}
        personal_key = (u_dict.get("api_key") or "").strip()

        merged = base.model_dump()
        # Apply user's non-key study preferences (vocab_level, focus_mode, tts_voice, target_items, etc.)
        for k, v in u_dict.items():
            if k in {"provider", "api_key", "api_base_url", "model"}:
                continue
            if k in merged and v is not None:
                merged[k] = v

        if personal_key:
            # User explicitly configured their own personal API Key -> use their provider/model/key!
            merged["api_key"] = personal_key
            if u_dict.get("provider"):
                merged["provider"] = u_dict["provider"]
            if u_dict.get("api_base_url") is not None:
                merged["api_base_url"] = u_dict["api_base_url"]
            if u_dict.get("model"):
                merged["model"] = u_dict["model"]
        elif server_free:
            # No personal key -> seamlessly use server's FREE cloud AI model!
            merged["provider"] = server_free["provider"]
            merged["api_key"] = server_free["api_key"]
            merged["api_base_url"] = server_free["api_base_url"]
            merged["model"] = server_free["model"]
        return UserSettings(**merged)

    # Local desktop guest mode (user_id == 0)
    if not base.api_key and server_free:
        base.provider = server_free["provider"]
        base.api_key = server_free["api_key"]
        base.api_base_url = server_free["api_base_url"]
        base.model = server_free["model"]
    return base


def is_using_shared_key(user_id: int) -> bool:
    if not _get_server_free_ai_config():
        return False
    if user_id > 0:
        u_dict = db.get_user_settings_dict(user_id) or {}
        if (u_dict.get("api_key") or "").strip():
            return False
        return True
    base = load_settings()
    return not bool(base.api_key)


# ---------- Schemas ----------
class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=32)
    password: str = Field(..., min_length=6, max_length=128)
    email: Optional[str] = None
    display_name: str = ""


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class GenerateEpisodeRequest(BaseModel):
    media_type: str = Field("tv")  # 'tv' | 'movie'
    show_query: str = Field(..., min_length=1)
    season: int = Field(1, ge=0, le=99)
    episode: int = Field(1, ge=0, le=2100)
    manual_transcript: str = ""


class UpdateStatusRequest(BaseModel):
    status: str


class ReviewRequest(BaseModel):
    rating: str


class AddKnownWordRequest(BaseModel):
    term: str


class SettingsUpdateRequest(BaseModel):
    provider: Optional[str] = None
    api_key: Optional[str] = None
    clear_personal_key: Optional[bool] = None
    api_base_url: Optional[str] = None
    model: Optional[str] = None
    vocab_level: Optional[str] = None
    focus_mode: Optional[str] = None
    target_items: Optional[int] = None
    tts_voice: Optional[str] = None
    spoiler_shield_default: Optional[bool] = None


class TestKeyRequest(BaseModel):
    provider: str = "deepseek"
    api_key: str = ""
    api_base_url: str = ""
    model: str = "deepseek-chat"


class ImportScriptRequest(BaseModel):
    raw_text: str = Field(..., min_length=10)
    auto_label_speakers: bool = True


class TranslateLinesRequest(BaseModel):
    line_ids: List[int] = Field(..., min_length=1, max_length=40)


class LookupTermRequest(BaseModel):
    term: str = Field(..., min_length=1, max_length=120)
    context_line: str = Field(..., min_length=1, max_length=1000)
    speaker: str = ""


class AddVocabItemRequest(BaseModel):
    term: str = Field(..., min_length=1, max_length=120)
    category: str = "phrase"
    phonetic: str = ""
    pronunciation_tip: str = ""
    meaning_zh: str = Field(..., min_length=1)
    nuance_note: str = ""
    safe_example: str = ""
    safe_example_zh: str = ""
    original_line: str = ""
    original_line_zh: str = ""
    difficulty: str = "B2"


class PlacementStage1Request(BaseModel):
    session_id: str
    known_words: List[str] = Field(default_factory=list)


class PlacementAnswerRequest(BaseModel):
    session_id: str
    selected_index: Optional[int] = None
    dont_know: bool = False
    apply_now: bool = True


_LOOKUP_CACHE: Dict[tuple, Dict[str, Any]] = {}


def _detect_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def _make_qr_data_url(text: str) -> str:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111318", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _public_user(u: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": u["id"],
        "username": u["username"],
        "email": u.get("email") or "",
        "display_name": u.get("display_name") or u["username"],
        "oauth_provider": u.get("oauth_provider") or "",
        "created_at": u.get("created_at") or "",
    }


# ---------- Auth Routes ----------
@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "app": "BingeFluent",
        "require_auth": REQUIRE_AUTH,
        "db_backend": "postgresql" if db.is_postgres() else "sqlite",
    }


@app.get("/api/auth/me")
def api_auth_me(request: Request) -> Dict[str, Any]:
    user = get_optional_user(request)
    return {
        "authenticated": bool(user),
        "user": _public_user(user) if user else None,
        "require_auth": REQUIRE_AUTH,
        "oauth": auth_lib.get_oauth_status(),
    }


@app.post("/api/auth/register")
def api_auth_register(req: RegisterRequest) -> Dict[str, Any]:
    uname = req.username.strip()
    if db.get_user_by_login(uname):
        raise HTTPException(status_code=400, detail="该用户名已被注册，请换一个")
    if req.email and req.email.strip() and db.get_user_by_login(req.email):
        raise HTTPException(status_code=400, detail="该邮箱已被注册，请直接登录")

    pw_hash = auth_lib.hash_password(req.password)
    user = db.create_user(
        username=uname,
        password_hash=pw_hash,
        email=req.email,
        display_name=req.display_name or uname,
    )
    token = auth_lib.create_access_token(user["id"], user["username"])
    return {"token": token, "user": _public_user(user)}


@app.post("/api/auth/login")
def api_auth_login(req: LoginRequest) -> Dict[str, Any]:
    user = db.get_user_by_login(req.identifier)
    if not user or not auth_lib.verify_password(req.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="用户名/邮箱或密码不正确")
    token = auth_lib.create_access_token(user["id"], user["username"])
    return {"token": token, "user": _public_user(user)}


@app.get("/api/auth/oauth/{provider}")
def api_oauth_start(provider: str) -> Dict[str, Any]:
    status = auth_lib.get_oauth_status()
    if provider not in status:
        raise HTTPException(status_code=404, detail="不支持的登录平台")
    info = status[provider]
    if not info["enabled"]:
        raise HTTPException(
            status_code=400,
            detail=f"{info['label']}暂未启用：{info['hint']}。当前请先使用「账号密码」一键注册登录，数据同样全端实时同步！",
        )
    return {"provider": provider, "enabled": True}


# ---------- Stats & Settings ----------
@app.get("/api/stats")
def api_stats(user_id: int = Depends(get_current_user_id)) -> Dict[str, Any]:
    settings = get_effective_settings(user_id)
    shared = is_using_shared_key(user_id)
    free_cfg = _get_server_free_ai_config()
    stats = db.get_stats(user_id)
    stats["has_api_key"] = bool(settings.api_key)
    stats["using_shared_key"] = shared
    stats["shared_ai_label"] = free_cfg["label"] if (shared and free_cfg) else ""
    stats["provider"] = settings.provider
    stats["provider_name"] = PROVIDER_PRESETS.get(settings.provider, {}).get(
        "name", settings.provider
    )
    stats["model"] = settings.model
    stats["vocab_level"] = settings.vocab_level
    stats["user_id"] = user_id
    return stats


@app.get("/api/settings")
def api_get_settings(user_id: int = Depends(get_current_user_id)) -> Dict[str, Any]:
    s = get_effective_settings(user_id)
    shared = is_using_shared_key(user_id)
    free_cfg = _get_server_free_ai_config()
    data = s.model_dump()
    data["has_api_key"] = bool(s.api_key)
    data["using_shared_key"] = shared
    data["has_server_free_ai"] = bool(free_cfg)
    data["shared_ai_label"] = free_cfg["label"] if free_cfg else ""
    data["api_key_masked"] = "" if shared else mask_api_key(s.api_key)
    data["api_key"] = ""
    data["gemini_api_key"] = ""
    data["available_voices"] = AVAILABLE_VOICES
    data["providers"] = PROVIDER_PRESETS
    return data


@app.post("/api/settings")
def api_save_settings(
    req: SettingsUpdateRequest, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    if user_id > 0:
        u_dict = db.get_user_settings_dict(user_id) or {}
        if req.clear_personal_key:
            u_dict.pop("api_key", None)
            u_dict.pop("provider", None)
            u_dict.pop("api_base_url", None)
            u_dict.pop("model", None)
        else:
            if req.api_key is not None and req.api_key.strip():
                u_dict["api_key"] = req.api_key.strip()
                if req.provider and req.provider in PROVIDER_PRESETS:
                    u_dict["provider"] = req.provider
                if req.api_base_url is not None:
                    u_dict["api_base_url"] = req.api_base_url.strip()
                if req.model and req.model.strip():
                    u_dict["model"] = req.model.strip()
            elif (u_dict.get("api_key") or "").strip():
                # User already has personal key -> allow updating their personal provider/model/url
                if req.provider and req.provider in PROVIDER_PRESETS:
                    u_dict["provider"] = req.provider
                if req.api_base_url is not None:
                    u_dict["api_base_url"] = req.api_base_url.strip()
                if req.model and req.model.strip():
                    u_dict["model"] = req.model.strip()

        if req.vocab_level:
            u_dict["vocab_level"] = req.vocab_level
        if req.focus_mode:
            u_dict["focus_mode"] = req.focus_mode
        if req.target_items is not None:
            u_dict["target_items"] = max(10, min(50, req.target_items))
        if req.tts_voice:
            u_dict["tts_voice"] = req.tts_voice
        if req.spoiler_shield_default is not None:
            u_dict["spoiler_shield_default"] = req.spoiler_shield_default

        db.save_user_settings_dict(user_id, u_dict)
        eff = get_effective_settings(user_id)
        shared = is_using_shared_key(user_id)
        return {
            "ok": True,
            "has_api_key": bool(eff.api_key),
            "using_shared_key": shared,
            "api_key_masked": "" if shared else mask_api_key(eff.api_key),
        }

    current = load_settings()
    if req.clear_personal_key:
        current.api_key = ""
    else:
        if req.provider and req.provider in PROVIDER_PRESETS:
            current.provider = req.provider
        if req.api_key is not None and req.api_key.strip():
            current.api_key = req.api_key.strip()
        if req.api_base_url is not None:
            current.api_base_url = req.api_base_url.strip()
        if req.model and req.model.strip():
            current.model = req.model.strip()
    if req.vocab_level:
        current.vocab_level = req.vocab_level
    if req.focus_mode:
        current.focus_mode = req.focus_mode
    if req.target_items is not None:
        current.target_items = max(10, min(50, req.target_items))
    if req.tts_voice:
        current.tts_voice = req.tts_voice
    if req.spoiler_shield_default is not None:
        current.spoiler_shield_default = req.spoiler_shield_default

    save_settings(current)
    eff = get_effective_settings(0)
    shared = is_using_shared_key(0)
    return {
        "ok": True,
        "has_api_key": bool(eff.api_key),
        "using_shared_key": shared,
        "api_key_masked": "" if shared else mask_api_key(eff.api_key),
    }


@app.post("/api/settings/test-key")
def api_test_key(
    req: TestKeyRequest, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    current = get_effective_settings(user_id)
    key = req.api_key.strip() or current.api_key
    if not key:
        raise HTTPException(status_code=400, detail="请先输入 API Key。")
    try:
        reply = test_connection(
            provider=req.provider or current.provider,
            api_key=key,
            model=req.model or current.model,
            api_base_url=req.api_base_url or current.api_base_url,
        )
        return {"ok": True, "reply": reply}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"连接失败：{exc}")


# ---------- Episodes ----------
@app.get("/api/episodes")
def api_list_episodes(user_id: int = Depends(get_current_user_id)) -> List[Dict[str, Any]]:
    return db.list_episodes(user_id)


@app.get("/api/episodes/{episode_id}")
def api_get_episode(
    episode_id: int, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")
    return ep


@app.delete("/api/episodes/{episode_id}")
def api_delete_episode(
    episode_id: int, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    db.delete_episode(episode_id, user_id=user_id)
    return {"ok": True}


@app.post("/api/episodes/{episode_id}/regenerate")
def api_regenerate_episode(
    episode_id: int, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")
    req = GenerateEpisodeRequest(
        media_type=ep.get("media_type") or "tv",
        show_query=ep["show_title"] or ep["show_query"],
        season=ep["season"],
        episode=ep["episode"],
        manual_transcript="",
    )
    new_detail = api_generate_episode(req, user_id=user_id)
    db.delete_episode(episode_id, user_id=user_id)
    return new_detail


@app.post("/api/episodes/generate")
def api_generate_episode(
    req: GenerateEpisodeRequest, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    settings = get_effective_settings(user_id)
    if not settings.api_key:
        raise HTTPException(
            status_code=400,
            detail="请先在「设置」中填入 API Key，然后再生成新剧集生词表。",
        )

    # Gentle daily rate protection when using server's shared API key
    if is_using_shared_key(user_id) and user_id > 0:
        from datetime import date

        daily_limit = int(os.environ.get("DAILY_EPISODE_LIMIT", "15"))
        today_prefix = date.today().isoformat()
        today_eps = [
            e for e in db.list_episodes(user_id)
            if str(e.get("created_at") or "").startswith(today_prefix)
            and e.get("source_type") != "demo"
        ]
        if len(today_eps) >= daily_limit:
            raise HTTPException(
                status_code=429,
                detail=f"今日内置云端 AI 解析已达上限（{daily_limit} 集/天）。明天会自动恢复，或在设置中填入自己的 API Key 即可无限解析！",
            )

    media_type = "movie" if req.media_type == "movie" else "tv"
    show_query = req.show_query.strip()
    season = 0 if media_type == "movie" else max(1, req.season)
    episode = req.episode if media_type == "movie" else max(1, req.episode)
    known_words = db.get_known_terms(user_id)

    english_title = quick_translate_show_name(show_query, media_type=media_type)
    ep_title = ""
    if not english_title:
        if is_mostly_ascii(show_query):
            english_title = show_query
        else:
            english_title, ep_title = resolve_show_title(
                show_query, season, episode, settings, media_type=media_type
            )

    tvmaze_summary = ""
    if media_type == "tv":
        canonical_title, tvmaze_ep_title, tvmaze_summary = lookup_tvmaze_metadata(
            english_title, season, episode
        )
        if canonical_title:
            english_title = canonical_title
        if tvmaze_ep_title and not ep_title:
            ep_title = tvmaze_ep_title

    manual_clean = (
        clean_subtitle_text(req.manual_transcript)
        if req.manual_transcript.strip()
        else ""
    )

    fetched_script_lines = []
    fetched_script_url = ""
    if not manual_clean and media_type == "tv":
        fetched_script_lines, _, fetched_script_url = fetch_full_episode_script(
            english_title, season, episode, ep_title
        )

    transcript_for_ai = manual_clean if len(manual_clean) >= 80 else ""
    if not transcript_for_ai and fetched_script_lines:
        transcript_for_ai = "\n".join(
            f"{ln.speaker}: {ln.text}" if not ln.is_stage else f"[{ln.text}]"
            for ln in fetched_script_lines
        )

    try:
        analysis, source_type, source_url = generate_episode_analysis(
            show_title=english_title,
            season=season,
            episode=episode,
            episode_title=ep_title,
            episode_summary=tvmaze_summary,
            manual_transcript=transcript_for_ai,
            known_words=known_words,
            settings=settings,
            media_type=media_type,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"AI 分析失败：{exc}")

    if fetched_script_lines and source_type == "manual":
        source_type = "transcript"
        source_url = fetched_script_url

    final_show_title = analysis.show_title.strip() or english_title
    final_ep_title = "" if media_type == "movie" else (analysis.episode_title.strip() or ep_title)

    ep_id = db.create_episode(
        show_query=show_query,
        show_title=final_show_title,
        season=season,
        episode=episode,
        episode_title=final_ep_title,
        source_type=source_type,
        source_url=source_url,
        summary_zh=analysis.summary_zh,
        items=[item.model_dump() for item in analysis.items],
        user_id=user_id,
        media_type=media_type,
    )

    if fetched_script_lines:
        db.save_episode_script(
            ep_id,
            [
                {
                    "line_no": ln.line_no,
                    "speaker": ln.speaker,
                    "text_en": ln.text,
                    "is_stage": ln.is_stage,
                }
                for ln in fetched_script_lines
            ],
            source_url=fetched_script_url,
        )
    elif manual_clean:
        parsed_lines, has_speakers = parse_plain_or_labeled_text(req.manual_transcript)
        if parsed_lines:
            raw_dicts = [
                {
                    "line_no": ln.line_no,
                    "speaker": ln.speaker,
                    "text_en": ln.text,
                    "is_stage": ln.is_stage,
                }
                for ln in parsed_lines
            ]
            if not has_speakers:
                raw_dicts = annotate_speakers_with_ai(
                    final_show_title, season, episode, final_ep_title, raw_dicts, settings
                )
            db.save_episode_script(ep_id, raw_dicts)

    return db.get_episode_detail(ep_id, user_id=user_id)


# ---------- Script Routes ----------
@app.get("/api/episodes/{episode_id}/script")
def api_get_episode_script(
    episode_id: int, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")
    lines = db.get_episode_script(episode_id)
    speakers: List[str] = []
    seen = set()
    for ln in lines:
        sp = ln["speaker"]
        if sp and not ln["is_stage"] and sp not in seen:
            seen.add(sp)
            speakers.append(sp)
    return {
        "episode_id": episode_id,
        "show_title": ep["show_title"],
        "season": ep["season"],
        "episode": ep["episode"],
        "episode_title": ep["episode_title"],
        "source_url": ep.get("source_url", ""),
        "total_lines": len(lines),
        "speakers": speakers,
        "lines": lines,
    }


@app.post("/api/episodes/{episode_id}/script/fetch")
def api_fetch_episode_script(
    episode_id: int, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")

    ep_title = ep.get("episode_title") or ""
    if not ep_title:
        _, ep_title, _ = lookup_tvmaze_metadata(ep["show_title"], ep["season"], ep["episode"])

    lines, _, src_url = fetch_full_episode_script(
        ep["show_title"], ep["season"], ep["episode"], ep_title
    )
    if not lines:
        raise HTTPException(
            status_code=404,
            detail="暂未在公开剧本库找到本集完整台本。你可以点击下方「导入字幕/粘贴文本」，粘贴本集字幕后系统会自动用 AI 标注每一句的说话人！",
        )

    db.save_episode_script(
        episode_id,
        [
            {
                "line_no": ln.line_no,
                "speaker": ln.speaker,
                "text_en": ln.text,
                "is_stage": ln.is_stage,
            }
            for ln in lines
        ],
        source_url=src_url,
    )
    return api_get_episode_script(episode_id, user_id=user_id)


@app.post("/api/episodes/{episode_id}/script/import")
def api_import_episode_script(
    episode_id: int,
    req: ImportScriptRequest,
    user_id: int = Depends(get_current_user_id),
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")

    settings = get_effective_settings(user_id)
    parsed_lines, has_speakers = parse_plain_or_labeled_text(req.raw_text)
    if not parsed_lines:
        raise HTTPException(status_code=400, detail="未能解析出有效台词内容，请检查文本格式。")

    raw_dicts = [
        {
            "line_no": ln.line_no,
            "speaker": ln.speaker,
            "text_en": ln.text,
            "is_stage": ln.is_stage,
        }
        for ln in parsed_lines
    ]

    if not has_speakers and req.auto_label_speakers:
        try:
            raw_dicts = annotate_speakers_with_ai(
                ep["show_title"],
                ep["season"],
                ep["episode"],
                ep.get("episode_title") or "",
                raw_dicts,
                settings,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"AI 标注说话人失败：{exc}")

    db.save_episode_script(episode_id, raw_dicts)
    return api_get_episode_script(episode_id, user_id=user_id)


@app.post("/api/episodes/{episode_id}/script/translate")
def api_translate_script_lines(
    episode_id: int,
    req: TranslateLinesRequest,
    user_id: int = Depends(get_current_user_id),
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")
    settings = get_effective_settings(user_id)
    all_lines = db.get_episode_script(episode_id)
    id_set = set(req.line_ids)
    targets = [ln for ln in all_lines if ln["id"] in id_set and not ln["text_zh"]]

    if targets:
        try:
            translations = translate_script_lines_with_ai(ep["show_title"], targets, settings)
            for line_id, zh in translations.items():
                db.update_script_line_translation(line_id, zh)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"翻译失败：{exc}")

    refreshed = db.get_episode_script(episode_id)
    return {
        "translations": {
            str(ln["id"]): ln["text_zh"] for ln in refreshed if ln["id"] in id_set
        }
    }


@app.post("/api/episodes/{episode_id}/script/lookup")
def api_lookup_script_term(
    episode_id: int,
    req: LookupTermRequest,
    user_id: int = Depends(get_current_user_id),
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")

    clean_term = " ".join(req.term.strip().split())
    if not clean_term:
        raise HTTPException(status_code=400, detail="请选择要查询的单词或短语")

    norm_t = db.normalize_term(clean_term)
    for it in ep.get("items") or []:
        if db.normalize_term(it["term"]) == norm_t:
            return {
                **it,
                "detected_phrase": "",
                "detected_phrase_zh": "",
                "in_flashcards": it["status"] != "known",
            }

    cache_key = (episode_id, norm_t, req.context_line.strip()[:120])
    if cache_key in _LOOKUP_CACHE:
        cached = dict(_LOOKUP_CACHE[cache_key])
        cached["in_flashcards"] = any(
            db.normalize_term(it["term"]) == db.normalize_term(cached["term"]) and it["status"] != "known"
            for it in (ep.get("items") or [])
        )
        return cached

    settings = get_effective_settings(user_id)
    try:
        result = lookup_term_in_context(
            show_title=ep["show_title"],
            term=clean_term,
            context_line=req.context_line.strip(),
            speaker=req.speaker.strip(),
            settings=settings,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"查词失败：{exc}")

    _LOOKUP_CACHE[cache_key] = dict(result)
    result["in_flashcards"] = any(
        db.normalize_term(it["term"]) == db.normalize_term(result["term"]) and it["status"] != "known"
        for it in (ep.get("items") or [])
    )
    return result


@app.post("/api/episodes/{episode_id}/vocab/add")
def api_add_vocab_to_episode(
    episode_id: int,
    req: AddVocabItemRequest,
    user_id: int = Depends(get_current_user_id),
) -> Dict[str, Any]:
    ep = db.get_episode_detail(episode_id, user_id=user_id)
    if not ep:
        raise HTTPException(status_code=404, detail="找不到该剧集记录")
    return db.add_single_vocab_item(episode_id, req.model_dump(), user_id=user_id)


# ---------- Vocab Status, Reviews & Known Words ----------
@app.patch("/api/vocab/{item_id}/status")
def api_update_vocab_status(
    item_id: int,
    req: UpdateStatusRequest,
    user_id: int = Depends(get_current_user_id),
) -> Dict[str, Any]:
    if req.status not in {"learning", "mastered", "known", "starred"}:
        raise HTTPException(status_code=400, detail="Invalid status")
    updated = db.update_item_status(item_id, req.status, user_id=user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="词条不存在")
    return updated


@app.post("/api/vocab/{item_id}/review")
def api_review_vocab(
    item_id: int,
    req: ReviewRequest,
    user_id: int = Depends(get_current_user_id),
) -> Dict[str, Any]:
    if req.rating not in {"again", "hard", "good", "easy"}:
        raise HTTPException(status_code=400, detail="Invalid rating")
    updated = db.review_item(item_id, req.rating, user_id=user_id)
    if not updated:
        raise HTTPException(status_code=404, detail="词条不存在")
    return updated


@app.get("/api/reviews/due")
def api_due_reviews(user_id: int = Depends(get_current_user_id)) -> List[Dict[str, Any]]:
    return db.get_due_reviews(user_id=user_id, limit=40)


@app.get("/api/known-words")
def api_get_known_words(user_id: int = Depends(get_current_user_id)) -> List[Dict[str, Any]]:
    return db.get_known_word_records(user_id=user_id)


@app.post("/api/known-words")
def api_add_known_word(
    req: AddKnownWordRequest, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    if not req.term.strip():
        raise HTTPException(status_code=400, detail="请输入单词或短语")
    db.add_known_word(req.term, user_id=user_id)
    return {"ok": True}


@app.delete("/api/known-words/{word_id}")
def api_delete_known_word(
    word_id: int, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    db.remove_known_word(word_id, user_id=user_id)
    return {"ok": True}


@app.get("/api/tts")
async def api_tts(
    request: Request,
    text: str = Query(..., min_length=1, max_length=500),
    slow: bool = Query(False),
    voice: Optional[str] = Query(None),
) -> FileResponse:
    user = get_optional_user(request)
    user_id = int(user["id"]) if user else 0
    settings = get_effective_settings(user_id)
    chosen_voice = voice or settings.tts_voice or "en-US-AriaNeural"
    try:
        audio_path = await synthesize_speech(text, voice=chosen_voice, slow=slow)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"语音生成失败：{exc}")
    return FileResponse(path=str(audio_path), media_type="audio/mpeg")


# ---------- Scientific CAT-IRT Vocabulary Placement Test ----------
@app.get("/api/placement/info")
def api_placement_info() -> Dict[str, Any]:
    return {
        "corpus_size": get_corpus_size(),
        "stage1_total": 60,
        "stage2_vocab_total": 20,
        "stage2_idiom_total": 6,
    }


@app.post("/api/placement/start")
def api_placement_start() -> Dict[str, Any]:
    return start_placement_session()


@app.post("/api/placement/stage1")
def api_placement_stage1(req: PlacementStage1Request) -> Dict[str, Any]:
    try:
        return submit_stage1(req.session_id, req.known_words)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/placement/answer")
def api_placement_answer(
    req: PlacementAnswerRequest, user_id: int = Depends(get_current_user_id)
) -> Dict[str, Any]:
    try:
        resp = submit_stage2_answer(
            req.session_id,
            selected_index=req.selected_index,
            dont_know=req.dont_know,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if resp.get("done") and req.apply_now:
        res = resp["result"]
        current = get_effective_settings(user_id)
        current.vocab_level = res["recommended_level"]
        current.focus_mode = res["recommended_focus"]
        current.estimated_vocab_size = int(res["estimated_vocab"])
        current.custom_zipf_cutoff = float(res["recommended_zipf_cutoff"])
        if user_id > 0:
            db.save_user_settings_dict(user_id, current.model_dump())
        else:
            save_settings(current)
        res["applied"] = True
    return resp


# ---------- Mobile PWA Connect & Share ----------
@app.get("/api/mobile/info")
def api_mobile_info(request: Request) -> Dict[str, Any]:
    public_url = os.environ.get("BINGEFLUENT_PUBLIC_URL", "").strip().rstrip("/")
    port = request.url.port or 18765
    lan_ip = _detect_lan_ip()
    mobile_url = public_url or f"http://{lan_ip}:{port}"
    return {
        "lan_ip": lan_ip,
        "port": port,
        "mobile_url": mobile_url,
        "is_cloud": bool(public_url),
        "qr_data_url": _make_qr_data_url(mobile_url),
    }


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/manifest.json")
def serve_manifest() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "manifest.json"), media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "sw.js"), media_type="application/javascript")


@app.get("/favicon.ico")
def serve_favicon() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "icons" / "favicon.ico"), media_type="image/x-icon")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not built yet")
    return FileResponse(str(index_path))
