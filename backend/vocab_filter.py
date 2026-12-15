import re
from typing import Dict, Iterable, List, Set, Tuple
from wordfreq import zipf_frequency

# Zipf frequency cutoffs for single-word `vocab` items.
# Anything >= cutoff is considered too basic for the learner's level and rejected.
LEVEL_ZIPF_CUTOFF: Dict[str, float] = {
    "2500-4000": 4.65,
    "5000-6000": 4.05,  # Blocks: when(6.37), but(6.63), tv(5.20), instead(5.24), award(4.88), murder(4.86), afford(4.57), meanwhile(4.48), visiting(4.44), remind(4.37), awkward(4.29), cancel(4.18)
    "7000-9000": 3.75,
    "10000+": 3.40,
}

# Core function words & elementary words that should NEVER be suggested as vocab cards
ALWAYS_BLOCK_WORDS: Set[str] = {
    "a", "an", "the", "and", "or", "but", "if", "so", "yet", "nor", "for",
    "when", "where", "why", "how", "what", "who", "whom", "whose", "which", "that", "this", "these", "those",
    "i", "you", "he", "she", "it", "we", "they", "me", "him", "her", "us", "them",
    "my", "your", "his", "its", "our", "their", "mine", "yours", "ours", "theirs",
    "is", "am", "are", "was", "were", "be", "been", "being",
    "do", "does", "did", "done", "have", "has", "had",
    "will", "would", "shall", "should", "can", "could", "may", "might", "must",
    "in", "on", "at", "to", "of", "by", "with", "from", "up", "down", "out", "off", "over", "under", "about", "into", "through", "during", "before", "after", "above", "below", "between", "among",
    "not", "no", "yes", "ok", "okay", "tv", "hi", "hey", "bye", "well", "just", "very", "too", "also", "only", "even", "still", "already", "almost", "always", "never", "often", "sometimes", "usually",
    "here", "there", "now", "then", "today", "tomorrow", "yesterday", "again", "soon",
    "instead", "meanwhile", "however", "therefore", "although", "though", "because", "since", "while", "until", "unless",
    "award", "murder", "visit", "visiting", "show", "host", "town", "weight", "gain", "learn", "try", "give", "make", "take", "get", "go", "come", "know", "think", "look", "want", "need", "use", "find", "tell", "ask", "work", "seem", "feel", "leave", "call",
}

# Elementary / non-idiomatic grammar collocations & textbook phrases that waste a 5,000+ learner's time
TRIVIAL_PHRASES: Set[str] = {
    "try to", "want to", "have to", "need to", "used to", "going to", "able to",
    "like to", "love to", "hate to", "plan to", "hope to", "decide to", "forget to",
    "remember to", "start to", "begin to", "continue to", "seem to", "appear to",
    "instead of", "because of", "in front of", "a lot of", "lots of", "kind of", "sort of",
    "out of", "full of", "part of", "in order to", "as well as", "such as", "due to",
    "learn that", "know that", "think that", "say that", "see that", "hear that",
    "find that", "feel that", "believe that", "realize that", "hope that",
    "come to town", "go to town", "give an award", "win an award",
    "talk show", "talk-show host", "talk show host", "weight gain", "weight loss",
    "look at", "listen to", "wait for", "talk to", "ask for", "think about",
    "come back", "go back", "get up", "wake up", "sit down", "stand up",
    "turn on", "turn off", "put on", "take off", "pick up", "give up",
    "look for", "look after", "find out", "grow up", "hurry up", "shut up",
    "for example", "at least", "at first", "at last", "in fact", "of course",
    "right now", "each other", "every day", "all day", "no problem", "thank you",
    "excuse me", "hang on", "hold on", "come on", "go ahead", "make sure",
    "a little", "a few", "too much", "so much", "how much", "how many",
    "look forward to", "make fun of", "hang out", "show up",
}

TRIVIAL_PHRASE_PATTERNS = [
    re.compile(r"^(try|want|need|have|like|love|hate|start|begin|stop|learn|know|think|say|see|hear|feel|hope|wish|decide|plan|forget|remember)\s+(to|that)$"),
    re.compile(r"^(give|win|get|receive|take|make|have)\s+(a|an|the)\s+\w+$"),
    re.compile(r"^(come|go|get|walk|run|drive|move)\s+(to|into|from)\s+(the\s+)?(town|city|home|school|work|house|room|store|shop)$"),
    re.compile(r"^\d+[\w\-]*$"),  # Pure numbers or number-led codes like '4000'
]


def normalize_key(term: str) -> str:
    """Normalize a term for matching: strip parentheticals like '(someone)' and extra spaces."""
    s = re.sub(r"\([^)]*\)", "", term or "")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _tokenize_words(term: str) -> List[str]:
    cleaned = normalize_key(term)
    return re.findall(r"[a-z]+(?:'[a-z]+)?", cleaned)


def is_too_basic_item(
    term: str,
    category: str,
    vocab_level: str,
    known_keys: Set[str],
    custom_zipf_cutoff: float = 0.0,
) -> Tuple[bool, str]:
    """
    Returns (should_reject, reason).
    Applies strict programmatic guardrails so basic A1/A2/B1 words & trivial phrases never slip through.
    """
    raw = (term or "").strip()
    if not raw or len(raw) <= 2:
        return True, "too_short"

    norm = normalize_key(raw)
    if not norm:
        return True, "empty"

    # Reject pure numbers or symbols
    if re.fullmatch(r"[\d\W_]+", norm):
        return True, "numeric_or_symbol"

    # Reject already known words
    if norm in known_keys or raw.lower() in known_keys:
        return True, "already_known"

    cutoff = (
        float(custom_zipf_cutoff)
        if custom_zipf_cutoff and 2.8 <= float(custom_zipf_cutoff) <= 5.5
        else LEVEL_ZIPF_CUTOFF.get(vocab_level, 4.05)
    )
    words = _tokenize_words(raw)
    if not words:
        return True, "no_alpha_words"

    # Check plot items
    if category == "plot":
        if len(words) == 1 and words[0] in ALWAYS_BLOCK_WORDS:
            return True, "basic_word_as_plot"
        return False, ""

    # Single-word item (whether labeled vocab or mistakenly labeled phrase)
    if len(words) == 1:
        w = words[0]
        if w in ALWAYS_BLOCK_WORDS:
            return True, f"always_blocked:{w}"
        zf = zipf_frequency(w, "en")
        if zf >= cutoff:
            return True, f"high_freq_single:{w}({zf:.2f}>={cutoff})"
        return False, ""

    # Multi-word item
    if norm in TRIVIAL_PHRASES:
        return True, f"trivial_phrase:{norm}"

    for pat in TRIVIAL_PHRASE_PATTERNS:
        if pat.match(norm):
            return True, f"trivial_pattern:{norm}"

    # If labeled 'vocab' and multi-word (like 'talk show', 'weight gain', 'talk-show host'),
    # reject if every word is very common — unless it's a low-frequency hyphenated lexical unit like 'in-laws'
    if category == "vocab":
        if "-" in norm and zipf_frequency(norm, "en") < cutoff:
            return False, ""
        freqs = [zipf_frequency(w, "en") for w in words]
        if all(f >= (cutoff + 0.25) for f in freqs):
            return True, f"trivial_compound_vocab:{norm}"

    # If a phrase consists ONLY of top-1000 ultra-common function words (all Zipf >= 5.3)
    # and is NOT a genuine phrasal verb with a strong particle/idiom feel:
    if category == "phrase":
        freqs = [zipf_frequency(w, "en") for w in words]
        # e.g. "learn that" (5.1, 6.9), "instead of" (5.2, 7.4)
        if len(words) == 2 and words[1] in {"that", "of", "to", "a", "an", "the"} and freqs[0] >= 4.7:
            return True, f"non_idiomatic_grammar_pair:{norm}"

    return False, ""


def filter_vocab_items(
    items: Iterable[dict],
    vocab_level: str,
    known_terms: Iterable[str],
    max_plot_items: int = 2,
    custom_zipf_cutoff: float = 0.0,
) -> Tuple[List[dict], List[str]]:
    """
    Filter raw AI-generated vocab items, deduplicate, cap plot items,
    and return (kept_items, rejected_terms).
    """
    known_keys: Set[str] = set()
    for t in known_terms:
        k = normalize_key(t)
        if k:
            known_keys.add(k)
            known_keys.add(t.strip().lower())

    kept: List[dict] = []
    rejected: List[str] = []
    seen_keys: Set[str] = set()
    plot_count = 0

    for item in items:
        term = (item.get("term") or "").strip()
        cat = (item.get("category") or "phrase").strip().lower()
        if cat not in {"phrase", "vocab", "plot"}:
            cat = "phrase"
            item["category"] = cat

        norm = normalize_key(term)
        if not norm or norm in seen_keys:
            continue

        reject, _reason = is_too_basic_item(
            term, cat, vocab_level, known_keys, custom_zipf_cutoff=custom_zipf_cutoff
        )
        if reject:
            rejected.append(term)
            continue

        if cat == "plot":
            if plot_count >= max_plot_items:
                rejected.append(term)
                continue
            plot_count += 1

        seen_keys.add(norm)
        kept.append(item)

    # Re-number frequency_rank cleanly
    for idx, it in enumerate(kept, start=1):
        it["frequency_rank"] = idx

    return kept, rejected
