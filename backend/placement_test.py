import random
from typing import Any, Dict, List

# Large curated bank: 5 bands x 16 words = 80 single words.
# Every test randomly draws 6 words per band (30 words total in Round 1) so no two tests are identical!
ROUND1_BANK: List[Dict[str, Any]] = [
    {
        "band": 1,
        "label": "第 1 档 · 基础核心（约 2,000–3,000 词）",
        "pool": [
            "afford", "convince", "remind", "struggle",
            "pretend", "cancel", "borrow", "complain",
            "ignore", "blame", "apologize", "recover",
            "avoid", "realize", "regret", "admire",
        ],
    },
    {
        "band": 2,
        "label": "第 2 档 · 日常进阶（约 4,000–5,500 词）",
        "pool": [
            "hesitate", "awkward", "suspicious", "consequence",
            "negotiate", "embarrassed", "desperate", "accuse",
            "betray", "persuade", "jealous", "frustrated",
            "relieved", "stubborn", "interfere", "witness",
        ],
    },
    {
        "band": 3,
        "label": "第 3 档 · 影视主力（约 6,000–8,000 词）",
        "pool": [
            "sarcastic", "vulnerable", "sabotage", "exaggerate",
            "resent", "subtle", "vague", "alibi",
            "hypocrite", "manipulate", "humiliate", "obsessed",
            "spontaneous", "cynical", "paranoia", "reckless",
        ],
    },
    {
        "band": 4,
        "label": "第 4 档 · 高阶表达（约 9,000–11,500 词）",
        "pool": [
            "complacent", "scapegoat", "vindictive", "meticulous",
            "nonchalant", "patronizing", "condescending", "ambivalent",
            "remorse", "conspicuous", "plausible", "blatant",
            "unanimous", "resilient", "scrutinize", "elusive",
        ],
    },
    {
        "band": 5,
        "label": "第 5 档 · 母语高阶（12,000+ 词）",
        "pool": [
            "ubiquitous", "ephemeral", "obfuscate", "magnanimous",
            "sycophant", "insidious", "esoteric", "capricious",
            "equanimity", "fastidious", "perfunctory", "recalcitrant",
            "sanguine", "taciturn", "verisimilitude", "supercilious",
        ],
    },
]

# Large randomized Round 2 question pools by tier (each test draws 8 vocab + 4 spoken idioms = 12 questions!)
WORD_POOLS: Dict[str, List[Dict[str, Any]]] = {
    "low": [
        {"id": "l1", "type": "vocab", "term": "pretend", "sentence": "Stop **pretending** everything is fine.", "options": ["假装", "抱怨", "否认", "怀疑"], "answer": 0, "explain": "pretend = 假装、装作"},
        {"id": "l2", "type": "vocab", "term": "embarrassed", "sentence": "I've never been so **embarrassed** in my life.", "options": ["生气的", "尴尬/窘迫的", "紧张的", "孤独的"], "answer": 1, "explain": "embarrassed = 尴尬的、难堪的"},
        {"id": "l3", "type": "vocab", "term": "desperate", "sentence": "I'm **desperate** right now.", "options": ["失望的", "极度迫切/走投无路的", "精疲力尽的", "犹豫不决的"], "answer": 1, "explain": "desperate = 走投无路/极度迫切的（高频易混词）"},
        {"id": "l4", "type": "vocab", "term": "accuse", "sentence": "He **accused** me of doing it.", "options": ["提醒", "警告", "指控", "原谅"], "answer": 2, "explain": "accuse = 指控、指责"},
        {"id": "l5", "type": "vocab", "term": "vague", "sentence": "His answer was pretty **vague**.", "options": ["荒谬的", "含糊不清的", "客套的", "尖锐的"], "answer": 1, "explain": "vague = 含糊的、模糊不清的"},
        {"id": "l6", "type": "vocab", "term": "betray", "sentence": "I would never **betray** your trust.", "options": ["考验", "辜负/背叛", "质疑", "忽视"], "answer": 1, "explain": "betray = 背叛、辜负"},
        {"id": "l7", "type": "vocab", "term": "relieved", "sentence": "I'm so **relieved** to hear you're safe.", "options": ["惊讶的", "如释重负/放心的", "感动的", "困惑的"], "answer": 1, "explain": "relieved = 放心的、松了一口气的"},
        {"id": "l8", "type": "vocab", "term": "persuade", "sentence": "She somehow **persuaded** him to come along.", "options": ["强迫", "说服", "催促", "允许"], "answer": 1, "explain": "persuade = 说服、劝说"},
        {"id": "l9", "type": "vocab", "term": "hesitate", "sentence": "Don't **hesitate** to call me if anything happens.", "options": ["忘记", "害怕", "犹豫", "拒绝"], "answer": 2, "explain": "hesitate = 犹豫、踌躇"},
        {"id": "l10", "type": "vocab", "term": "suspicious", "sentence": "That whole story sounds a little **suspicious**.", "options": ["离谱的", "可疑的", "无聊的", "熟悉的"], "answer": 1, "explain": "suspicious = 可疑的、令人怀疑的"},
        {"id": "l11", "type": "vocab", "term": "consequence", "sentence": "You have to face the **consequences** of your choice.", "options": ["后果", "细节", "代价/费用", "原因"], "answer": 0, "explain": "consequence = 后果、结果"},
        {"id": "l12", "type": "vocab", "term": "negotiate", "sentence": "We don't **negotiate** with people like that.", "options": ["合作", "谈判/协商", "争吵", "妥协"], "answer": 1, "explain": "negotiate = 谈判、协商"},
    ],
    "mid": [
        {"id": "m1", "type": "vocab", "term": "desperate", "sentence": "I'm **desperate** right now.", "options": ["失望的", "极度迫切/走投无路的", "精疲力尽的", "犹豫不决的"], "answer": 1, "explain": "desperate = 走投无路/极度迫切的（易与 disappointed 混淆）"},
        {"id": "m2", "type": "vocab", "term": "vague", "sentence": "His explanation sounded pretty **vague**.", "options": ["荒谬的", "含糊不清的", "敷衍客气的", "尖锐的"], "answer": 1, "explain": "vague = 含糊不清的"},
        {"id": "m3", "type": "vocab", "term": "stubborn", "sentence": "You're being **stubborn** again.", "options": ["固执的", "敏感的", "傲慢的", "粗心的"], "answer": 0, "explain": "stubborn = 固执的、倔强的"},
        {"id": "m4", "type": "vocab", "term": "resent", "sentence": "I honestly **resent** him for that.", "options": ["羡慕", "同情", "怨恨/心怀不满", "怀疑"], "answer": 2, "explain": "resent = 怨恨、心怀不满"},
        {"id": "m5", "type": "vocab", "term": "subtle", "sentence": "It was a **subtle** difference.", "options": ["剧烈的", "微妙的/不易察觉的", "暂时的", "刻意的"], "answer": 1, "explain": "subtle = 微妙的、细微的（b 不发音）"},
        {"id": "m6", "type": "vocab", "term": "sabotage", "sentence": "Are you trying to **sabotage** this whole deal?", "options": ["加快推进", "蓄意破坏/暗中搅黄", "重新评估", "私下接手"], "answer": 1, "explain": "sabotage = 蓄意破坏、暗中捣乱"},
        {"id": "m7", "type": "vocab", "term": "sarcastic", "sentence": "Relax, I was just being **sarcastic**.", "options": ["认真的", "反讽/挖苦的", "乐观的", "敷衍的"], "answer": 1, "explain": "sarcastic = 讽刺的、说反话的"},
        {"id": "m8", "type": "vocab", "term": "hypocrite", "sentence": "Don't be such a **hypocrite**!", "options": ["胆小鬼", "伪君子/双标的人", "书呆子", "怪人"], "answer": 1, "explain": "hypocrite = 伪君子、言行不一的人"},
        {"id": "m9", "type": "vocab", "term": "manipulate", "sentence": "Stop trying to **manipulate** me.", "options": ["模仿", "操控/摆布", "说服", "打扰"], "answer": 1, "explain": "manipulate = 操控、暗中摆布"},
        {"id": "m10", "type": "vocab", "term": "reckless", "sentence": "That was a completely **reckless** move.", "options": ["鲁莽/不计后果的", "精明的", "无私的", "保守的"], "answer": 0, "explain": "reckless = 鲁莽的、轻率的"},
        {"id": "m11", "type": "vocab", "term": "humiliate", "sentence": "He **humiliated** me in front of everyone.", "options": ["表扬", "羞辱/让……出丑", "忽视", "打断"], "answer": 1, "explain": "humiliate = 羞辱、使丢脸"},
        {"id": "m12", "type": "vocab", "term": "cynical", "sentence": "You've become way too **cynical** lately.", "options": ["情绪化的", "愤世嫉俗/玩世不恭的", "固执己见的", "悲观抑郁的"], "answer": 1, "explain": "cynical = 愤世嫉俗的、冷嘲热讽的"},
        {"id": "m13", "type": "vocab", "term": "alibi", "sentence": "His **alibi** didn't hold up.", "options": ["动机", "不在场证明", "借口", "证人"], "answer": 1, "explain": "alibi = 不在场证明（影视罪案高频）"},
        {"id": "m14", "type": "vocab", "term": "spontaneous", "sentence": "Let's do something **spontaneous** tonight!", "options": ["奢华的", "即兴/说走就走的", "安静的", "冒险的"], "answer": 1, "explain": "spontaneous = 自发的、即兴的"},
    ],
    "high": [
        {"id": "h1", "type": "vocab", "term": "patronizing", "sentence": "Stop using that **patronizing** tone with me.", "options": ["敷衍的", "居高临下/盛气凌人的", "阿谀奉承的", "模棱两可的"], "answer": 1, "explain": "patronizing = 居高临下的、摆架子式的"},
        {"id": "h2", "type": "vocab", "term": "complacent", "sentence": "We can't afford to get **complacent** now.", "options": ["焦虑不安的", "自满/安于现状的", "顺从的", "愤世嫉俗的"], "answer": 1, "explain": "complacent = 自满的、麻痹大意的"},
        {"id": "h3", "type": "vocab", "term": "vindictive", "sentence": "I didn't think he'd be that **vindictive**.", "options": ["报复心强的", "善变的", "虚伪的", "敏感脆弱的"], "answer": 0, "explain": "vindictive = 报复心重的、怀恨在心的"},
        {"id": "h4", "type": "vocab", "term": "scapegoat", "sentence": "They're just looking for a **scapegoat**.", "options": ["内鬼", "替罪羊/背锅侠", "目击证人", "幕后黑手"], "answer": 1, "explain": "scapegoat = 替罪羊、背锅侠"},
        {"id": "h5", "type": "vocab", "term": "meticulous", "sentence": "The killer was **meticulous** — not a single trace left.", "options": ["残忍的", "一丝不苟/极其缜密的", "仓促的", "冷血的"], "answer": 1, "explain": "meticulous = 一丝不苟的、极为细致的"},
        {"id": "h6", "type": "vocab", "term": "nonchalant", "sentence": "He tried to look **nonchalant**, but his hands were shaking.", "options": ["若无其事/漫不经心的", "热情友好的", "严肃紧张的", "傲慢无礼的"], "answer": 0, "explain": "nonchalant = 若无其事的、淡定装没事的"},
        {"id": "h7", "type": "vocab", "term": "blatant", "sentence": "That's a **blatant** lie and you know it.", "options": ["善意的", "明目张胆/赤裸裸的", "巧妙的", "无心的"], "answer": 1, "explain": "blatant = 公然的、明目张胆的"},
        {"id": "h8", "type": "vocab", "term": "plausible", "sentence": "Actually, that sounds **plausible**.", "options": ["可笑的", "貌似合理/说得通的", "显而易见的", "不可能的"], "answer": 1, "explain": "plausible = 听起来合理的、有可信度的"},
        {"id": "h9", "type": "vocab", "term": "remorse", "sentence": "He showed zero **remorse** for what he did.", "options": ["恐惧", "悔恨/愧疚", "同情", "犹豫"], "answer": 1, "explain": "remorse = 懊悔、深深的愧疚"},
        {"id": "h10", "type": "vocab", "term": "ambivalent", "sentence": "I'm still **ambivalent** about taking that job.", "options": ["非常期待的", "矛盾/举棋不定的", "彻底拒绝的", "漠不关心的"], "answer": 1, "explain": "ambivalent = 心情矛盾的、爱恨交织的"},
        {"id": "h11", "type": "vocab", "term": "sycophant", "sentence": "He surrounds himself with **sycophants**.", "options": ["专家", "马屁精/阿谀奉承者", "保镖", "政敌"], "answer": 1, "explain": "sycophant = 马屁精、奉承者"},
        {"id": "h12", "type": "vocab", "term": "insidious", "sentence": "It's a slow, **insidious** threat.", "options": ["显而易见的", "潜移默化/阴险暗藏的", "短暂的", "微不足道的"], "answer": 1, "explain": "insidious = 暗中为害的、潜伏阴险的"},
    ],
}

# Large pool of authentic TV & Movie spoken idioms/phrasal verbs (4 randomly drawn per test!)
PHRASE_POOL: List[Dict[str, Any]] = [
    {"id": "p1", "type": "phrase", "term": "wrap up", "sentence": "Let's **wrap up** the meeting before six.", "options": ["推迟", "取消", "结束/收尾", "重新安排"], "answer": 2, "explain": "wrap up = 结束、收尾"},
    {"id": "p2", "type": "phrase", "term": "bail on", "sentence": "I can't believe he **bailed on** us at the last second.", "options": ["放鸽子/临阵脱逃", "替我们买单", "出卖了秘密", "大发雷霆"], "answer": 0, "explain": "bail on = 放鸽子、临时爽约"},
    {"id": "p3", "type": "phrase", "term": "cut me some slack", "sentence": "Hey, it's my first week — **cut me some slack**!", "options": ["给我涨点工资", "放我一马/别这么苛刻", "给我留点面子", "帮我分担一点"], "answer": 1, "explain": "cut someone some slack = 放某人一马、通融一下"},
    {"id": "p4", "type": "phrase", "term": "put up with", "sentence": "I can't **put up with** his attitude anymore.", "options": ["忍受", "配合", "理解", "联系上"], "answer": 0, "explain": "put up with = 忍受、容忍"},
    {"id": "p5", "type": "phrase", "term": "call it off", "sentence": "They **called it off** two days before the wedding.", "options": ["推迟了", "取消了（计划/婚约）", "官宣了", "吵翻了"], "answer": 1, "explain": "call it off = 喊停、取消"},
    {"id": "p6", "type": "phrase", "term": "on the same page", "sentence": "Just want to make sure we're **on the same page**.", "options": ["在同一条船上", "达成共识/思路一致", "在同一部门", "进度一样快"], "answer": 1, "explain": "on the same page = 达成共识、想法一致"},
    {"id": "p7", "type": "phrase", "term": "pull it off", "sentence": "No way — you actually **pulled it off**!", "options": ["搞砸了", "成功做成（难事）", "逃脱了", "放弃了"], "answer": 1, "explain": "pull it off = 成功办成一件很不容易的事"},
    {"id": "p8", "type": "phrase", "term": "blow it", "sentence": "This is our one shot, don't **blow it**.", "options": ["错过/搞砸", "吹牛", "太紧张", "泄密"], "answer": 0, "explain": "blow it = 搞砸、白白浪费好机会"},
    {"id": "p9", "type": "phrase", "term": "zone out", "sentence": "Sorry, what did you say? I totally **zoned out**.", "options": ["睡着了", "走神/放空了", "生气了", "迷路了"], "answer": 1, "explain": "zone out = 走神、大脑放空"},
    {"id": "p10", "type": "phrase", "term": "hit it off", "sentence": "We met last night and immediately **hit it off**.", "options": ["吵起来了", "一拍即合/特别投缘", "各奔东西", "谈妥了条件"], "answer": 1, "explain": "hit it off = 一见如故、特别聊得来"},
    {"id": "p11", "type": "phrase", "term": "freak out", "sentence": "Promise me you won't **freak out** when I tell you.", "options": ["笑场", "崩溃/吓坏/失控", "泄密", "转身离开"], "answer": 1, "explain": "freak out = 崩溃、大惊失色、情绪失控"},
    {"id": "p12", "type": "phrase", "term": "hold a grudge", "sentence": "She's not the type to **hold a grudge**.", "options": ["保守秘密", "记仇/耿耿于怀", "占便宜", "逞强"], "answer": 1, "explain": "hold a grudge = 记仇、怀恨在心"},
    {"id": "p13", "type": "phrase", "term": "take it personally", "sentence": "Hey, don't **take it personally** — it's just business.", "options": ["亲自去做", "往心里去/觉得针对自己", "太当真", "私下解决"], "answer": 1, "explain": "take it personally = 往心里去、觉得是针对自己"},
    {"id": "p14", "type": "phrase", "term": "play it by ear", "sentence": "We don't have a strict plan — let's just **play it by ear**.", "options": ["按计划执行", "见机行事/看情况随机应变", "听从安排", "先打听消息"], "answer": 1, "explain": "play it by ear = 见机行事、随机应变"},
]

# Build fast lookup maps for grading any randomly drawn question ID
_ALL_QUESTIONS_BY_ID: Dict[str, Dict[str, Any]] = {}
for _pool in WORD_POOLS.values():
    for _q in _pool:
        _ALL_QUESTIONS_BY_ID[_q["id"]] = _q
for _q in PHRASE_POOL:
    _ALL_QUESTIONS_BY_ID[_q["id"]] = _q

_WORD_TO_BAND: Dict[str, int] = {}
for _b in ROUND1_BANK:
    for _w in _b["pool"]:
        _WORD_TO_BAND[_w.lower()] = _b["band"]


def get_round1_data() -> Dict[str, Any]:
    """Randomly sample 6 words from each of the 5 bands (30 words total) every single run."""
    bands = []
    for b in ROUND1_BANK:
        sampled = random.sample(b["pool"], k=6)
        bands.append(
            {
                "band": b["band"],
                "label": b["label"],
                "words": sampled,
            }
        )
    return {"bands": bands, "total_words": 30}


def _estimate_prelim_tier(known_round1: List[str]) -> tuple[str, int]:
    known_set = {w.strip().lower() for w in known_round1}
    weights = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
    score = sum(weights.get(_WORD_TO_BAND.get(w, 0), 0) for w in known_set)
    # Max possible score for 6 words x 5 bands = 6*(1+2+3+4+5) = 90
    if score <= 18:
        return "low", score
    if score <= 45:
        return "mid", score
    return "high", score


def get_round2_questions(known_round1: List[str]) -> Dict[str, Any]:
    """Randomly sample 8 adaptive single-word questions + 4 spoken TV/movie idiom questions (12 total)."""
    tier, r1_score = _estimate_prelim_tier(known_round1)
    vocab_pool = WORD_POOLS[tier]
    vocab_qs = random.sample(vocab_pool, k=min(8, len(vocab_pool)))
    phrase_qs = random.sample(PHRASE_POOL, k=min(4, len(PHRASE_POOL)))
    all_qs = vocab_qs + phrase_qs

    public_qs = [
        {
            "id": q["id"],
            "type": q["type"],
            "term": q["term"],
            "sentence": q["sentence"],
            "options": q["options"],
        }
        for q in all_qs
    ]
    return {
        "tier": tier,
        "round1_score": r1_score,
        "question_ids": [q["id"] for q in all_qs],
        "questions": public_qs,
    }


def evaluate_placement(
    known_round1: List[str],
    tier: str,
    answers: Dict[str, int],
    question_ids: List[str] | None = None,
) -> Dict[str, Any]:
    """
    Evaluate randomized Round 1 (30 words) + Round 2 (12 questions) and recommend exact vocab_level & focus_mode.
    """
    _, r1_score = _estimate_prelim_tier(known_round1)

    if question_ids:
        graded_qs = [_ALL_QUESTIONS_BY_ID[qid] for qid in question_ids if qid in _ALL_QUESTIONS_BY_ID]
    else:
        graded_qs = [_ALL_QUESTIONS_BY_ID[qid] for qid in answers.keys() if qid in _ALL_QUESTIONS_BY_ID]
    if not graded_qs:
        graded_qs = WORD_POOLS.get(tier, WORD_POOLS["mid"])[:8] + PHRASE_POOL[:4]

    vocab_correct = 0
    vocab_total = 0
    phrase_correct = 0
    phrase_total = 0
    review_details = []

    for q in graded_qs:
        chosen = answers.get(q["id"], -1)
        is_right = chosen == q["answer"]
        if q["type"] == "vocab":
            vocab_total += 1
            if is_right:
                vocab_correct += 1
        else:
            phrase_total += 1
            if is_right:
                phrase_correct += 1
        review_details.append(
            {
                "id": q["id"],
                "type": q["type"],
                "term": q["term"],
                "chosen_index": chosen,
                "correct_index": q["answer"],
                "correct_text": q["options"][q["answer"]],
                "is_correct": is_right,
                "explain": q["explain"],
            }
        )

    vocab_acc = (vocab_correct / vocab_total) if vocab_total else 0.0
    phrase_acc = (phrase_correct / phrase_total) if phrase_total else 0.0

    # Combine Round 1 weighted score (out of 90) + Round 2 precision accuracy into recommended_level
    if tier == "low":
        if vocab_acc >= 0.75 and r1_score >= 14:
            rec_level = "5000-6000"
            est_range = "4,500 – 5,500 词（接近六级 / B1+）"
        else:
            rec_level = "2500-4000"
            est_range = "2,500 – 4,000 词（四级 / B1 基础）"
    elif tier == "mid":
        if vocab_acc <= 0.30:
            rec_level = "2500-4000"
            est_range = "3,000 – 4,200 词（四级进阶 / B1）"
        elif vocab_acc >= 0.85 and r1_score >= 34:
            rec_level = "7000-9000"
            est_range = "6,800 – 8,500 词（雅思托福 / B2+）"
        else:
            rec_level = "5000-6000"
            est_range = "5,000 – 6,500 词（六级 / B2 水平）"
    else:  # high
        if vocab_acc >= 0.80 and r1_score >= 64:
            rec_level = "10000+"
            est_range = "10,000+ 词（高阶 / C1–C2 水平）"
        elif vocab_acc >= 0.55:
            rec_level = "7000-9000"
            est_range = "7,500 – 9,500 词（中高级 / C1 水平）"
        else:
            rec_level = "5000-6000"
            est_range = "5,500 – 7,000 词（B2 水平）"

    if phrase_acc <= 0.40:
        rec_focus = "phrases_first"
        phrase_label = "口语短语偏弱（核心突破口）"
        diagnosis = (
            f"你的单字底子约为 {est_range}，但影视高频动词短语和口语习语答对 {phrase_correct}/{phrase_total} 题。"
            "系统将自动过滤你已熟悉的基础单字，优先为你提炼地道口语短语、俚语和连读听力提示！"
        )
    elif phrase_acc < 0.80:
        rec_focus = "balanced"
        phrase_label = "口语短语中等"
        diagnosis = (
            f"你的单字水平约为 {est_range}，日常影视短语答对 {phrase_correct}/{phrase_total} 题，已有不错基础。"
            "系统将为你均衡提炼进阶口语表达与同级别核心生词，稳步拉高听力上限！"
        )
    else:
        rec_focus = "vocab_first" if rec_level in ("2500-4000", "5000-6000") else "balanced"
        phrase_label = "口语短语非常扎实！"
        diagnosis = (
            f"很棒！你的单字水平约为 {est_range}，影视口语短语答对 {phrase_correct}/{phrase_total} 题！"
            "系统将直接跳过基础表达，专注为你筛选高阶俚语、精准进阶词汇和快速连读难点。"
        )

    return {
        "estimated_vocab_range": est_range,
        "recommended_level": rec_level,
        "recommended_focus": rec_focus,
        "vocab_correct": vocab_correct,
        "vocab_total": vocab_total,
        "phrase_correct": phrase_correct,
        "phrase_total": phrase_total,
        "phrase_level_label": phrase_label,
        "diagnosis_zh": diagnosis,
        "review_details": review_details,
    }
