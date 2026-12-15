import json
import re
from typing import List, Tuple
import httpx
from pydantic import BaseModel, Field

from backend.config import PROVIDER_PRESETS, UserSettings
from backend.vocab_filter import filter_vocab_items


class VocabItemSchema(BaseModel):
    term: str = Field(
        description="The exact English phrase, phrasal verb, idiom, or vocabulary word."
    )
    category: str = Field(
        description="Must be one of: 'phrase', 'vocab', or 'plot'."
    )
    phonetic: str = Field(default="", description="American English IPA pronunciation.")
    pronunciation_tip: str = Field(
        default="",
        description="Concise Chinese tip on connected speech, linking, weak forms, or stress.",
    )
    meaning_zh: str = Field(description="Concise Chinese meaning in this episode's context.")
    nuance_note: str = Field(default="", description="1 short Chinese usage/register tip.")
    safe_example: str = Field(default="", description="Spoiler-free everyday English example.")
    safe_example_zh: str = Field(default="", description="Chinese translation of safe_example.")
    original_line: str = Field(default="", description="Authentic dialogue line from this episode.")
    original_line_zh: str = Field(default="", description="Chinese translation of original_line.")
    difficulty: str = Field(default="B2", description="CEFR level such as 'B2', 'C1', or 'Plot'.")
    frequency_rank: int = Field(default=1, description="Priority order from 1 upwards.")


class EpisodeAnalysisSchema(BaseModel):
    show_title: str = Field(description="Canonical English title of the TV show.")
    episode_title: str = Field(default="", description="English title of this episode.")
    summary_zh: str = Field(
        default="",
        description="1-2 sentence spoiler-free Chinese overview of this episode's language style and listening focus.",
    )
    items: List[VocabItemSchema] = Field(default_factory=list)


def _extract_json(raw_text: str) -> dict:
    raw = (raw_text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.DOTALL)
    if m:
        raw = m.group(1)
    else:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1:
            raw = raw[start : end + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Resilient recovery if a long response was truncated mid-array inside "items": [...]
        items_pos = raw.find('"items"')
        if items_pos != -1:
            # Find the last complete object closing '}' before the end
            last_obj_end = raw.rfind("}")
            while last_obj_end > items_pos:
                candidate = raw[: last_obj_end + 1].rstrip().rstrip(",") + "]}"
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    last_obj_end = raw.rfind("}", items_pos, last_obj_end)
        raise


def _get_base_url(settings: UserSettings) -> str:
    if settings.api_base_url and settings.api_base_url.strip():
        return settings.api_base_url.strip().rstrip("/")
    preset = PROVIDER_PRESETS.get(settings.provider, {})
    return (preset.get("base_url") or "https://api.deepseek.com/v1").rstrip("/")


def _call_openai_compat(
    api_key: str,
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = True,
    timeout: float = 95.0,
) -> str:
    if not api_key or not api_key.strip():
        raise ValueError("尚未配置 API Key，请先在「设置」中填写你的 API Key。")

    url = f"{base_url.rstrip('/')}/chat/completions"
    is_openrouter = "openrouter.ai" in base_url
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    if is_openrouter:
        headers["HTTP-Referer"] = "https://bingefluent.onrender.com"
        headers["X-Title"] = "BingeFluent"

    # For OpenRouter free models, try fallback free models automatically on upstream 429/502/empty content
    candidate_models = [model]
    if is_openrouter and (model == "openrouter/free" or model.endswith(":free")):
        for fb in (
            "openrouter/free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "z-ai/glm-5.3:free",
            "google/gemma-4-31b-it:free",
        ):
            if fb not in candidate_models:
                candidate_models.append(fb)

    last_err: Exception | None = None
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for cand_model in candidate_models:
            payload = {
                "model": cand_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.45,
                "max_tokens": 4500 if is_openrouter else 6000,
            }
            if cand_model == "deepseek-reasoner":
                payload.pop("temperature", None)
            elif json_mode and not is_openrouter:
                payload["response_format"] = {"type": "json_object"}

            try:
                resp = client.post(url, headers=headers, json=payload)
            except Exception as exc:
                last_err = exc
                continue

            if resp.status_code >= 400:
                try:
                    err_data = resp.json()
                    err_msg = err_data.get("error", {}).get("message") or resp.text
                except Exception:
                    err_msg = resp.text
                last_err = RuntimeError(f"API 返回错误 ({resp.status_code})：{err_msg}")
                # Retry next free fallback on rate-limit / transient upstream errors
                if is_openrouter and resp.status_code in (400, 429, 500, 502, 503):
                    continue
                raise last_err

            try:
                data = resp.json()
            except Exception:
                last_err = RuntimeError(
                    f"API 返回非 JSON 内容 (HTTP {resp.status_code}, {resp.headers.get('content-type')}): {resp.text[:200]!r}"
                )
                continue

            choices = data.get("choices") or []
            content = (choices[0].get("message", {}).get("content", "") or "").strip() if choices else ""
            if content:
                return content
            last_err = RuntimeError("模型未返回有效文本内容。")

    raise last_err or RuntimeError("模型未返回任何内容。")


def test_connection(
    provider: str,
    api_key: str,
    model: str,
    api_base_url: str = "",
) -> str:
    if not api_key or not api_key.strip():
        raise ValueError("请先输入 API Key。")

    if provider == "gemini":
        from backend.gemini_service import test_api_key as gemini_test

        return gemini_test(api_key, model or "gemini-4-hydrogen")

    base_url = (
        api_base_url.strip()
        or PROVIDER_PRESETS.get(provider, {}).get("base_url")
        or "https://api.deepseek.com/v1"
    )
    reply = _call_openai_compat(
        api_key=api_key,
        base_url=base_url,
        model=model or "deepseek-chat",
        system_prompt="You are a concise assistant.",
        user_prompt="Reply with exactly: OK",
        json_mode=False,
        timeout=25.0,
    )
    return reply.strip() or "OK"


def resolve_show_title(
    query: str, season: int, episode: int, settings: UserSettings, media_type: str = "tv"
) -> Tuple[str, str]:
    if settings.provider == "gemini":
        from backend.gemini_service import resolve_show_with_gemini

        return resolve_show_with_gemini(query, season, episode, settings)

    try:
        kind_prompt = (
            f"Identify the official English MOVIE title for '{query}'"
            + (f" (released around {episode})" if episode and episode > 1900 else "")
            if media_type == "movie"
            else f"Identify the official English TV series title for '{query}' (Season {season}, Episode {episode})"
        )
        raw = _call_openai_compat(
            api_key=settings.api_key,
            base_url=_get_base_url(settings),
            model=settings.model,
            system_prompt="Return valid JSON only with keys english_title and episode_title.",
            user_prompt=f'{kind_prompt}. Return JSON: {{"english_title": "...", "episode_title": "..."}}',
            json_mode=True,
            timeout=25.0,
        )
        data = _extract_json(raw)
        return (data.get("english_title") or query).strip(), (data.get("episode_title") or "").strip()
    except Exception:
        return query, ""


def _build_profile_guidance(settings: UserSettings, known_words: List[str]) -> str:
    level_rules = {
        "2500-4000": "CEFR B1+ to B2 level. Skip elementary/junior-high words (top 2,500).",
        "5000-6000": (
            "CEFR B2 to C1 level (CET-6+ learner who ALREADY knows the top 5,000 English words!).\n"
            "STRICT EXCLUSION RULE: NEVER output A1/A2/B1 basic words (e.g., conjunctions, pronouns, common verbs/nouns like "
            "'instead', 'meanwhile', 'murder', 'award', 'visiting', 'afford', 'cancel', 'awkward', 'remind'), "
            "NEVER output bare numbers or 2-letter acronyms (like '4000', 'TV'), "
            "NEVER output basic grammar pairs or literal non-idiomatic combinations (like 'try to', 'instead of', 'learn that', "
            "'give an award', 'come to town', 'talk show', 'weight gain', 'look forward to', 'make fun of', 'hang out').\n"
            "EVERY single item MUST feel genuinely useful, idiomatic, or challenging to a 5,500-word Chinese learner!"
        ),
        "7000-9000": "CEFR C1 level. Only select advanced idioms, slang, subtle phrasal verbs, and C1+ vocabulary.",
        "10000+": "CEFR C1-C2 native level. Focus strictly on nuanced slang, cultural idioms, and rare expressive vocabulary.",
    }
    level_block = level_rules.get(settings.vocab_level, level_rules["5000-6000"])

    focus_map = {
        "phrases_first": (
            "SELECTION RATIO: ~70% category='phrase' (ONLY truly idiomatic phrasal verbs, slang, witty spoken expressions, "
            "and colloquial chunks whose meaning is NOT obvious word-by-word!), "
            "~25% category='vocab' (genuinely intermediate-advanced B2/C1 single words with frequency rank > 5,000), "
            "and AT MOST 1-2 items category='plot' (only truly essential show-specific references; skip plain character names if obvious)."
        ),
        "balanced": (
            "SELECTION RATIO: ~50% category='phrase' (idiomatic phrasal verbs & slang), "
            "~45% category='vocab' (genuinely challenging B2/C1 single words), and at most 1-2 category='plot'."
        ),
        "vocab_first": (
            "SELECTION RATIO: ~65% category='vocab' (challenging B2/C1 single words), "
            "~30% category='phrase' (idiomatic expressions), and at most 1-2 category='plot'."
        ),
    }
    focus_text = focus_map.get(settings.focus_mode, focus_map["phrases_first"])

    known_sample = known_words[:300]
    known_block = (
        f"\nDO NOT include any of these already-known terms: {', '.join(known_sample)}\n"
        if known_sample
        else ""
    )

    return (
        f"Learner Profile: {level_block}\n"
        f"{focus_text}\n"
        f"QUALITY OVER QUANTITY: Aim for {settings.target_items} items, "
        f"but NEVER pad the list with easy/basic words just to reach {settings.target_items}! "
        f"18 genuinely awesome B2/C1 idioms and words is 10x better than 24 padded with elementary words.{known_block}"
    )


JSON_FORMAT_INSTRUCTION = """Return ONLY a valid JSON object matching this exact structure (keep each field concise, 1 sentence max, no markdown fences, escape any inner double quotes):
{
  "show_title": "<Canonical English Show Title>",
  "episode_title": "<Official Episode Title>",
  "summary_zh": "<1-2句简短中文无剧透点评：本集语言风格、语速与听力重难点>",
  "items": [
    {
      "term": "<authentic idiomatic phrase, slang, phrasal verb, or B2/C1 word>",
      "category": "phrase",
      "phonetic": "<American English IPA>",
      "pronunciation_tip": "<20字以内中文连读/弱读/吞音听力提示>",
      "meaning_zh": "<简短精准的本集语境中文释义>",
      "nuance_note": "<25字以内中文地道用法或易混点提醒>",
      "safe_example": "<1 short spoiler-free everyday English example sentence>",
      "safe_example_zh": "<安全例句中文翻译>",
      "original_line": "<1 concise authentic dialogue line from THIS episode>",
      "original_line_zh": "<原剧台词中文翻译>",
      "difficulty": "B2",
      "frequency_rank": 1
    }
  ]
}
category MUST be one of: "phrase", "vocab", "plot".
"""


def generate_episode_analysis(
    show_title: str,
    season: int,
    episode: int,
    episode_title: str,
    episode_summary: str,
    manual_transcript: str,
    known_words: List[str],
    settings: UserSettings,
    media_type: str = "tv",
) -> Tuple[EpisodeAnalysisSchema, str, str]:
    """
    Unified AI analysis entrypoint with programmatic wordfreq hard-filtering
    and automatic top-up if too many basic words were filtered out.
    Returns (EpisodeAnalysisSchema, source_type, source_url).
    """
    if settings.provider == "gemini":
        from backend.gemini_service import (
            analyze_transcript_with_gemini,
            research_and_analyze_episode_with_gemini,
        )

        g_settings = settings.model_copy(
            update={
                "gemini_api_key": settings.api_key or settings.gemini_api_key,
                "gemini_model": settings.model or settings.gemini_model,
            }
        )
        if manual_transcript:
            res = analyze_transcript_with_gemini(
                show_title, season, episode, episode_title, manual_transcript, known_words, g_settings
            )
            src, url = "manual", ""
        else:
            res, url = research_and_analyze_episode_with_gemini(
                show_title, season, episode, episode_title, known_words, g_settings
            )
            src = "gemini_search"

        kept, _ = filter_vocab_items(
            [it.model_dump() for it in res.items],
            settings.vocab_level,
            known_words,
            custom_zipf_cutoff=settings.custom_zipf_cutoff,
        )
        res.items = [VocabItemSchema(**it) for it in kept]
        return res, src, url

    profile_guidance = _build_profile_guidance(settings, known_words)
    is_movie = media_type == "movie"
    ep_code = (f"Movie ({episode})" if episode and episode > 1900 else "Movie") if is_movie else f"S{season:02d}E{episode:02d}"
    media_desc = f'Movie: "{show_title}"' + (f" ({episode})" if is_movie and episode and episode > 1900 else "") if is_movie else f'Show: {show_title}\nSeason {season}, Episode {episode} ({ep_code})' + (f' - "{episode_title}"' if episode_title else "")
    system_prompt = (
        "You are an elite American/British TV & Film English listening coach for advanced-intermediate Chinese learners. "
        "You strictly reject elementary/textbook words and trivial literal phrases, curating ONLY genuinely idiomatic spoken expressions, "
        "slang, phrasal verbs, and B2/C1 vocabulary that actually trip up learners when watching movies or TV shows. Always output strict valid JSON."
    )

    if manual_transcript:
        source_type = "manual"
        max_chars = 15000 if "models.github.ai" in _get_base_url(settings) else 42000
        clipped = manual_transcript[:max_chars]
        user_prompt = f"""Analyze the following verbatim English subtitle/transcript for:
{media_desc}

{profile_guidance}

Rules:
1. Every extracted item MUST actually appear in the transcript below.
2. `original_line` MUST quote the real dialogue line from the transcript.
3. `safe_example` MUST be a different everyday English sentence with ZERO plot spoilers.
4. `pronunciation_tip` MUST explain real-world connected speech / linking / weak forms / stress in Chinese.
5. Sort `frequency_rank` from 1 upwards by practical value.

{JSON_FORMAT_INSTRUCTION}

=== TRANSCRIPT START ===
{clipped}
=== TRANSCRIPT END ===
"""
    else:
        source_type = "deepseek_ai" if settings.provider == "deepseek" else "ai_knowledge"
        summary_block = (
            f"Identification Context (ONLY to confirm which title this is — DO NOT scrape basic words from this blurb!): {episode_summary}\n"
            if episode_summary
            else ""
        )
        target_label = f'the English movie "{show_title}"' if is_movie else f'the TV episode "{show_title}" {ep_code}'
        user_prompt = f"""Curate a high-value pre-watch English spoken-phrase & B2/C1 vocabulary guide for {target_label}:
{media_desc}
{summary_block}
{profile_guidance}

CRITICAL RULES:
1. Draw from the ACTUAL spoken dialogue, iconic lines, banter, slang, phrasal verbs, and character expressions used in {target_label} — DO NOT extract simple words from any short summary blurb!
2. Every `phrase` MUST be genuinely idiomatic, colloquial, or non-literal (something the learner might miss when hearing it at native speed).
3. Every `vocab` single word MUST be genuinely B2/C1 level above the learner's vocabulary threshold.
4. `original_line` should reflect authentic dialogue from this {"movie" if is_movie else "episode"}.
5. `safe_example` MUST be a different everyday English sentence with ZERO plot spoilers.
6. `pronunciation_tip` MUST give practical Chinese connected-speech listening tips (linking, flapping, reductions, stress).

{JSON_FORMAT_INSTRUCTION}
"""

    raw_text = _call_openai_compat(
        api_key=settings.api_key,
        base_url=_get_base_url(settings),
        model=settings.model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        json_mode=True,
        timeout=110.0,
    )

    data = _extract_json(raw_text)
    parsed = EpisodeAnalysisSchema(**data)

    # Layer 1 Hard Programmatic Filter
    kept, rejected = filter_vocab_items(
        [it.model_dump() for it in parsed.items],
        vocab_level=settings.vocab_level,
        known_terms=known_words,
        max_plot_items=2,
        custom_zipf_cutoff=settings.custom_zipf_cutoff,
    )

    # Automatic Top-Up Pass if too many basic items were filtered out (< 12 remaining and not manual short text)
    min_desired = min(14, max(10, settings.target_items - 6))
    if len(kept) < min_desired:
        needed = max(6, settings.target_items - len(kept))
        already_terms = [it["term"] for it in kept]
        topup_prompt = f"""We are building a B2/C1 spoken-English study guide for "{show_title}" {ep_code}{f' ("{episode_title}")' if episode_title else ''}.
Already selected items (DO NOT repeat): {', '.join(already_terms)}
Previously rejected as TOO BASIC (DO NOT repeat or output anything similarly easy): {', '.join(rejected[:40])}

Provide {needed} MORE genuinely challenging B2/C1 spoken idioms, slang, non-literal phrasal verbs, and advanced expressive vocabulary from this episode and show's authentic dialogue style.
STRICTLY NO elementary words, NO basic grammar pairs ('try to', 'instead of'), NO literal everyday compounds.
{JSON_FORMAT_INSTRUCTION}"""
        try:
            topup_raw = _call_openai_compat(
                api_key=settings.api_key,
                base_url=_get_base_url(settings),
                model=settings.model,
                system_prompt=system_prompt,
                user_prompt=topup_prompt,
                json_mode=True,
                timeout=85.0,
            )
            topup_data = _extract_json(topup_raw)
            topup_parsed = EpisodeAnalysisSchema(**topup_data)
            combined = kept + [it.model_dump() for it in topup_parsed.items]
            kept, _ = filter_vocab_items(
                combined,
                vocab_level=settings.vocab_level,
                known_terms=known_words,
                max_plot_items=2,
                custom_zipf_cutoff=settings.custom_zipf_cutoff,
            )
        except Exception:
            pass

    parsed.items = [VocabItemSchema(**it) for it in kept[: settings.target_items]]
    return parsed, source_type, ""


def annotate_speakers_with_ai(
    show_title: str,
    season: int,
    episode: int,
    episode_title: str,
    raw_lines: List[dict],
    settings: UserSettings,
) -> List[dict]:
    """
    Use AI to infer and attach a speaker name to every line of an unlabeled subtitle/transcript.
    Processes in chunks of 60 lines to remain fast and accurate.
    """
    if not raw_lines:
        return []
    if not settings.api_key:
        raise ValueError("尚未配置 API Key，无法自动标注说话人。")

    ep_code = f"S{season:02d}E{episode:02d}"
    annotated = [dict(ln) for ln in raw_lines]
    chunk_size = 60

    for start in range(0, len(annotated), chunk_size):
        chunk = annotated[start : start + chunk_size]
        numbered = "\n".join(
            f"{ln['line_no']}. {ln['text_en']}" for ln in chunk
        )
        prompt = f"""You are labeling speaker names for subtitles of the TV show "{show_title}" {ep_code}{f' ("{episode_title}")' if episode_title else ''}.
For EVERY line number below, identify the most likely character speaking that line (use the character's English name, e.g. Cartman, Kyle, Monica, Phil, or "Narrator" / "Voice" if an announcer, or "场景" if it's purely a sound effect/stage direction).
If uncertain between minor unnamed characters, use a concise role label like "Man", "Woman", "Doctor", "Teacher".

Return ONLY valid JSON:
{{"speakers": {{"1": "CharacterName", "2": "CharacterName"}}}}

Lines:
{numbered}
"""
        try:
            if settings.provider == "gemini":
                from google import genai

                client = genai.Client(api_key=settings.api_key)
                resp = client.interactions.create(
                    model=settings.model or "gemini-4-hydrogen",
                    input=prompt,
                    store=False,
                )
                raw = resp.output_text or "{}"
            else:
                raw = _call_openai_compat(
                    api_key=settings.api_key,
                    base_url=_get_base_url(settings),
                    model=settings.model,
                    system_prompt="You accurately identify TV show character speakers for subtitle lines. Return valid JSON only.",
                    user_prompt=prompt,
                    json_mode=True,
                    timeout=75.0,
                )
            data = _extract_json(raw)
            sp_map = data.get("speakers") or {}
            for ln in chunk:
                k = str(ln["line_no"])
                sp = (sp_map.get(k) or "").strip()
                if sp:
                    ln["speaker"] = sp
                    if sp in {"场景", "Scene", "SFX"}:
                        ln["is_stage"] = True
                elif not ln.get("speaker"):
                    ln["speaker"] = "未知角色"
        except Exception:
            for ln in chunk:
                if not ln.get("speaker"):
                    ln["speaker"] = "未知角色"

    return annotated


def translate_script_lines_with_ai(
    show_title: str,
    lines: List[dict],
    settings: UserSettings,
) -> dict[int, str]:
    """Translate one or a batch of script lines into natural conversational Chinese."""
    if not lines:
        return {}
    if not settings.api_key:
        raise ValueError("尚未配置 API Key，无法翻译台词。")

    payload_lines = "\n".join(
        f"{ln['id']}. [{ln.get('speaker') or 'Character'}]: {ln['text_en']}"
        for ln in lines
    )
    prompt = f"""Translate the following TV dialogue lines from "{show_title}" into natural, idiomatic spoken Chinese (字幕组地道口语风格，保留语气和幽默感).
Return ONLY valid JSON mapping each numeric line id (as string) to its Chinese translation:
{{"translations": {{"123": "中文翻译"}}}}

Lines:
{payload_lines}
"""
    if settings.provider == "gemini":
        from google import genai

        client = genai.Client(api_key=settings.api_key)
        resp = client.interactions.create(
            model=settings.model or "gemini-4-hydrogen",
            input=prompt,
            store=False,
        )
        raw = resp.output_text or "{}"
    else:
        raw = _call_openai_compat(
            api_key=settings.api_key,
            base_url=_get_base_url(settings),
            model=settings.model,
            system_prompt="You are a professional TV subtitle translator. Output valid JSON only.",
            user_prompt=prompt,
            json_mode=True,
            timeout=65.0,
        )

    data = _extract_json(raw)
    trans = data.get("translations") or {}
    result: dict[int, str] = {}
    for ln in lines:
        zh = (trans.get(str(ln["id"])) or "").strip()
        if zh:
            result[int(ln["id"])] = zh
    return result


def lookup_term_in_context(
    show_title: str,
    term: str,
    context_line: str,
    speaker: str,
    settings: UserSettings,
) -> dict:
    """
    Look up a clicked word or selected phrase inside its exact TV dialogue line.
    If the clicked single word is clearly part of a fixed spoken phrase/idiom in that sentence,
    also returns `suggested_phrase` so the learner gets the full idiomatic chunk!
    """
    if not settings.api_key:
        raise ValueError("尚未配置 API Key，无法查词。")

    prompt = f"""A Chinese English learner watching "{show_title}" clicked/selected: "{term}"
Full dialogue line ({speaker or 'Character'}): "{context_line}"

Explain "{term}" specifically as it is used in THIS sentence.
IMPORTANT: If the learner clicked a single word that is actually part of a well-known phrasal verb or idiom in this sentence (e.g. clicked "minding" in "minding your own business", or "get" in "get over it"), set "term" to the canonical expression/word the learner clicked, AND set "detected_phrase" to the full idiomatic phrase (otherwise set "detected_phrase" to "").

Return ONLY valid JSON:
{{
  "term": "<base/canonical form of the clicked word or selected phrase>",
  "detected_phrase": "<full idiom/phrasal verb if applicable, else empty string>",
  "detected_phrase_zh": "<meaning of detected_phrase if non-empty, else empty string>",
  "category": "phrase or vocab",
  "phonetic": "<American English IPA>",
  "pronunciation_tip": "<20字以内中文连读/弱读/重音听力提示>",
  "meaning_zh": "<精准贴合当前这句台词语境的中文释义>",
  "nuance_note": "<25字以内中文口语用法/语气说明>",
  "safe_example": "<1 short everyday English example sentence>",
  "safe_example_zh": "<例句中文翻译>",
  "original_line": "{context_line.replace('"', "'")}",
  "original_line_zh": "<这句原台词的地道中文翻译>",
  "difficulty": "B1 or B2 or C1"
}}
"""
    if settings.provider == "gemini":
        from google import genai

        client = genai.Client(api_key=settings.api_key)
        resp = client.interactions.create(
            model=settings.model or "gemini-4-hydrogen",
            input=prompt,
            store=False,
        )
        raw = resp.output_text or "{}"
    else:
        raw = _call_openai_compat(
            api_key=settings.api_key,
            base_url=_get_base_url(settings),
            model=settings.model,
            system_prompt="You are a concise, accurate American/British TV English dictionary & listening coach. Return valid JSON only.",
            user_prompt=prompt,
            json_mode=True,
            timeout=35.0,
        )

    data = _extract_json(raw)
    if not data.get("term"):
        data["term"] = term.strip()
    if data.get("category") not in {"phrase", "vocab"}:
        data["category"] = "phrase" if " " in data["term"] else "vocab"
    data["original_line"] = data.get("original_line") or context_line
    return data
