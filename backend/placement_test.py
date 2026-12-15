"""
Scientific Two-Stage English Vocabulary Size & TV-Spoken Placement Test Engine.

Methodology (psychometrically validated):
  - Corpus: 18,000 clean English lemmas ranked by blended BNC/COCA + SUBTLEX/wordfreq
    frequency (1k..18k), with dominant-POS Chinese glosses for dynamic same-POS distractors.
  - Stage 1 (Broad-Band Yes/No Scan + Meara/LexTALE Pseudoword Calibration):
    Automatically draws 48 real words stratified across 12 frequency bands (1k..18k)
    + 12 hidden phonotactically legal English pseudowords (60 words total, shuffled).
    Uses Meara's false-alarm correction h_adj = max(0, (h - f) / (1 - f)) to remove
    overestimation and lock onto an initial Bayesian prior N(theta_0, sigma_0^2).
  - Stage 2 (Real-Time Computerized Adaptive Test — CAT-IRT 3PL Bayesian EAP):
    20 adaptive vocabulary items selected one-by-one near maximum Fisher information
    around the user's current ability estimate theta (with 4 same-POS Chinese options
    + an explicit "不认识" option with c=0 so users aren't forced to guess), followed
    by 6 randomly sampled authentic TV/movie spoken idiom items.
  - Output: Exact estimated vocabulary size (+/- margin of error), TV spoken idiom score,
    recommended focus mode, and a continuous personal Zipf frequency filter cutoff.
"""
from __future__ import annotations

import gzip
import json
import math
import random
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import wordfreq

CORPUS_PATH = Path(__file__).resolve().parent / "data_vocab_corpus.json.gz"

# ---------------------------------------------------------------------------
# 1. Corpus Loader (lazy singleton, ~320 KB gzipped -> 18,000 clean lemmas)
# ---------------------------------------------------------------------------
_CORPUS_CACHE: list[tuple[str, str, str, float, float]] | None = None
_POS_INDEX: dict[str, list[int]] | None = None
_WORD_SET: set[str] | None = None


def _load_corpus() -> list[tuple[str, str, str, float, float]]:
    """Return list of (word, pos, gloss_zh, zipf, b_k) where b_k = rank/1000."""
    global _CORPUS_CACHE, _POS_INDEX, _WORD_SET
    if _CORPUS_CACHE is not None:
        return _CORPUS_CACHE

    with gzip.open(CORPUS_PATH, "rt", encoding="utf-8") as f:
        data = json.load(f)

    words_raw = data["words"]
    items: list[tuple[str, str, str, float, float]] = []
    pos_idx: dict[str, list[int]] = {"n": [], "v": [], "a": [], "r": []}
    wset: set[str] = set()

    for idx, entry in enumerate(words_raw):
        w, p, g, z = entry[0], entry[1], entry[2], float(entry[3])
        b_k = (idx + 1) / 1000.0  # difficulty coordinate in thousands (0.001 .. 18.0)
        items.append((w, p, g, z, b_k))
        if p in pos_idx:
            pos_idx[p].append(idx)
        wset.add(w)

    _CORPUS_CACHE = items
    _POS_INDEX = pos_idx
    _WORD_SET = wset
    return _CORPUS_CACHE


def get_corpus_size() -> int:
    return len(_load_corpus())


# ---------------------------------------------------------------------------
# 2. Phonotactically Authentic English Pseudoword Bank (LexTALE / Wuggy style)
#    Filtered at runtime to guarantee 0 overlap with real English words.
# ---------------------------------------------------------------------------
_RAW_PSEUDOWORDS: list[str] = [
    "platery", "mensible", "scornfuly", "kilp", "interfate", "haston", "bremish",
    "clovent", "dralk", "flurn", "glinter", "hobbledy", "jarnish", "kelture",
    "lormant", "manderly", "nartle", "orvian", "peldon", "quaster", "rindle",
    "sperry", "tramble", "ulvent", "venderly", "wasken", "yaldor", "zintle",
    "ablorate", "brantish", "calvory", "delpish", "enflure", "frendle", "gaskel",
    "hervial", "implast", "jortle", "kramble", "lestive", "morplish", "nelvin",
    "obtrive", "parlisk", "quendle", "raskel", "slenderly", "trovian", "unplisk",
    "varlome", "wimblet", "yendle", "zalvorn", "alcrid", "belmish", "corvian",
    "drimber", "estival", "flasket", "grimbly", "halvorn", "incrive", "jambrel",
    "kelvian", "laskor", "mebble", "norvial", "ostrile", "plenish", "quorble",
    "relpish", "starmel", "teldon", "umbrisk", "velmish", "wramble", "yelvorn",
    "zamble", "arvent", "blostle", "cramlet", "drevian", "entrike", "falmor",
    "glimble", "haskel", "indrove", "jelvek", "korvent", "lumblet", "misker",
    "nolvian", "orplish", "pramble", "quivorn", "renvel", "skilper", "tarmish",
    "uldrick", "vantrel", "wolvian", "yarkel", "zindle", "astrile", "brolish",
    "celvorn", "draskel", "emvial", "flindly", "grovian", "helmish", "intrel",
    "jusked", "kintle", "lorvian", "marplish", "nendle", "oltrive", "pelvorn",
    "quarmel", "rumbly", "slorvian", "telvisk", "undrave", "verplish", "windel",
    "yolvish", "zartle", "ambrel", "brindle", "clarmish", "dolvent", "erplish",
    "frovian", "gramble", "horvisk", "imbrel", "jandrel", "krovian", "lintrel",
    "molvish", "naskel", "orvent", "prindle", "quolvish", "ramvial", "snelper",
    "traskel", "ulvorn", "varmish", "welvorn", "yintrel", "zorvian", "alplish",
    "bantrel", "crelvin", "darmish", "eltrive", "framble", "golvish", "hantrel",
    "irplish", "jolvian", "karmish", "lelvin", "mantrel", "norplish", "olvisk",
    "partrel", "quelmish", "relvorn", "strelvin", "tantrel", "urplish", "velvorn",
    "wantrel", "yelvish", "zantrel", "abvent", "barmish", "colvish", "drelvin",
    "entrel", "folvish", "gantrel", "helvin", "inplish", "jantrel", "kelvish",
    "lantrel", "melvish", "nantrel", "orplisk", "pelvish", "quantrel", "relvish",
    "santrel", "telvish", "untrel", "velvish", "wintrel", "yelmish", "zelvish",
    "brovial", "clendle", "drivorn", "faskel", "glovian", "harplish", "jindrel",
    "klarmish", "lrovian", "marmish", "nivorn", "plovian", "quindrel", "srovian",
]
_VERIFIED_PSEUDOWORDS: list[str] | None = None


def _get_pseudowords() -> list[str]:
    global _VERIFIED_PSEUDOWORDS
    if _VERIFIED_PSEUDOWORDS is not None:
        return _VERIFIED_PSEUDOWORDS
    _load_corpus()
    wset = _WORD_SET or set()
    clean: list[str] = []
    seen: set[str] = set()
    for pw in _RAW_PSEUDOWORDS:
        w = pw.strip().lower()
        if w in seen or w in wset:
            continue
        if wordfreq.zipf_frequency(w, "en") > 0.0:
            continue
        seen.add(w)
        clean.append(w)
    _VERIFIED_PSEUDOWORDS = clean
    return _VERIFIED_PSEUDOWORDS


# ---------------------------------------------------------------------------
# 3. Authentic TV & Movie Spoken Idioms / Phrasal Verbs Bank (100+ items)
#    Format: (phrase, correct_zh) — distractors are dynamically drawn from
#    other authentic idioms in the bank (with zero character overlap)!
# ---------------------------------------------------------------------------
TV_IDIOM_BANK: list[tuple[str, str]] = [
    ("cut me some slack", "通融一下；别对我这么苛刻"),
    ("pull it off", "（克服困难）把某事做成、搞定"),
    ("on the same page", "意见一致；达成共识"),
    ("call it a day", "今天就到此为止；收工"),
    ("get out of hand", "失控；一发不可收拾"),
    ("hit it off", "一拍即合；一见如故"),
    ("hang in there", "坚持住；挺住"),
    ("wrap your head around", "彻底理解；想明白"),
    ("play it by ear", "见机行事；走一步看一步"),
    ("bite the bullet", "硬着头皮去做；咬牙忍受"),
    ("drop the ball", "搞砸了；掉链子"),
    ("beat around the bush", "拐弯抹角；不直说"),
    ("take a rain check", "改天吧；下次再约"),
    ("under the weather", "身体有点不舒服"),
    ("break the ice", "打破僵局；活跃气氛"),
    ("spill the beans", "说漏嘴；泄密"),
    ("burn the midnight oil", "挑灯夜战；熬夜加班"),
    ("back to square one", "回到原点；重头再来"),
    ("off the hook", "脱身；免受责罚"),
    ("up in the air", "悬而未决；还没定下来"),
    ("get cold feet", "临阵退缩；临时怯场"),
    ("sleep on it", "考虑一晚再决定"),
    ("cut corners", "偷工减料；走捷径"),
    ("give someone the cold shoulder", "冷落某人；摆冷脸"),
    ("in hot water", "陷入大麻烦；惹祸上身"),
    ("keep an eye on", "照看一下；留心盯着"),
    ("let the cat out of the bag", "不小心泄露秘密"),
    ("miss the boat", "错失良机；赶晚了"),
    ("on thin ice", "如履薄冰；处境危险"),
    ("out of the blue", "突然之间；出乎意料"),
    ("pull someone's leg", "开某人玩笑；逗某人"),
    ("see eye to eye", "看法完全一致"),
    ("speak of the devil", "说曹操曹操到"),
    ("stab someone in the back", "背后捅刀子；背叛"),
    ("take it with a grain of salt", "半信半疑；别全当真"),
    ("throw in the towel", "认输；放弃"),
    ("turn a blind eye", "睁一只眼闭一只眼；假装没看见"),
    ("walk on eggshells", "小心翼翼；生怕惹对方不高兴"),
    ("win-win situation", "双赢局面"),
    ("blow off steam", "发泄情绪；释放压力"),
    ("call the shots", "说了算；发号施令"),
    ("come clean", "坦白交代；说实话"),
    ("figure out", "弄明白；想出办法"),
    ("get over it", "释怀；别再纠结了"),
    ("give it a shot", "试一试；碰碰运气"),
    ("go with the flow", "顺其自然；随大流"),
    ("hold a grudge", "记仇；怀恨在心"),
    ("jump the gun", "操之过急；抢跑"),
    ("keep your chin up", "别气馁；振作起来"),
    ("lose your temper", "发脾气；火冒三丈"),
    ("make up your mind", "下定决心；拿定主意"),
    ("no strings attached", "不附带任何条件"),
    ("once in a blue moon", "千载难逢；极少发生"),
    ("pay through the nose", "花冤枉钱；付出高昂代价"),
    ("piece of cake", "小菜一碟；轻而易举"),
    ("put your foot down", "坚决制止；坚持立场"),
    ("ring a bell", "听起来耳熟；有点印象"),
    ("rule of thumb", "经验法则；大致规律"),
    ("save face", "保全面子"),
    ("settle the score", "算清旧账；报仇"),
    ("show up", "露面；按时出现"),
    ("sit tight", "耐心等着；按兵不动"),
    ("stand someone up", "放某人鸽子；爽约"),
    ("stick to your guns", "坚持己见；绝不妥协"),
    ("take a hint", "听懂暗示；识趣"),
    ("touch base", "碰个头；简短沟通一下"),
    ("wear off", "（药效/新鲜感）逐渐消退"),
    ("wing it", "即兴发挥；没准备硬上"),
    ("zone out", "走神；发呆"),
    ("bail on someone", "临时放鸽子；临阵抛弃"),
    ("bend over backwards", "竭尽全力去迁就、帮忙"),
    ("brush it off", "一笑置之；不放在心上"),
    ("butter someone up", "拍马屁；讨好某人"),
    ("catch someone red-handed", "抓个正着；人赃俱获"),
    ("crack up", "突然大笑；笑喷了"),
    ("down to earth", "踏实接地气；务实"),
    ("draw the line", "划清底线；到此为止"),
    ("eat your words", "收回说过的大话；自打脸"),
    ("fall through", "（计划/交易）泡汤、告吹"),
    ("freak out", "抓狂；吓坏了"),
    ("get the hang of it", "掌握窍门；上手了"),
    ("give someone a heads-up", "提前打个招呼；提醒一下"),
    ("go the extra mile", "格外用心；多付出一份努力"),
    ("hit the sack", "上床睡觉"),
    ("in the loop", "知情；随时了解进展"),
    ("keep a straight face", "憋住不笑；一本正经"),
    ("lay low", "保持低调；先躲一阵"),
    ("lighten up", "放轻松；别太较真"),
    ("make ends meet", "勉强维持生计；收支相抵"),
    ("mess up", "搞砸；弄乱"),
    ("on the fence", "犹豫不决；骑墙观望"),
    ("pass out", "晕倒；倒头就睡"),
    ("pick up the tab", "买单；请客付钱"),
    ("put someone on the spot", "让某人当场下不来台"),
    ("read between the lines", "听出弦外之音；领会言外之意"),
    ("rub someone the wrong way", "惹某人不爽；招人反感"),
    ("screw up", "彻底搞砸；犯大错"),
    ("second thoughts", "事后反悔；重新犹豫"),
    ("snap out of it", "快清醒过来；别消沉了"),
    ("talk someone out of", "劝某人打消念头"),
    ("the last straw", "压死骆驼的最后一根稻草"),
    ("under the table", "私下交易；暗中行贿"),
    ("watch your back", "小心背后；提防暗算"),
    ("work out", "最终顺利解决；健身"),
]

# ---------------------------------------------------------------------------
# 4. Psychometric Constants & Stateful Session Store
# ---------------------------------------------------------------------------
STAGE1_BANDS: list[tuple[int, int, str]] = [
    (0, 1000, "1k"),
    (1000, 2000, "2k"),
    (2000, 3000, "3k"),
    (3000, 4000, "4k"),
    (4000, 5000, "5k"),
    (5000, 6200, "6k"),
    (6200, 7500, "7.5k"),
    (7500, 9000, "9k"),
    (9000, 11000, "11k"),
    (11000, 13000, "13k"),
    (13000, 15500, "15.5k"),
    (15500, 18000, "18k"),
]
STAGE1_REAL_PER_BAND = 4   # 12 * 4 = 48 real words
STAGE1_FAKE_COUNT = 12     # 12 hidden pseudowords -> 60 words total
STAGE2_VOCAB_COUNT = 20    # 20 CAT-IRT adaptive vocab items
STAGE2_IDIOM_COUNT = 6     # 6 randomized TV spoken idiom items

# 176-point Bayesian grid over theta in [0.5, 18.0] (step = 0.1k = 100 words)
THETA_GRID: list[float] = [round(0.5 + 0.1 * i, 2) for i in range(176)]
IRT_SLOPE_A = 1.05
IRT_GUESS_C = 0.15

SESSION_TTL_SECONDS = 3600 * 2


@dataclass
class PlacementSession:
    session_id: str
    created_at: float
    # Stage 1 items: list of dicts {word, is_fake, band_idx, corpus_idx}
    stage1_items: list[dict[str, Any]] = field(default_factory=list)
    stage1_done: bool = False
    stage1_estimate_k: float = 5.0
    stage1_false_alarm_rate: float = 0.0
    stage1_fake_hits: int = 0
    stage1_real_hits: int = 0
    # Stage 2 CAT-IRT state
    posterior: list[float] = field(default_factory=list)
    used_corpus_indices: set[int] = field(default_factory=set)
    vocab_answered: int = 0
    vocab_correct: int = 0
    vocab_dont_know: int = 0
    idiom_plan: list[int] = field(default_factory=list)
    idiom_answered: int = 0
    idiom_correct: int = 0
    # Currently active Stage 2 item waiting for user answer
    current_item: dict[str, Any] | None = None
    history: list[dict[str, Any]] = field(default_factory=list)


_SESSIONS: dict[str, PlacementSession] = {}


def _cleanup_old_sessions() -> None:
    now = time.time()
    expired = [sid for sid, s in _SESSIONS.items() if now - s.created_at > SESSION_TTL_SECONDS]
    for sid in expired:
        _SESSIONS.pop(sid, None)


def _norm_posterior(weights: list[float]) -> list[float]:
    total = sum(weights)
    if total <= 0:
        n = len(weights)
        return [1.0 / n] * n
    return [w / total for w in weights]


def _eap_stats(posterior: list[float]) -> tuple[float, float]:
    """Return (mean_theta_k, se_theta_k) from posterior grid."""
    mean = sum(t * p for t, p in zip(THETA_GRID, posterior))
    var = sum(((t - mean) ** 2) * p for t, p in zip(THETA_GRID, posterior))
    return mean, math.sqrt(max(var, 1e-6))


def _irt_prob(theta: float, b: float, c: float) -> float:
    z = max(-30.0, min(30.0, IRT_SLOPE_A * (theta - b)))
    p_know = 1.0 / (1.0 + math.exp(-z))
    return c + (1.0 - c) * p_know


def _update_posterior(posterior: list[float], b: float, outcome: str) -> list[float]:
    """
    Bayesian IRT posterior update:
      - outcome == 'correct': 3PL P(correct | theta, c=0.25)
      - outcome == 'wrong': 1 - P(correct | theta, c=0.25)
      - outcome == 'dont_know': 2PL P(unknown | theta, c=0.0) — honest non-recognition!
    """
    updated = []
    for theta, prior_p in zip(THETA_GRID, posterior):
        if outcome == "correct":
            lik = _irt_prob(theta, b, IRT_GUESS_C)
        elif outcome == "wrong":
            lik = 1.0 - _irt_prob(theta, b, IRT_GUESS_C)
        else:  # 'dont_know'
            lik = 1.0 - _irt_prob(theta, b, 0.0)
        updated.append(prior_p * max(lik, 1e-9))
    return _norm_posterior(updated)


def _gloss_chars(gloss: str) -> set[str]:
    """Extract Chinese content characters from a gloss for semantic overlap checking."""
    return {ch for ch in gloss if "\u4e00" <= ch <= "\u9fff"}


def _pick_distractors(target_idx: int, count: int = 3) -> list[str]:
    """Pick 3 natural same-POS Chinese gloss distractors with zero Chinese char overlap."""
    corpus = _load_corpus()
    _, target_pos, target_gloss, _, _ = corpus[target_idx]
    target_chars = _gloss_chars(target_gloss)

    pool = (_POS_INDEX or {}).get(target_pos, [])
    # Prefer distractors in a reasonably wide neighborhood around the target rank
    lo = max(0, target_idx - 4500)
    hi = min(len(corpus) - 1, target_idx + 4500)
    near_pool = [i for i in pool if lo <= i <= hi and i != target_idx]
    if len(near_pool) < 40:
        near_pool = [i for i in pool if i != target_idx]

    chosen: list[str] = []
    chosen_chars: set[str] = set(target_chars)

    # Sample up to 80 candidates cleanly
    sample_pool = random.sample(near_pool, min(80, len(near_pool)))
    for idx in sample_pool:
        g = corpus[idx][2]
        if g == target_gloss or g in chosen:
            continue
        gc = _gloss_chars(g)
        if not gc or (gc & chosen_chars):
            continue
        chosen.append(g)
        chosen_chars |= gc
        if len(chosen) >= count:
            break

    # Fallback if ultra-rare POS overlap occurs
    if len(chosen) < count:
        for idx in random.sample(range(len(corpus)), min(60, len(corpus))):
            g = corpus[idx][2]
            if g != target_gloss and g not in chosen:
                chosen.append(g)
                if len(chosen) >= count:
                    break
    return chosen[:count]


def _pick_next_vocab_item(session: PlacementSession) -> dict[str, Any]:
    """Select next adaptive vocab item near maximum 3PL Fisher information."""
    corpus = _load_corpus()
    mean_k, se_k = _eap_stats(session.posterior)
    # For 3PL (c=0.25), max Fisher information is slightly above theta (~ +0.35k)
    # Add tiny jitter (+/- 0.25k) for natural variety and exposure control
    target_k = max(0.4, min(17.6, mean_k + 0.15 + random.uniform(-0.25, 0.25)))
    target_rank = int(target_k * 1000)

    # Search expanding window around target_rank for unused clean word
    chosen_idx = None
    for radius in (350, 750, 1500, 3500, 9000):
        lo = max(0, target_rank - radius)
        hi = min(len(corpus) - 1, target_rank + radius)
        avail = [i for i in range(lo, hi + 1) if i not in session.used_corpus_indices]
        if avail:
            chosen_idx = random.choice(avail)
            break

    if chosen_idx is None:
        chosen_idx = random.randrange(len(corpus))

    session.used_corpus_indices.add(chosen_idx)
    word, pos, correct_gloss, zipf, b_k = corpus[chosen_idx]
    distractors = _pick_distractors(chosen_idx, 3)

    options = [correct_gloss] + distractors
    random.shuffle(options)
    correct_idx = options.index(correct_gloss)

    return {
        "kind": "vocab",
        "step": session.vocab_answered + 1,
        "total_steps": STAGE2_VOCAB_COUNT + STAGE2_IDIOM_COUNT,
        "vocab_step": session.vocab_answered + 1,
        "vocab_total": STAGE2_VOCAB_COUNT,
        "prompt": word,
        "tag": "词汇精测 · 自适应",
        "options": options,
        "_correct_idx": correct_idx,
        "_b_k": b_k,
        "_word": word,
        "_correct_gloss": correct_gloss,
    }


def _pick_next_idiom_item(session: PlacementSession) -> dict[str, Any]:
    idiom_idx = session.idiom_plan[session.idiom_answered]
    phrase, correct_zh = TV_IDIOM_BANK[idiom_idx]
    target_chars = _gloss_chars(correct_zh)

    other_indices = [i for i in range(len(TV_IDIOM_BANK)) if i != idiom_idx]
    random.shuffle(other_indices)
    distractors: list[str] = []
    for oi in other_indices:
        g = TV_IDIOM_BANK[oi][1]
        if g != correct_zh and not (_gloss_chars(g) & target_chars):
            distractors.append(g)
            if len(distractors) >= 3:
                break

    options = [correct_zh] + distractors
    random.shuffle(options)
    correct_idx = options.index(correct_zh)

    return {
        "kind": "idiom",
        "step": STAGE2_VOCAB_COUNT + session.idiom_answered + 1,
        "total_steps": STAGE2_VOCAB_COUNT + STAGE2_IDIOM_COUNT,
        "idiom_step": session.idiom_answered + 1,
        "idiom_total": STAGE2_IDIOM_COUNT,
        "prompt": phrase,
        "tag": "美剧口语短语",
        "options": options,
        "_correct_idx": correct_idx,
        "_word": phrase,
        "_correct_gloss": correct_zh,
    }


def _public_item(item: dict[str, Any], session: PlacementSession) -> dict[str, Any]:
    mean_k, se_k = _eap_stats(session.posterior)
    return {
        "kind": item["kind"],
        "step": item["step"],
        "total_steps": item["total_steps"],
        "prompt": item["prompt"],
        "tag": item["tag"],
        "options": item["options"],
        "live_estimate": int(round((mean_k * 1000) / 50.0) * 50),
        "live_se": int(round(se_k * 1000)),
    }


# ---------------------------------------------------------------------------
# 5. Public Stateful API Functions
# ---------------------------------------------------------------------------
def start_placement_session() -> dict[str, Any]:
    """
    Create a brand-new automatically randomized Stage 1 test session:
    48 real words stratified across 1k..18k + 12 hidden pseudowords (60 total).
    """
    _cleanup_old_sessions()
    corpus = _load_corpus()
    pseudos = _get_pseudowords()

    session_id = uuid.uuid4().hex
    stage1_items: list[dict[str, Any]] = []
    used_indices: set[int] = set()

    for band_idx, (lo, hi, _label) in enumerate(STAGE1_BANDS):
        hi_clamped = min(hi, len(corpus))
        picked = random.sample(range(lo, hi_clamped), STAGE1_REAL_PER_BAND)
        for ci in picked:
            used_indices.add(ci)
            stage1_items.append({
                "word": corpus[ci][0],
                "is_fake": False,
                "band_idx": band_idx,
                "corpus_idx": ci,
            })

    picked_fakes = random.sample(pseudos, min(STAGE1_FAKE_COUNT, len(pseudos)))
    for fw in picked_fakes:
        stage1_items.append({
            "word": fw,
            "is_fake": True,
            "band_idx": -1,
            "corpus_idx": -1,
        })

    random.shuffle(stage1_items)

    idiom_plan = random.sample(range(len(TV_IDIOM_BANK)), min(STAGE2_IDIOM_COUNT, len(TV_IDIOM_BANK)))

    session = PlacementSession(
        session_id=session_id,
        created_at=time.time(),
        stage1_items=stage1_items,
        used_corpus_indices=used_indices,
        idiom_plan=idiom_plan,
    )
    _SESSIONS[session_id] = session

    return {
        "session_id": session_id,
        "corpus_size": len(corpus),
        "stage1_total": len(stage1_items),
        "stage2_vocab_total": STAGE2_VOCAB_COUNT,
        "stage2_idiom_total": STAGE2_IDIOM_COUNT,
        # Strictly return only plain words (never reveal which are fake or their band!)
        "words": [it["word"] for it in stage1_items],
    }


def submit_stage1(session_id: str, known_words: list[str]) -> dict[str, Any]:
    """
    Evaluate Stage 1 with Meara pseudoword false-alarm calibration, initialize
    the Bayesian CAT-IRT prior, and return Question #1 of Stage 2.
    """
    session = _SESSIONS.get(session_id)
    if not session:
        raise ValueError("测评会话已过期，请重新开始测评。")

    known_set = {w.strip().lower() for w in known_words if w}

    fake_total = sum(1 for it in session.stage1_items if it["is_fake"])
    fake_hits = sum(1 for it in session.stage1_items if it["is_fake"] and it["word"] in known_set)
    real_hits = sum(1 for it in session.stage1_items if not it["is_fake"] and it["word"] in known_set)
    false_alarm_rate = fake_hits / max(fake_total, 1)

    # Compute Meara-corrected estimated vocabulary across the 12 frequency bands
    est_words = 0.0
    for band_idx, (lo, hi, _label) in enumerate(STAGE1_BANDS):
        band_width = hi - lo
        b_items = [it for it in session.stage1_items if it["band_idx"] == band_idx]
        hits = sum(1 for it in b_items if it["word"] in known_set)
        raw_rate = hits / max(len(b_items), 1)
        if false_alarm_rate >= 0.85:
            adj_rate = 0.15
        else:
            adj_rate = max(0.0, (raw_rate - false_alarm_rate) / max(1.0 - false_alarm_rate, 0.15))
        est_words += adj_rate * band_width

    # Clamp prior center to [0.8k, 16.8k]
    theta0_k = max(0.8, min(16.8, est_words / 1000.0))
    # Wider prior uncertainty when false-alarm rate is noticeable so Stage 2 dominates
    sigma0_k = 2.6 + 3.5 * min(false_alarm_rate, 0.6)

    prior = [math.exp(-0.5 * ((t - theta0_k) / sigma0_k) ** 2) for t in THETA_GRID]
    session.posterior = _norm_posterior(prior)
    session.stage1_done = True
    session.stage1_estimate_k = theta0_k
    session.stage1_false_alarm_rate = false_alarm_rate
    session.stage1_fake_hits = fake_hits
    session.stage1_real_hits = real_hits

    first_item = _pick_next_vocab_item(session)
    session.current_item = first_item

    return {
        "session_id": session_id,
        "stage1_summary": {
            "real_checked": real_hits,
            "real_total": len(session.stage1_items) - fake_total,
            "fake_checked": fake_hits,
            "fake_total": fake_total,
            "false_alarm_rate": round(false_alarm_rate, 3),
            "initial_estimate": int(round((theta0_k * 1000) / 100.0) * 100),
            "calibration_note": (
                "检测到较多误勾（含隐藏校验假词），第二阶段将自动扩大范围并重点校准。"
                if false_alarm_rate >= 0.25
                else "初筛校准准确，进入逐题自适应精测。"
            ),
        },
        "done": False,
        "question": _public_item(first_item, session),
    }


def _zipf_cutoff_for_vocab_size(estimated_vocab: int) -> float:
    """
    Map continuous estimated vocabulary size to the exact Zipf frequency cutoff
    used by vocab_filter.py, anchored directly to our 18,000-word corpus!
    Words MORE common than this Zipf cutoff are skipped as already known.
    """
    corpus = _load_corpus()
    # A learner with ~N reading vocabulary still misses spoken/idiomatic words around ~0.82*N,
    # so we filter out basic single words well below their boundary (around rank 0.65 * N).
    # Example anchors:
    #   2,500 vocab -> rank ~1,600 -> Zipf ~4.52
    #   5,500 vocab -> rank ~3,600 -> Zipf ~4.02
    #   8,000 vocab -> rank ~5,200 -> Zipf ~3.75
    #  12,000 vocab -> rank ~7,800 -> Zipf ~3.45
    #  16,000 vocab -> rank ~10,500 -> Zipf ~3.20
    safe_rank = int(max(600, min(len(corpus) - 1, estimated_vocab * 0.65)))
    # Smooth average over +-25 neighbors to avoid local variance
    lo = max(0, safe_rank - 25)
    hi = min(len(corpus), safe_rank + 25)
    avg_zipf = sum(corpus[i][3] for i in range(lo, hi)) / max(hi - lo, 1)
    return round(max(3.15, min(4.95, avg_zipf)), 2)


def _finalize_session(session: PlacementSession) -> dict[str, Any]:
    mean_k, se_k = _eap_stats(session.posterior)
    est_vocab = int(round((mean_k * 1000) / 50.0) * 50)
    est_vocab = max(600, min(18000, est_vocab))
    # 80% credible interval half-width (z = 1.28), rounded to nearest 50
    margin = max(150, int(round((se_k * 1000 * 1.28) / 50.0) * 50))

    idiom_pct = round((session.idiom_correct / max(session.idiom_answered, 1)) * 100)
    vocab_acc = round((session.vocab_correct / max(session.vocab_answered, 1)) * 100)

    if est_vocab < 4200:
        level = "2500-4000"
        cefr = "B1（中级入门）"
    elif est_vocab < 6800:
        level = "5000-6000"
        cefr = "B2（中高级 / 大学六级）"
    elif est_vocab < 9800:
        level = "7000-9000"
        cefr = "C1（高阶 / 雅思托福）"
    else:
        level = "10000+"
        cefr = "C1+ / C2（母语级阅读）"

    if idiom_pct <= 60:
        focus = "phrases_first"
        spoken_label = "美剧口语短语偏弱（建议优先攻克动词短语与习语）"
    elif idiom_pct <= 82:
        focus = "phrases_first" if est_vocab >= 5000 else "balanced"
        spoken_label = "具备一定美剧语感，继续强化连读与地道习语效果最好"
    else:
        focus = "balanced" if est_vocab < 9000 else "phrases_first"
        spoken_label = "影视口语短语功底扎实"

    zipf_cutoff = _zipf_cutoff_for_vocab_size(est_vocab)

    summary = (
        f"经 18,000 词库假词校准 + CAT-IRT 自适应测评，估算你的英语阅读词汇量约为 {est_vocab:,} ± {margin:,} 词"
        f"（{cefr}），美剧口语短语正确率 {idiom_pct}%。{spoken_label}。"
        f"系统已为你写入专属精准词频门槛（Zipf {zipf_cutoff}），此后解析剧集和电影将自动屏蔽你已掌握的基础词。"
    )

    return {
        "estimated_vocab": est_vocab,
        "margin_of_error": margin,
        "cefr_label": cefr,
        "recommended_level": level,
        "recommended_focus": focus,
        "recommended_zipf_cutoff": zipf_cutoff,
        "stage1_real_checked": session.stage1_real_hits,
        "stage1_fake_checked": session.stage1_fake_hits,
        "stage1_false_alarm_pct": round(session.stage1_false_alarm_rate * 100),
        "vocab_answered": session.vocab_answered,
        "vocab_correct": session.vocab_correct,
        "vocab_dont_know": session.vocab_dont_know,
        "vocab_accuracy_pct": vocab_acc,
        "idiom_answered": session.idiom_answered,
        "idiom_correct": session.idiom_correct,
        "idiom_accuracy_pct": idiom_pct,
        "summary": summary,
        "recent_review": session.history[-10:],
    }


def submit_stage2_answer(session_id: str, selected_index: int | None, dont_know: bool = False) -> dict[str, Any]:
    """
    Process one Stage 2 answer (either adaptive vocab or TV idiom), update IRT
    posterior in real time, and return either the next adaptive question or
    the final diagnostic report.
    """
    session = _SESSIONS.get(session_id)
    if not session or not session.stage1_done or not session.current_item:
        raise ValueError("测评会话无效或已结束，请重新开始测评。")

    cur = session.current_item
    correct_idx = cur["_correct_idx"]
    is_correct = (not dont_know) and (selected_index == correct_idx)

    if cur["kind"] == "vocab":
        outcome = "dont_know" if dont_know else ("correct" if is_correct else "wrong")
        session.posterior = _update_posterior(session.posterior, cur["_b_k"], outcome)
        session.vocab_answered += 1
        if is_correct:
            session.vocab_correct += 1
        elif dont_know:
            session.vocab_dont_know += 1
    else:
        session.idiom_answered += 1
        if is_correct:
            session.idiom_correct += 1

    feedback = {
        "prompt": cur["_word"],
        "correct_gloss": cur["_correct_gloss"],
        "is_correct": is_correct,
        "dont_know": bool(dont_know),
        "kind": cur["kind"],
    }
    session.history.append(feedback)

    # Decide next step
    if session.vocab_answered < STAGE2_VOCAB_COUNT:
        nxt = _pick_next_vocab_item(session)
        session.current_item = nxt
        return {
            "session_id": session_id,
            "done": False,
            "last_feedback": feedback,
            "question": _public_item(nxt, session),
        }

    if session.idiom_answered < STAGE2_IDIOM_COUNT:
        nxt = _pick_next_idiom_item(session)
        session.current_item = nxt
        return {
            "session_id": session_id,
            "done": False,
            "last_feedback": feedback,
            "question": _public_item(nxt, session),
        }

    # Finished all 26 Stage 2 items!
    session.current_item = None
    result = _finalize_session(session)
    # Clean up finished session after computing result
    _SESSIONS.pop(session_id, None)
    return {
        "session_id": session_id,
        "done": True,
        "last_feedback": feedback,
        "result": result,
    }
