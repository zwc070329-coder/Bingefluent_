import json
import re
from typing import List, Optional, Tuple
from pydantic import BaseModel, Field
from google import genai

from backend.config import UserSettings


class VocabItemSchema(BaseModel):
    term: str = Field(
        description="The exact English phrase, phrasal verb, idiom, or vocabulary word (in canonical/base form, e.g. 'put up with', 'cut someone some slack', 'resent')."
    )
    category: str = Field(
        description="Must be one of: 'phrase' (phrasal verbs, spoken idioms, colloquial chunks), 'vocab' (useful intermediate/advanced single words), or 'plot' (show-specific terms/names needed just to follow this episode)."
    )
    phonetic: str = Field(
        description="American English IPA pronunciation, e.g. '/pʊt ʌp wɪð/'."
    )
    pronunciation_tip: str = Field(
        description="Concise Chinese tip on real-world connected speech, linking, weak forms, or stress in fast TV dialogue (e.g. 'put up 连读并闪音，听起来像 pu-dup')."
    )
    meaning_zh: str = Field(
        description="Accurate, concise Chinese meaning specifically matching how it is used in THIS episode's dialogue (not a long dictionary dump)."
    )
    nuance_note: str = Field(
        description="1 short Chinese sentence explaining register/usage, common traps, or how native speakers use it in daily TV shows."
    )
    safe_example: str = Field(
        description="A natural spoiler-free everyday English example sentence using this exact term."
    )
    safe_example_zh: str = Field(
        description="Natural Chinese translation of safe_example."
    )
    original_line: str = Field(
        description="The authentic dialogue line from this episode where this term appears (keep it short, 1-2 sentences)."
    )
    original_line_zh: str = Field(
        description="Natural Chinese translation of original_line."
    )
    difficulty: str = Field(
        description="CEFR/difficulty badge such as 'B1', 'B2', 'C1', or 'Plot'."
    )
    frequency_rank: int = Field(
        description="Priority order from 1 (most valuable to learn before watching) upwards."
    )


class EpisodeAnalysisSchema(BaseModel):
    show_title: str = Field(description="Canonical English title of the TV show.")
    episode_title: str = Field(description="English title of this specific episode, if known.")
    summary_zh: str = Field(
        description="1-2 sentence spoiler-free Chinese overview of this episode's language style and listening focus."
    )
    items: List[VocabItemSchema] = Field(
        description="Curated study items for this episode."
    )


class ShowResolutionSchema(BaseModel):
    english_title: str = Field(description="Official English title of the TV show.")
    episode_title: str = Field(default="", description="Official English title of the episode if known.")


def _make_client(api_key: str) -> genai.Client:
    if not api_key or not api_key.strip():
        raise ValueError("尚未配置 Gemini API Key，请先在右上角「设置」中填写你的 API Key。")
    return genai.Client(api_key=api_key.strip())


def test_api_key(api_key: str, model: str = "gemini-4-hydrogen") -> str:
    client = _make_client(api_key)
    interaction = client.interactions.create(
        model=model,
        input="Reply with exactly: OK",
        store=False,
    )
    text = (interaction.output_text or "").strip()
    return text or "OK"


def resolve_show_with_gemini(
    query: str, season: int, episode: int, settings: UserSettings
) -> Tuple[str, str]:
    """Translate Chinese or informal show name into canonical English show title."""
    client = _make_client(settings.gemini_api_key)
    prompt = (
        f"Identify the official English TV series title for user query: '{query}' "
        f"(Season {season}, Episode {episode}). Return JSON only."
    )
    try:
        interaction = client.interactions.create(
            model=settings.gemini_model,
            input=prompt,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": ShowResolutionSchema.model_json_schema(),
            },
            store=False,
        )
        parsed = ShowResolutionSchema.model_validate_json(interaction.output_text)
        return parsed.english_title.strip() or query, parsed.episode_title.strip()
    except Exception:
        return query, ""


def _build_profile_guidance(settings: UserSettings, known_words: List[str]) -> str:
    focus_map = {
        "phrases_first": (
            "CRITICAL PRIORITY: The learner has a solid single-word reading base (~5,000-6,000 words) "
            "but struggles specifically with spoken phrasal verbs, colloquial idioms, slang, and everyday conversational chunks.\n"
            "Make ~65-70% of items category='phrase' (authentic spoken phrasal verbs, idioms, and conversational chunks from THIS episode), "
            "~20-25% category='vocab' (useful B2/C1 single words above basic 4,000 level, or false-friend words), "
            "and at most 2-3 items category='plot' (key proper nouns or episode-specific terms)."
        ),
        "balanced": (
            "Balance ~50% category='phrase' (spoken phrasal verbs and idioms), "
            "~40% category='vocab' (useful single words at the learner's target level), "
            "and ~10% category='plot'."
        ),
        "vocab_first": (
            "Prioritize ~60% category='vocab' (high-value single words above the learner's known baseline), "
            "~30% category='phrase' (key idioms/phrasal verbs), and ~10% category='plot'."
        ),
    }
    focus_text = focus_map.get(settings.focus_mode, focus_map["phrases_first"])

    known_sample = known_words[:250]
    known_block = (
        f"\nDO NOT include any of these already-known terms: {', '.join(known_sample)}\n"
        if known_sample
        else ""
    )

    return (
        f"Learner Vocabulary Level: {settings.vocab_level} single words.\n"
        f"Skip elementary/high-school basic single words (top 3,500-4,000 common words like cancel, afford, awkward, remind, hesitate) "
        f"UNLESS they are part of an idiomatic phrase or unexpected spoken meaning.\n"
        f"{focus_text}\n"
        f"Target total items: approximately {settings.target_items} (quality over quantity, no fluff).{known_block}"
    )


def _extract_json_fallback(raw_text: str) -> dict:
    raw = raw_text.strip()
    # Strip markdown code fences if present
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.DOTALL)
    if m:
        raw = m.group(1)
    else:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1:
            raw = raw[start : end + 1]
    return json.loads(raw)


def analyze_transcript_with_gemini(
    show_title: str,
    season: int,
    episode: int,
    episode_title: str,
    transcript_text: str,
    known_words: List[str],
    settings: UserSettings,
) -> EpisodeAnalysisSchema:
    """Analyze a verbatim transcript using Gemini Interactions API structured output."""
    client = _make_client(settings.gemini_api_key)
    profile_guidance = _build_profile_guidance(settings, known_words)

    # Trim extremely long scripts gracefully while keeping ~45,000 chars (covers full 60-min episode)
    clipped = transcript_text[:45000]

    prompt = f"""You are an expert English listening & TV-show language coach for Chinese learners.
Analyze the following verbatim English transcript for:
Show: {show_title}
Season {season}, Episode {episode}{f' - "{episode_title}"' if episode_title else ''}

{profile_guidance}

Requirements:
1. Every extracted item MUST actually appear in the provided transcript.
2. For `original_line`, quote the exact authentic dialogue line from the transcript (clean up speaker labels nicely if needed).
3. For `safe_example`, invent a DIFFERENT natural everyday English sentence with ZERO plot spoilers for the show.
4. For `pronunciation_tip`, give practical spoken-English listening tips in Chinese (linking, flapping, weak forms, reduction, rhythm) so the learner can actually HEAR it when watching the episode at native speed.
5. For `meaning_zh`, give ONLY the meaning used in this episode's context.
6. Sort `frequency_rank` from 1 upwards in order of highest practical value.

=== TRANSCRIPT START ===
{clipped}
=== TRANSCRIPT END ===
"""

    interaction = client.interactions.create(
        model=settings.gemini_model,
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": EpisodeAnalysisSchema.model_json_schema(),
        },
        store=False,
    )
    return EpisodeAnalysisSchema.model_validate_json(interaction.output_text)


def research_and_analyze_episode_with_gemini(
    show_title: str,
    season: int,
    episode: int,
    episode_title: str,
    known_words: List[str],
    settings: UserSettings,
) -> Tuple[EpisodeAnalysisSchema, str]:
    """
    Fallback when direct scraping couldn't fetch a transcript:
    Step 1: Use Gemini's built-in Google Search + URL Context tools to find the real episode transcript/dialogue online.
    Step 2: Structure the extracted dialogue & phrases into our strict JSON schema.
    Returns (EpisodeAnalysisSchema, source_url_hint).
    """
    client = _make_client(settings.gemini_api_key)
    profile_guidance = _build_profile_guidance(settings, known_words)

    ep_code = f"S{season:02d}E{episode:02d}"
    search_prompt = f"""Search the web for the English transcript, subtitles, or notable quotes/dialogue of the TV episode:
"{show_title}" Season {season} Episode {episode} ({ep_code}){f' "{episode_title}"' if episode_title else ''}.

Look up transcript sites (such as Springfield! Springfield!, Forever Dreaming, Subslikescript, TVShowTranscripts, Wiki quote pages, or episode dialogue recaps) and read them with URL context if available.
Then compile:
1. The official episode title.
2. Around 25-35 authentic English dialogue lines from this specific episode that contain useful spoken phrasal verbs, colloquial idioms, and intermediate/advanced vocabulary suitable for a Chinese learner preparing to watch this episode.
3. Include the exact expressions and the authentic dialogue lines where they appear. Do not fabricate random unrelated lines — ground them in what you found online."""

    search_interaction = client.interactions.create(
        model=settings.gemini_model,
        input=search_prompt,
        tools=[
            {"type": "google_search"},
            {"type": "url_context"},
        ],
        store=False,
    )

    research_notes = search_interaction.output_text or ""

    # Try to capture a citation URL if available in steps
    found_url = ""
    try:
        for step in getattr(search_interaction, "steps", []) or []:
            if getattr(step, "type", "") == "model_output":
                for block in getattr(step, "content", []) or []:
                    for ann in getattr(block, "annotations", []) or []:
                        url = getattr(ann, "url", None) or (
                            ann.get("url") if isinstance(ann, dict) else None
                        )
                        if url:
                            found_url = url
                            break
                    if found_url:
                        break
            if found_url:
                break
    except Exception:
        pass

    structure_prompt = f"""You are an expert English listening & TV-show language coach for Chinese learners.
Using the web-researched episode dialogue notes below for "{show_title}" Season {season} Episode {episode} ({ep_code}), create a curated pre-watch study guide.

{profile_guidance}

Requirements:
1. Ground every item in the episode dialogue notes below.
2. For `safe_example`, write a spoiler-free everyday English example sentence.
3. For `pronunciation_tip`, write a practical Chinese listening tip about connected speech, linking, weak forms, or stress.
4. For `meaning_zh`, give the exact meaning used in this context.

=== RESEARCHED EPISODE DIALOGUE & NOTES ===
{research_notes[:35000]}
=== END NOTES ===
"""

    structured_interaction = client.interactions.create(
        model=settings.gemini_model,
        input=structure_prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": EpisodeAnalysisSchema.model_json_schema(),
        },
        store=False,
    )

    try:
        parsed = EpisodeAnalysisSchema.model_validate_json(
            structured_interaction.output_text
        )
    except Exception:
        data = _extract_json_fallback(structured_interaction.output_text or "{}")
        parsed = EpisodeAnalysisSchema(**data)

    return parsed, found_url
