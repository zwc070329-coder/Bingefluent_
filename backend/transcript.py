import re
from typing import Optional

import httpx

COMMON_SHOW_MAP = {
    "老友记": "Friends",
    "六人行": "Friends",
    "摩登家庭": "Modern Family",
    "小谢尔顿": "Young Sheldon",
    "生活大爆炸": "The Big Bang Theory",
    "绝命毒师": "Breaking Bad",
    "风骚律师": "Better Call Saul",
    "神探夏洛克": "Sherlock",
    "破产姐妹": "2 Broke Girls",
    "办公室": "The Office",
    "美版办公室": "The Office",
    "怪奇物语": "Stranger Things",
    "权力的游戏": "Game of Thrones",
    "黑镜": "Black Mirror",
    "纸牌屋": "House of Cards",
    "绝望主妇": "Desperate Housewives",
    "老爸老妈的浪漫史": "How I Met Your Mother",
    "神烦警探": "Brooklyn Nine-Nine",
    "硅谷": "Silicon Valley",
    "熊家餐馆": "The Bear",
    "白莲花度假村": "The White Lotus",
    "继承之战": "Succession",
    "足球教练": "Ted Lasso",
    "豪斯医生": "House",
    "实习医生格蕾": "Grey's Anatomy",
    "良医": "The Good Doctor",
    "越狱": "Prison Break",
    "迷失": "Lost",
    "行尸走肉": "The Walking Dead",
    "黑袍纠察队": "The Boys",
    "瑞克和莫蒂": "Rick and Morty",
    "马男波杰克": "BoJack Horseman",
    "辛普森一家": "The Simpsons",
    "唐顿庄园": "Downton Abbey",
    "王冠": "The Crown",
    "浴血黑帮": "Peaky Blinders",
    "星期三": "Wednesday",
    "后翼弃兵": "The Queen's Gambit",
    "人生切割术": "Severance",
    "最后生还者": "The Last of Us",
    "辐射": "Fallout",
    "三体": "3 Body Problem",
    "无耻之徒": "Shameless",
    "傲骨贤妻": "The Good Wife",
    "金装律师": "Suits",
    "绯闻女孩": "Gossip Girl",
    "吸血鬼日记": "The Vampire Diaries",
    "邪恶力量": "Supernatural",
    "犯罪心理": "Criminal Minds",
    "疑犯追踪": "Person of Interest",
    "西部世界": "Westworld",
    "曼达洛人": "The Mandalorian",
    "鱿鱼游戏": "Squid Game",
    "艾米丽在巴黎": "Emily in Paris",
    "布里奇顿": "Bridgerton",
    "伦敦生活": "Fleabag",
    "性爱自修室": "Sex Education",
    "善地": "The Good Place",
    "公园与游憩": "Parks and Recreation",
    "废柴联盟": "Community",
    "发展受阻": "Arrested Development",
    "亿万": "Billions",
    "黄石": "Yellowstone",
    "真探": "True Detective",
    "冰血暴": "Fargo",
    "大西洋帝国": "Boardwalk Empire",
    "黑道家族": "The Sopranos",
    "火线": "The Wire",
    "广告狂人": "Mad Men",
    "毒枭": "Narcos",
    "黑钱胜地": "Ozark",
    "致命女人": "Why Women Kill",
    "大小谎言": "Big Little Lies",
    "使女的故事": "The Handmaid's Tale",
    "苍穹浩瀚": "The Expanse",
    "万物生灵": "All Creatures Great and Small",
    "黑名单": "The Blacklist",
    "识骨寻踪": "Bones",
    "灵书妙探": "Castle",
    "妙警贼探": "White Collar",
    "超感神探": "The Mentalist",
}

COMMON_MOVIE_MAP = {
    "盗梦空间": "Inception",
    "星际穿越": "Interstellar",
    "阿甘正传": "Forrest Gump",
    "肖申克的救赎": "The Shawshank Redemption",
    "疯狂动物城": "Zootopia",
    "绿皮书": "Green Book",
    "楚门的世界": "The Truman Show",
    "泰坦尼克号": "Titanic",
    "当幸福来敲门": "The Pursuit of Happyness",
    "穿普拉达的女王": "The Devil Wears Prada",
    "实习生": "The Intern",
    "爱乐之城": "La La Land",
    "奥本海默": "Oppenheimer",
    "芭比": "Barbie",
    "沙丘": "Dune",
    "寻梦环游记": "Coco",
    "冰雪奇缘": "Frozen",
    "头脑特工队": "Inside Out",
    "玩具总动员": "Toy Story",
    "怦然心动": "Flipped",
    "傲慢与偏见": "Pride and Prejudice",
    "罗马假日": "Roman Holiday",
    "教父": "The Godfather",
    "黑暗骑士": "The Dark Knight",
    "蝙蝠侠：黑暗骑士": "The Dark Knight",
    "低俗小说": "Pulp Fiction",
    "搏击俱乐部": "Fight Club",
    "黑客帝国": "The Matrix",
    "社交网络": "The Social Network",
    "华尔街之狼": "The Wolf of Wall Street",
    "利刃出鞘": "Knives Out",
    "瞬息全宇宙": "Everything Everywhere All at Once",
    "复仇者联盟": "The Avengers",
    "钢铁侠": "Iron Man",
    "蜘蛛侠": "Spider-Man",
    "哈利波特": "Harry Potter and the Sorcerer's Stone",
    "指环王": "The Lord of the Rings: The Fellowship of the Ring",
    "阿凡达": "Avatar",
    "心灵捕手": "Good Will Hunting",
    "死亡诗社": "Dead Poets Society",
    "闻香识女人": "Scent of a Woman",
    "猫鼠游戏": "Catch Me If You Can",
    "控方证人": "Witness for the Prosecution",
    "十二怒汉": "12 Angry Men",
    "飞屋环游记": "Up",
    "机器人总动员": "WALL-E",
    "超能陆战队": "Big Hero 6",
    "功夫熊猫": "Kung Fu Panda",
    "驯龙高手": "How to Train Your Dragon",
    "布达佩斯大饭店": "The Grand Budapest Hotel",
    "寄生虫": "Parasite",
    "小丑": "Joker",
    "海边的曼彻斯特": "Manchester by the Sea",
    "波西米亚狂想曲": "Bohemian Rhapsody",
    "爆裂鼓手": "Whiplash",
    "敦刻尔克": "Dunkirk",
    "火星救援": "The Martian",
    "降临": "Arrival",
    "银翼杀手2049": "Blade Runner 2049",
}


def clean_subtitle_text(raw_text: str) -> str:
    """Strip timestamps, sequence numbers, ASS formatting tags, and HTML tags from SRT/VTT/ASS."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    if "[Events]" in text and "Dialogue:" in text:
        lines = []
        for line in text.splitlines():
            if line.startswith("Dialogue:"):
                parts = line.split(",", 9)
                if len(parts) >= 10:
                    dialogue = re.sub(r"\{[^}]*\}", "", parts[9])
                    dialogue = dialogue.replace("\\N", " ").replace("\\n", " ").strip()
                    if dialogue:
                        lines.append(dialogue)
        text = "\n".join(lines)
    else:
        text = re.sub(r"^WEBVTT.*?\n\n", "", text, flags=re.DOTALL)
        text = re.sub(
            r"\d{1,2}:\d{2}:\d{2}[.,]\d{3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[.,]\d{3}.*",
            "",
            text,
        )
        text = re.sub(r"(?m)^\s*\d+\s*$", "", text)
        text = re.sub(r"<[^>]+>", "", text)

    cleaned = []
    prev = ""
    for line in text.splitlines():
        s = " ".join(line.strip().split())
        if not s or s == prev:
            continue
        cleaned.append(s)
        prev = s

    return "\n".join(cleaned)


def strip_html(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html or "").split())


def lookup_tvmaze_metadata(
    english_title: str, season: int, episode: int
) -> tuple[str, str, str]:
    """
    Use free public TVMaze API to get canonical English show name, episode title, and episode plot summary.
    Returns (canonical_show_title, episode_title, episode_summary).
    """
    try:
        with httpx.Client(timeout=8.0, follow_redirects=True) as client:
            resp = client.get(
                "https://api.tvmaze.com/singlesearch/shows",
                params={"q": english_title},
            )
            if resp.status_code != 200:
                return english_title, "", ""
            show = resp.json()
            canonical = show.get("name") or english_title
            show_id = show.get("id")
            if show_id:
                ep_resp = client.get(
                    f"https://api.tvmaze.com/shows/{show_id}/episodebynumber",
                    params={"season": season, "number": episode},
                )
                if ep_resp.status_code == 200:
                    ep_data = ep_resp.json()
                    ep_title = ep_data.get("name") or ""
                    ep_summary = strip_html(ep_data.get("summary") or "")
                    return canonical, ep_title, ep_summary
            return canonical, "", ""
    except Exception:
        return english_title, "", ""


def quick_translate_show_name(query: str, media_type: str = "tv") -> Optional[str]:
    q = query.strip()
    cleaned = re.sub(r"[《》「」\"'·\s]+", "", q)
    if media_type == "movie":
        if q in COMMON_MOVIE_MAP:
            return COMMON_MOVIE_MAP[q]
        if cleaned in COMMON_MOVIE_MAP:
            return COMMON_MOVIE_MAP[cleaned]
    if q in COMMON_SHOW_MAP:
        return COMMON_SHOW_MAP[q]
    if cleaned in COMMON_SHOW_MAP:
        return COMMON_SHOW_MAP[cleaned]
    if q in COMMON_MOVIE_MAP:
        return COMMON_MOVIE_MAP[q]
    if cleaned in COMMON_MOVIE_MAP:
        return COMMON_MOVIE_MAP[cleaned]
    return None


def is_mostly_ascii(text: str) -> bool:
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    return len(text) > 0 and (ascii_chars / len(text)) > 0.75
