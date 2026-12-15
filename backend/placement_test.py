from typing import Any, Dict, List

ROUND1_BANDS: List[Dict[str, Any]] = [
    {
        "band": 1,
        "label": "基础核心（约 2,000–3,000 词）",
        "words": ["afford", "convince", "remind", "struggle"],
    },
    {
        "band": 2,
        "label": "日常进阶（约 4,000–5,500 词）",
        "words": ["hesitate", "awkward", "suspicious", "consequence"],
    },
    {
        "band": 3,
        "label": "美剧主力（约 6,000–8,000 词）",
        "words": ["sarcastic", "vulnerable", "sabotage", "exaggerate"],
    },
    {
        "band": 4,
        "label": "高阶表达（约 9,000–11,000 词）",
        "words": ["complacent", "scapegoat", "vindictive", "meticulous"],
    },
    {
        "band": 5,
        "label": "母语高阶（12,000+ 词）",
        "words": ["ubiquitous", "ephemeral", "obfuscate", "magnanimous"],
    },
]

# Adaptive single-word precision pools by preliminary tier
WORD_POOLS: Dict[str, List[Dict[str, Any]]] = {
    "low": [
        {
            "id": "l1",
            "type": "vocab",
            "term": "pretend",
            "sentence": "Stop **pretending** everything is fine.",
            "options": ["假装", "抱怨", "否认", "怀疑"],
            "answer": 0,
            "explain": "pretend = 假装、装作",
        },
        {
            "id": "l2",
            "type": "vocab",
            "term": "embarrassed",
            "sentence": "I've never been so **embarrassed** in my life.",
            "options": ["生气的", "尴尬/窘迫的", "紧张的", "孤独的"],
            "answer": 1,
            "explain": "embarrassed = 尴尬的、难堪的",
        },
        {
            "id": "l3",
            "type": "vocab",
            "term": "desperate",
            "sentence": "I'm **desperate** right now.",
            "options": ["失望的", "极度迫切/走投无路的", "精疲力尽的", "犹豫不决的"],
            "answer": 1,
            "explain": "desperate = 走投无路/极度迫切的（易与 disappointed 混淆）",
        },
        {
            "id": "l4",
            "type": "vocab",
            "term": "accuse",
            "sentence": "He **accused** me of doing it.",
            "options": ["提醒", "警告", "指控", "原谅"],
            "answer": 2,
            "explain": "accuse = 指控、指责",
        },
        {
            "id": "l5",
            "type": "vocab",
            "term": "vague",
            "sentence": "His answer was pretty **vague**.",
            "options": ["荒谬的", "含糊不清的", "客套的", "尖锐的"],
            "answer": 1,
            "explain": "vague = 含糊的、模糊不清的",
        },
    ],
    "mid": [
        {
            "id": "m1",
            "type": "vocab",
            "term": "desperate",
            "sentence": "I'm **desperate** right now.",
            "options": ["失望的", "极度迫切/走投无路的", "精疲力尽的", "犹豫不决的"],
            "answer": 1,
            "explain": "desperate = 走投无路/极度迫切的（高频易混词）",
        },
        {
            "id": "m2",
            "type": "vocab",
            "term": "vague",
            "sentence": "His explanation sounded pretty **vague**.",
            "options": ["荒谬的", "含糊不清的", "敷衍客气的", "尖锐的"],
            "answer": 1,
            "explain": "vague = 含糊不清的",
        },
        {
            "id": "m3",
            "type": "vocab",
            "term": "stubborn",
            "sentence": "You're being **stubborn** again.",
            "options": ["固执的", "敏感的", "傲慢的", "粗心的"],
            "answer": 0,
            "explain": "stubborn = 固执的、倔强的",
        },
        {
            "id": "m4",
            "type": "vocab",
            "term": "resent",
            "sentence": "I honestly **resent** him for that.",
            "options": ["羡慕", "同情", "怨恨/心怀不满", "怀疑"],
            "answer": 2,
            "explain": "resent = 怨恨、心怀不满",
        },
        {
            "id": "m5",
            "type": "vocab",
            "term": "subtle",
            "sentence": "It was a **subtle** difference.",
            "options": ["剧烈的", "微妙的/不易察觉的", "暂时的", "刻意的"],
            "answer": 1,
            "explain": "subtle = 微妙的、细微的（b 不发音）",
        },
    ],
    "high": [
        {
            "id": "h1",
            "type": "vocab",
            "term": "resent",
            "sentence": "She still **resents** how they treated her.",
            "options": ["羡慕", "怨恨/反感", "怀念", "误解"],
            "answer": 1,
            "explain": "resent = 怨恨、愤恨",
        },
        {
            "id": "h2",
            "type": "vocab",
            "term": "patronizing",
            "sentence": "Stop using that **patronizing** tone with me.",
            "options": ["敷衍的", "居高临下/盛气凌人的", "阿谀奉承的", "模棱两可的"],
            "answer": 1,
            "explain": "patronizing = 居高临下的、摆架子式的（美剧吵架超高频）",
        },
        {
            "id": "h3",
            "type": "vocab",
            "term": "alibi",
            "sentence": "His **alibi** didn't hold up under questioning.",
            "options": ["动机", "不在场证明", "借口/谎言", "证词"],
            "answer": 1,
            "explain": "alibi = 不在场证明（罪案/律政剧高频）",
        },
        {
            "id": "h4",
            "type": "vocab",
            "term": "complacent",
            "sentence": "We can't afford to get **complacent** now.",
            "options": ["焦虑不安的", "自满/安于现状的", "顺从的", "愤世嫉俗的"],
            "answer": 1,
            "explain": "complacent = 自满的、麻痹大意的",
        },
        {
            "id": "h5",
            "type": "vocab",
            "term": "vindictive",
            "sentence": "I didn't think he'd be that **vindictive**.",
            "options": ["报复心强的", "善变的", "虚伪的", "敏感脆弱的"],
            "answer": 0,
            "explain": "vindictive = 报复心重的、怀恨在心的",
        },
    ],
}

PHRASE_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "p1",
        "type": "phrase",
        "term": "wrap up",
        "sentence": "Let's **wrap up** the meeting before six.",
        "options": ["推迟", "取消", "结束/收尾", "重新安排"],
        "answer": 2,
        "explain": "wrap up = 结束、收尾（职场与美剧日常高频）",
    },
    {
        "id": "p2",
        "type": "phrase",
        "term": "bail on",
        "sentence": "I can't believe he **bailed on** us at the last second.",
        "options": ["放鸽子/临阵脱逃", "替我们买单", "出卖了秘密", "大发雷霆"],
        "answer": 0,
        "explain": "bail on (someone) = 放某人鸽子、临时爽约",
    },
    {
        "id": "p3",
        "type": "phrase",
        "term": "cut me some slack",
        "sentence": "Hey, it's my first week — **cut me some slack**!",
        "options": ["给我涨点工资", "放我一马/别这么苛刻", "给我留点面子", "帮我分担一点"],
        "answer": 1,
        "explain": "cut someone some slack = 放某人一马、通融一下",
    },
]


def get_round1_data() -> Dict[str, Any]:
    return {"bands": ROUND1_BANDS}


def _estimate_prelim_tier(known_round1: List[str]) -> tuple[str, int]:
    known_set = {w.strip().lower() for w in known_round1}
    score = 0
    weights = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
    for b in ROUND1_BANDS:
        hits = sum(1 for w in b["words"] if w.lower() in known_set)
        score += hits * weights[b["band"]]
    # Max possible score = 4*(1+2+3+4+5) = 60
    if score <= 11:
        return "low", score
    if score <= 28:
        return "mid", score
    return "high", score


def get_round2_questions(known_round1: List[str]) -> Dict[str, Any]:
    tier, r1_score = _estimate_prelim_tier(known_round1)
    vocab_qs = WORD_POOLS[tier]
    all_qs = vocab_qs + PHRASE_QUESTIONS
    # Strip answer indices when sending to frontend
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
    return {"tier": tier, "round1_score": r1_score, "questions": public_qs}


def evaluate_placement(
    known_round1: List[str],
    tier: str,
    answers: Dict[str, int],
) -> Dict[str, Any]:
    """
    Evaluate Round 1 + Round 2 and recommend exact vocab_level & focus_mode.
    answers maps question id -> chosen option index (0-3), or -1 for "不知道".
    """
    _, r1_score = _estimate_prelim_tier(known_round1)
    vocab_qs = WORD_POOLS.get(tier, WORD_POOLS["mid"])
    all_qs = vocab_qs + PHRASE_QUESTIONS

    vocab_correct = 0
    phrase_correct = 0
    review_details = []

    for q in all_qs:
        chosen = answers.get(q["id"], -1)
        is_right = chosen == q["answer"]
        if q["type"] == "vocab" and is_right:
            vocab_correct += 1
        elif q["type"] == "phrase" and is_right:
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

    # Combine Round 1 weighted score + Round 2 precision accuracy into recommended_level
    if tier == "low":
        if vocab_correct >= 4 and r1_score >= 9:
            rec_level = "5000-6000"
            est_range = "4,500 – 5,500 词（接近六级 / B1+）"
        else:
            rec_level = "2500-4000"
            est_range = "2,500 – 4,000 词（四级 / B1 基础）"
    elif tier == "mid":
        if vocab_correct <= 1:
            rec_level = "2500-4000"
            est_range = "3,000 – 4,200 词（四级进阶 / B1）"
        elif vocab_correct >= 5 and r1_score >= 22:
            rec_level = "7000-9000"
            est_range = "6,500 – 8,000 词（雅思托福 / B2+）"
        else:
            rec_level = "5000-6000"
            est_range = "5,000 – 6,500 词（六级 / B2 水平）"
    else:  # high
        if vocab_correct >= 4 and r1_score >= 42:
            rec_level = "10000+"
            est_range = "10,000+ 词（高阶 / C1–C2 水平）"
        elif vocab_correct >= 3:
            rec_level = "7000-9000"
            est_range = "7,500 – 9,500 词（中高级 / C1 水平）"
        else:
            rec_level = "5000-6000"
            est_range = "5,500 – 7,000 词（B2 水平）"

    if phrase_correct <= 1:
        rec_focus = "phrases_first"
        phrase_label = "口语短语偏弱（核心突破口）"
        diagnosis = (
            f"你的单字底子约为 {est_range}，但美剧高频动词短语和口语习语掌握度偏弱（{phrase_correct}/3）。"
            "系统将自动过滤你已熟悉的基础单字，优先为你提炼地道口语短语、俚语和连读听力提示！"
        )
    elif phrase_correct == 2:
        rec_focus = "balanced"
        phrase_label = "口语短语中等"
        diagnosis = (
            f"你的单字水平约为 {est_range}，日常美剧短语已有不错基础（{phrase_correct}/3）。"
            "系统将为你均衡提炼进阶口语表达与同级别核心生词，稳步拉高听力上限！"
        )
    else:
        rec_focus = "vocab_first" if rec_level in ("2500-4000", "5000-6000") else "balanced"
        phrase_label = "口语短语扎实！"
        diagnosis = (
            f"很棒！你的单字水平约为 {est_range}，美剧口语短语全对（3/3）！"
            "系统将直接跳过基础表达，专注为你筛选高阶俚语、精准进阶词汇和快速连读难点。"
        )

    return {
        "estimated_vocab_range": est_range,
        "recommended_level": rec_level,
        "recommended_focus": rec_focus,
        "vocab_correct": vocab_correct,
        "vocab_total": len(vocab_qs),
        "phrase_correct": phrase_correct,
        "phrase_total": len(PHRASE_QUESTIONS),
        "phrase_level_label": phrase_label,
        "diagnosis_zh": diagnosis,
        "review_details": review_details,
    }
