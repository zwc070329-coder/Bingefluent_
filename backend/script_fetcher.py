import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

import httpx
from bs4 import BeautifulSoup

# Known show title (lowercase) -> Fandom wiki subdomain(s)
FANDOM_SUBDOMAIN_MAP = {
    "south park": ["southpark"],
    "friends": ["friends"],
    "modern family": ["modernfamily"],
    "young sheldon": ["youngsheldon"],
    "the big bang theory": ["bigbangtheory"],
    "rick and morty": ["rickandmorty"],
    "brooklyn nine-nine": ["brooklyn99"],
    "the simpsons": ["simpsons"],
    "spongebob squarepants": ["spongebob"],
    "the office": ["theoffice"],
    "the good place": ["thegoodplace"],
    "stranger things": ["strangerthings"],
    "bojack horseman": ["bojackhorseman"],
    "community": ["community-sitcom"],
    "parks and recreation": ["parksandrecreation"],
    "breaking bad": ["breakingbad"],
    "better call saul": ["breakingbad"],
    "sherlock": ["bakerstreet"],
    "gravity falls": ["gravityfalls"],
    "adventure time": ["adventuretime"],
    "family guy": ["familyguy"],
    "how i met your mother": ["how-i-met-your-mother"],
    "2 broke girls": ["2brokegirls"],
    "suits": ["suits"],
    "grey's anatomy": ["greysanatomy"],
    "house": ["house"],
    "desperate housewives": ["desperatehousewives"],
    "game of thrones": ["gameofthrones"],
    "ted lasso": ["ted-lasso"],
    "the bear": ["the-bear"],
    "severance": ["severance"],
    "wednesday": ["addamsfamily"],
    "peaky blinders": ["peaky-blinders"],
    "the boys": ["the-boys"],
}

SCENE_HINT_RE = re.compile(r"^(\[.*\]|\(.*\)|Scene:|Act\s+[IVX0-9]+|Opening|Closing|Credits)", re.I)
COLON_SPEAKER_RE = re.compile(
    r"^([A-Z][A-Za-z0-9\.\'\-\s&#/]{0,34}?)\s*:\s+(.+)$"
)
NON_SPEAKER_PREFIXES = {
    "written by", "directed by", "teleplay by", "story by", "transcribed by",
    "original air date", "episode", "season", "note", "notes", "scene", "act",
    "previous", "next", "title", "opening credits", "closing credits", "end",
}


@dataclass
class ScriptLine:
    line_no: int
    speaker: str  # Character name, or "SCENE" for stage/scene directions
    text: str
    is_stage: bool = False


def _clean_text(s: str) -> str:
    return " ".join((s or "").replace("\xa0", " ").split()).strip()


def _parse_table_script(soup: BeautifulSoup) -> List[ScriptLine]:
    """Parse 2-column script tables (e.g., South Park Fandom wiki)."""
    lines: List[ScriptLine] = []
    for table in soup.select("table"):
        rows = table.find_all("tr")
        if len(rows) < 15:
            continue
        candidate: List[ScriptLine] = []
        dialogue_rows = 0
        for tr in rows:
            cells = tr.find_all(["td", "th"])
            if len(cells) != 2:
                continue
            sp = _clean_text(cells[0].get_text(" ", strip=True)).rstrip(":")
            tx = _clean_text(cells[1].get_text(" ", strip=True))
            if not tx:
                continue
            # Skip nav headers / edit links
            if sp.lower() in {"character", "speaker", "dialogue", "line"} and tx.lower() in {"dialogue", "line", "script"}:
                continue
            if len(sp) > 40:
                continue
            if not sp:
                candidate.append(ScriptLine(len(candidate) + 1, "场景", tx, is_stage=True))
            else:
                dialogue_rows += 1
                candidate.append(ScriptLine(len(candidate) + 1, sp, tx, is_stage=False))
        if dialogue_rows >= 20:
            lines.extend(candidate)
    # Re-index
    for i, ln in enumerate(lines, start=1):
        ln.line_no = i
    return lines


def _parse_colon_script(soup: BeautifulSoup) -> List[ScriptLine]:
    """Parse paragraph/<br>-based scripts with 'Speaker: dialogue' lines."""
    # Remove navboxes, toc, infoboxes, scripts, styles
    for junk in soup.select("script, style, .navbox, .toc, .infobox, .mw-editsection, aside, table.navbox"):
        junk.decompose()

    # Convert explicit <br> tags to a unique sentinel so raw HTML source newlines
    # inside <p> paragraphs (like Friends scripts) are joined with spaces instead of splitting sentences!
    BR_TOKEN = "<<<CINEVOCAB_BR>>>"
    for br in soup.find_all("br"):
        br.replace_with(BR_TOKEN)

    raw_blocks: List[str] = []
    for el in soup.find_all(["p", "li", "dd", "div"]):
        if el.name == "div" and el.find(["p", "div", "table"]):
            continue
        txt = el.get_text(" ", strip=False)
        for subline in txt.split(BR_TOKEN):
            cleaned = _clean_text(subline)
            if cleaned:
                raw_blocks.append(cleaned)

    lines: List[ScriptLine] = []
    seen_consecutive = ""
    dialogue_count = 0

    for block in raw_blocks:
        if block == seen_consecutive:
            continue
        seen_consecutive = block

        if len(block) < 3:
            continue

        # Scene / stage direction
        if (block.startswith("[") and block.endswith("]")) or (block.startswith("(") and block.endswith(")")):
            lines.append(ScriptLine(len(lines) + 1, "场景", block, is_stage=True))
            continue

        m = COLON_SPEAKER_RE.match(block)
        if m:
            sp = _clean_text(m.group(1))
            tx = _clean_text(m.group(2))
            if sp.lower() in NON_SPEAKER_PREFIXES:
                if sp.lower() == "scene":
                    lines.append(ScriptLine(len(lines) + 1, "场景", block, is_stage=True))
                continue
            # Filter out URLs or timestamps like "12:30"
            if sp.lower() in {"http", "https"} or sp.isdigit():
                continue
            if tx:
                dialogue_count += 1
                lines.append(ScriptLine(len(lines) + 1, sp, tx, is_stage=False))
                continue

    if dialogue_count < 15:
        return []

    for i, ln in enumerate(lines, start=1):
        ln.line_no = i
    return lines


def parse_script_from_html(html: str) -> List[ScriptLine]:
    soup = BeautifulSoup(html, "lxml")
    # Try table-based format first (South Park etc.)
    table_lines = _parse_table_script(soup)
    if len(table_lines) >= 25:
        return table_lines
    # Try colon-based format (Friends, Brooklyn 99, Rick & Morty, etc.)
    colon_lines = _parse_colon_script(soup)
    if len(colon_lines) >= 20:
        return colon_lines
    return []


def _fetch_friends_fangj(season: int, episode: int) -> Tuple[List[ScriptLine], str]:
    """Fetch complete verbatim Friends script with speaker labels from fangj.github.io/friends."""
    code = f"{season:02d}{episode:02d}"
    url = f"https://fangj.github.io/friends/season/{code}.html"
    try:
        with httpx.Client(timeout=12.0, follow_redirects=True, headers={"User-Agent": "CineVocab/1.0"}) as c:
            r = c.get(url)
            if r.status_code != 200 or len(r.text) < 2000:
                return [], ""
            lines = parse_script_from_html(r.text)
            if lines:
                return lines, url
    except Exception:
        pass
    return [], ""


def _fetch_fandom_page(client: httpx.Client, subdomain: str, page_title: str) -> Tuple[List[ScriptLine], str]:
    api_url = f"https://{subdomain}.fandom.com/api.php"
    try:
        r = client.get(
            api_url,
            params={"action": "parse", "page": page_title, "prop": "text", "format": "json"},
        )
        if r.status_code != 200 or not r.text.startswith("{"):
            return [], ""
        data = r.json()
        if "error" in data:
            return [], ""
        html = data.get("parse", {}).get("text", {}).get("*", "")
        if len(html) < 2500:
            return [], ""
        lines = parse_script_from_html(html)
        if lines:
            page_url = f"https://{subdomain}.fandom.com/wiki/{page_title.replace(' ', '_')}"
            return lines, page_url
    except Exception:
        pass
    return [], ""


def _fetch_from_fandom(
    show_title: str, season: int, episode: int, episode_title: str
) -> Tuple[List[ScriptLine], str]:
    key = show_title.strip().lower()
    subdomains = list(FANDOM_SUBDOMAIN_MAP.get(key, []))
    guessed = re.sub(r"[^a-z0-9]", "", key)
    if guessed and guessed not in subdomains:
        subdomains.append(guessed)
    if key.startswith("the "):
        guessed_no_the = re.sub(r"[^a-z0-9]", "", key[4:])
        if guessed_no_the and guessed_no_the not in subdomains:
            subdomains.append(guessed_no_the)

    ep_clean = (episode_title or "").strip()
    direct_candidates: List[str] = []
    if ep_clean:
        direct_candidates.extend([
            f"{ep_clean}/Script",
            f"{ep_clean}/Transcript",
            f"{ep_clean}/transcript",
            f"Transcripts/{ep_clean}",
            f"{ep_clean} (transcript)",
        ])

    with httpx.Client(
        timeout=10.0,
        follow_redirects=True,
        headers={"User-Agent": "CineVocab/1.0 (Personal English Study App)"},
    ) as client:
        for sub in subdomains[:2]:
            # 1. Try direct page titles first (fast!)
            for cand in direct_candidates:
                lines, url = _fetch_fandom_page(client, sub, cand)
                if lines:
                    return lines, url

            # 2. Search MediaWiki API on this fandom wiki
            search_queries = []
            if ep_clean:
                search_queries.append(f'"{ep_clean}" transcript OR script')
                search_queries.append(ep_clean)
            search_queries.append(f"Season {season} Episode {episode} transcript")

            tried_pages = set(direct_candidates)
            for q in search_queries[:2]:
                try:
                    sr = client.get(
                        f"https://{sub}.fandom.com/api.php",
                        params={
                            "action": "query",
                            "list": "search",
                            "srsearch": q,
                            "srlimit": 6,
                            "format": "json",
                        },
                    )
                    if sr.status_code != 200 or not sr.text.startswith("{"):
                        continue
                    hits = sr.json().get("query", {}).get("search", [])
                except Exception:
                    continue

                # Prioritize pages with Script or Transcript in title
                hits.sort(
                    key=lambda h: (
                        "script" in h.get("title", "").lower()
                        or "transcript" in h.get("title", "").lower()
                    ),
                    reverse=True,
                )
                for h in hits:
                    title = h.get("title", "")
                    if not title or title in tried_pages:
                        continue
                    tl = title.lower()
                    if "script" not in tl and "transcript" not in tl:
                        continue
                    # Ensure episode title matches at least partially if we know it
                    if ep_clean and ep_clean.lower() not in tl:
                        # Check word overlap
                        ep_words = {w for w in re.findall(r"[a-z0-9]+", ep_clean.lower()) if len(w) > 2}
                        title_words = set(re.findall(r"[a-z0-9]+", tl))
                        if ep_words and not (ep_words & title_words):
                            continue
                    tried_pages.add(title)
                    lines, url = _fetch_fandom_page(client, sub, title)
                    if lines:
                        return lines, url

    return [], ""


def fetch_full_episode_script(
    show_title: str,
    season: int,
    episode: int,
    episode_title: str = "",
) -> Tuple[List[ScriptLine], str, str]:
    """
    Attempt to fetch a complete verbatim episode script with speaker labels from public archives.
    Returns (lines, source_type, source_url).
    """
    norm_show = show_title.strip().lower()

    # Special fast archive for Friends (all 10 seasons with exact speaker names)
    if norm_show == "friends":
        lines, url = _fetch_friends_fangj(season, episode)
        if lines:
            return lines, "friends_archive", url

    # Fandom MediaWiki public APIs (South Park, Brooklyn 99, Rick & Morty, Simpsons, SpongeBob, etc.)
    lines, url = _fetch_from_fandom(show_title, season, episode, episode_title)
    if lines:
        return lines, "fandom_wiki", url

    return [], "", ""


def parse_plain_or_labeled_text(raw_text: str) -> Tuple[List[ScriptLine], bool]:
    """
    Parse user-pasted text/subtitles.
    Returns (lines, already_has_speakers).
    """
    from backend.transcript import clean_subtitle_text

    cleaned = clean_subtitle_text(raw_text)
    raw_lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    if not raw_lines:
        return [], False

    parsed: List[ScriptLine] = []
    speaker_hits = 0
    for idx, line in enumerate(raw_lines, start=1):
        if (line.startswith("[") and line.endswith("]")) or (line.startswith("(") and line.endswith(")")):
            parsed.append(ScriptLine(idx, "场景", line, is_stage=True))
            continue
        m = COLON_SPEAKER_RE.match(line)
        if m and m.group(1).strip().lower() not in NON_SPEAKER_PREFIXES:
            speaker_hits += 1
            parsed.append(ScriptLine(idx, _clean_text(m.group(1)), _clean_text(m.group(2)), is_stage=False))
        else:
            parsed.append(ScriptLine(idx, "", line, is_stage=False))

    has_speakers = len(parsed) > 0 and (speaker_hits / len(parsed)) >= 0.45
    return parsed, has_speakers
