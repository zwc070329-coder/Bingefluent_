import json
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from backend.config import DB_FILE


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r["name"] for r in rows}


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT UNIQUE,
            password_hash TEXT NOT NULL DEFAULT '',
            oauth_provider TEXT DEFAULT '',
            oauth_sub TEXT DEFAULT '',
            display_name TEXT NOT NULL DEFAULT '',
            settings_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            show_query TEXT NOT NULL,
            show_title TEXT NOT NULL,
            season INTEGER NOT NULL DEFAULT 1,
            episode INTEGER NOT NULL DEFAULT 1,
            episode_title TEXT DEFAULT '',
            source_type TEXT DEFAULT 'transcript',
            source_url TEXT DEFAULT '',
            summary_zh TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vocab_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            episode_id INTEGER NOT NULL,
            term TEXT NOT NULL,
            term_key TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'phrase',
            phonetic TEXT DEFAULT '',
            pronunciation_tip TEXT DEFAULT '',
            meaning_zh TEXT NOT NULL,
            nuance_note TEXT DEFAULT '',
            safe_example TEXT DEFAULT '',
            safe_example_zh TEXT DEFAULT '',
            original_line TEXT DEFAULT '',
            original_line_zh TEXT DEFAULT '',
            difficulty TEXT DEFAULT 'B2',
            frequency_rank INTEGER DEFAULT 5,
            status TEXT NOT NULL DEFAULT 'learning',
            next_review_at TEXT,
            interval_days INTEGER NOT NULL DEFAULT 0,
            ease_factor REAL NOT NULL DEFAULT 2.5,
            review_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (episode_id) REFERENCES episodes(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_vocab_episode ON vocab_items(episode_id);
        CREATE INDEX IF NOT EXISTS idx_vocab_term_key ON vocab_items(term_key);
        CREATE INDEX IF NOT EXISTS idx_vocab_status ON vocab_items(status);

        CREATE TABLE IF NOT EXISTS known_words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            term_key TEXT NOT NULL,
            display_term TEXT NOT NULL,
            added_at TEXT NOT NULL,
            UNIQUE(user_id, term_key)
        );

        CREATE TABLE IF NOT EXISTS script_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            episode_id INTEGER NOT NULL,
            line_no INTEGER NOT NULL,
            speaker TEXT NOT NULL DEFAULT '',
            text_en TEXT NOT NULL,
            text_zh TEXT DEFAULT '',
            is_stage INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (episode_id) REFERENCES episodes(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_script_episode ON script_lines(episode_id, line_no);
        """
    )

    # Lightweight migrations for existing local SQLite databases
    ep_cols = _table_columns(conn, "episodes")
    if "user_id" not in ep_cols:
        conn.execute("ALTER TABLE episodes ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

    kw_cols = _table_columns(conn, "known_words")
    if "user_id" not in kw_cols:
        # Rebuild known_words with composite UNIQUE(user_id, term_key) preserving all existing rows as user_id=0
        conn.executescript(
            """
            CREATE TABLE known_words_v2 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 0,
                term_key TEXT NOT NULL,
                display_term TEXT NOT NULL,
                added_at TEXT NOT NULL,
                UNIQUE(user_id, term_key)
            );
            INSERT OR IGNORE INTO known_words_v2 (id, user_id, term_key, display_term, added_at)
                SELECT id, 0, term_key, display_term, added_at FROM known_words;
            DROP TABLE known_words;
            ALTER TABLE known_words_v2 RENAME TO known_words;
            """
        )

    conn.execute("CREATE INDEX IF NOT EXISTS idx_episodes_user ON episodes(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_known_user ON known_words(user_id)")
    conn.commit()
    conn.close()
    seed_demo_episode_if_empty(user_id=0)


def normalize_term(term: str) -> str:
    return " ".join(term.strip().lower().split())


# ---------- Users & Multi-User Settings ----------
def create_user(
    username: str,
    password_hash: str,
    email: Optional[str] = None,
    display_name: str = "",
    oauth_provider: str = "",
    oauth_sub: str = "",
) -> Dict[str, Any]:
    uname = username.strip().lower()
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    cur = conn.cursor()

    existing_count = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    cur.execute(
        """
        INSERT INTO users (username, email, password_hash, oauth_provider, oauth_sub, display_name, settings_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, '{}', ?)
        """,
        (
            uname,
            email.strip().lower() if email and email.strip() else None,
            password_hash,
            oauth_provider,
            oauth_sub,
            display_name.strip() or username.strip(),
            now,
        ),
    )
    user_id = cur.lastrowid

    # If this is the very first user created on an existing local database,
    # seamlessly claim all existing local (user_id=0) episodes & known words!
    if existing_count == 0:
        cur.execute("UPDATE episodes SET user_id = ? WHERE user_id = 0", (user_id,))
        cur.execute("UPDATE OR IGNORE known_words SET user_id = ? WHERE user_id = 0", (user_id,))
    conn.commit()

    # Seed the demo episode for brand new users who have 0 episodes
    ep_cnt = cur.execute("SELECT COUNT(*) FROM episodes WHERE user_id = ?", (user_id,)).fetchone()[0]
    row = cur.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()

    if ep_cnt == 0:
        seed_demo_episode_if_empty(user_id=user_id)

    return dict(row)


def get_user_by_login(identifier: str) -> Optional[Dict[str, Any]]:
    ident = identifier.strip().lower()
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM users WHERE username = ? OR email = ? LIMIT 1",
        (ident, ident),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_settings_dict(user_id: int) -> Dict[str, Any]:
    if user_id <= 0:
        return {}
    user = get_user_by_id(user_id)
    if not user:
        return {}
    try:
        return json.loads(user.get("settings_json") or "{}")
    except Exception:
        return {}


def save_user_settings_dict(user_id: int, settings_dict: Dict[str, Any]) -> None:
    if user_id <= 0:
        return
    conn = get_conn()
    conn.execute(
        "UPDATE users SET settings_json = ? WHERE id = ?",
        (json.dumps(settings_dict, ensure_ascii=False), user_id),
    )
    conn.commit()
    conn.close()


# ---------- Known Words ----------
def get_known_terms(user_id: int = 0) -> List[str]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT display_term FROM known_words WHERE user_id = ? ORDER BY added_at DESC",
        (user_id,),
    ).fetchall()
    conn.close()
    return [r["display_term"] for r in rows]


def get_known_word_records(user_id: int = 0) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, term_key, display_term, added_at FROM known_words WHERE user_id = ? ORDER BY added_at DESC",
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_known_word(term: str, user_id: int = 0) -> None:
    key = normalize_term(term)
    if not key:
        return
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO known_words (user_id, term_key, display_term, added_at) VALUES (?, ?, ?, ?)",
        (user_id, key, term.strip(), now),
    )
    conn.execute(
        """
        UPDATE vocab_items SET status = 'known'
        WHERE term_key = ? AND episode_id IN (SELECT id FROM episodes WHERE user_id = ?)
        """,
        (key, user_id),
    )
    conn.commit()
    conn.close()


def remove_known_word(word_id: int, user_id: int = 0) -> None:
    conn = get_conn()
    row = conn.execute(
        "SELECT term_key FROM known_words WHERE id = ? AND user_id = ?",
        (word_id, user_id),
    ).fetchone()
    if row:
        conn.execute("DELETE FROM known_words WHERE id = ? AND user_id = ?", (word_id, user_id))
        conn.execute(
            """
            UPDATE vocab_items SET status = 'learning'
            WHERE term_key = ? AND status = 'known'
              AND episode_id IN (SELECT id FROM episodes WHERE user_id = ?)
            """,
            (row["term_key"], user_id),
        )
    conn.commit()
    conn.close()


# ---------- Episodes & Vocab ----------
def create_episode(
    show_query: str,
    show_title: str,
    season: int,
    episode: int,
    episode_title: str,
    source_type: str,
    source_url: str,
    summary_zh: str,
    items: List[Dict[str, Any]],
    user_id: int = 0,
) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    cur = conn.cursor()

    known_keys = {
        r["term_key"]
        for r in cur.execute(
            "SELECT term_key FROM known_words WHERE user_id = ?", (user_id,)
        ).fetchall()
    }

    cur.execute(
        """
        INSERT INTO episodes
            (user_id, show_query, show_title, season, episode, episode_title, source_type, source_url, summary_zh, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            show_query,
            show_title,
            season,
            episode,
            episode_title,
            source_type,
            source_url,
            summary_zh,
            now,
        ),
    )
    episode_id = cur.lastrowid

    for idx, item in enumerate(items):
        term = item.get("term", "").strip()
        if not term:
            continue
        tkey = normalize_term(term)
        status = "known" if tkey in known_keys else "learning"
        next_review = (
            (datetime.now() + timedelta(days=1)).isoformat(timespec="seconds")
            if status == "learning" and item.get("category") != "plot"
            else None
        )
        cur.execute(
            """
            INSERT INTO vocab_items (
                episode_id, term, term_key, category, phonetic, pronunciation_tip,
                meaning_zh, nuance_note, safe_example, safe_example_zh,
                original_line, original_line_zh, difficulty, frequency_rank,
                status, next_review_at, interval_days, ease_factor, review_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 2.5, 0, ?)
            """,
            (
                episode_id,
                term,
                tkey,
                item.get("category", "phrase"),
                item.get("phonetic", ""),
                item.get("pronunciation_tip", ""),
                item.get("meaning_zh", ""),
                item.get("nuance_note", ""),
                item.get("safe_example", ""),
                item.get("safe_example_zh", ""),
                item.get("original_line", ""),
                item.get("original_line_zh", ""),
                item.get("difficulty", "B2"),
                item.get("frequency_rank", idx + 1),
                status,
                next_review,
                now,
            ),
        )

    conn.commit()
    conn.close()
    return episode_id


def list_episodes(user_id: int = 0) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT
            e.*,
            COUNT(v.id) AS total_items,
            SUM(CASE WHEN v.category = 'phrase' THEN 1 ELSE 0 END) AS phrase_count,
            SUM(CASE WHEN v.category = 'vocab' THEN 1 ELSE 0 END) AS vocab_count,
            SUM(CASE WHEN v.status = 'mastered' OR v.status = 'known' THEN 1 ELSE 0 END) AS mastered_count
        FROM episodes e
        LEFT JOIN vocab_items v ON v.episode_id = e.id
        WHERE e.user_id = ?
        GROUP BY e.id
        ORDER BY e.id DESC
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_episode_detail(episode_id: int, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    if user_id is not None:
        ep = conn.execute(
            "SELECT * FROM episodes WHERE id = ? AND user_id = ?", (episode_id, user_id)
        ).fetchone()
    else:
        ep = conn.execute("SELECT * FROM episodes WHERE id = ?", (episode_id,)).fetchone()
    if not ep:
        conn.close()
        return None

    owner_id = ep["user_id"]
    items = conn.execute(
        """
        SELECT * FROM vocab_items
        WHERE episode_id = ?
        ORDER BY
            CASE category WHEN 'phrase' THEN 1 WHEN 'vocab' THEN 2 ELSE 3 END,
            frequency_rank ASC,
            id ASC
        """,
        (episode_id,),
    ).fetchall()

    item_list = []
    for row in items:
        d = dict(row)
        prev = conn.execute(
            """
            SELECT e.show_title, e.season, e.episode
            FROM vocab_items v
            JOIN episodes e ON e.id = v.episode_id
            WHERE v.term_key = ? AND v.episode_id != ? AND e.user_id = ?
            ORDER BY e.id ASC
            LIMIT 1
            """,
            (d["term_key"], episode_id, owner_id),
        ).fetchone()
        if prev:
            d["seen_before"] = f"{prev['show_title']} S{prev['season']:02d}E{prev['episode']:02d}"
        else:
            d["seen_before"] = None
        item_list.append(d)

    conn.close()
    result = dict(ep)
    result["items"] = item_list
    result["script_count"] = get_script_line_count(episode_id)
    return result


def delete_episode(episode_id: int, user_id: Optional[int] = None) -> None:
    conn = get_conn()
    if user_id is not None:
        conn.execute("DELETE FROM episodes WHERE id = ? AND user_id = ?", (episode_id, user_id))
    else:
        conn.execute("DELETE FROM episodes WHERE id = ?", (episode_id,))
    conn.commit()
    conn.close()


def save_episode_script(episode_id: int, lines: List[Dict[str, Any]], source_url: str = "") -> int:
    conn = get_conn()
    conn.execute("DELETE FROM script_lines WHERE episode_id = ?", (episode_id,))
    for idx, ln in enumerate(lines, start=1):
        conn.execute(
            """
            INSERT INTO script_lines (episode_id, line_no, speaker, text_en, text_zh, is_stage)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                episode_id,
                ln.get("line_no", idx),
                ln.get("speaker", ""),
                ln.get("text_en") or ln.get("text", ""),
                ln.get("text_zh", ""),
                1 if ln.get("is_stage") else 0,
            ),
        )
    if source_url:
        conn.execute(
            "UPDATE episodes SET source_url = ? WHERE id = ?",
            (source_url, episode_id),
        )
    conn.commit()
    conn.close()
    return len(lines)


def get_episode_script(episode_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT id, episode_id, line_no, speaker, text_en, text_zh, is_stage
        FROM script_lines
        WHERE episode_id = ?
        ORDER BY line_no ASC, id ASC
        """,
        (episode_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_script_line_translation(line_id: int, text_zh: str) -> None:
    conn = get_conn()
    conn.execute(
        "UPDATE script_lines SET text_zh = ? WHERE id = ?",
        (text_zh, line_id),
    )
    conn.commit()
    conn.close()


def add_single_vocab_item(episode_id: int, item: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
    term = (item.get("term") or "").strip()
    if not term:
        raise ValueError("词条不能为空")

    tkey = normalize_term(term)
    now = datetime.now()
    now_iso = now.isoformat(timespec="seconds")
    next_review = (now + timedelta(days=1)).isoformat(timespec="seconds")

    conn = get_conn()
    existing = conn.execute(
        "SELECT * FROM vocab_items WHERE episode_id = ? AND term_key = ?",
        (episode_id, tkey),
    ).fetchone()

    if existing:
        if existing["status"] == "known":
            conn.execute(
                "UPDATE vocab_items SET status = 'learning', next_review_at = ? WHERE id = ?",
                (next_review, existing["id"]),
            )
            conn.execute(
                "DELETE FROM known_words WHERE user_id = ? AND term_key = ?",
                (user_id, tkey),
            )
            conn.commit()
        updated = conn.execute(
            "SELECT * FROM vocab_items WHERE id = ?", (existing["id"],)
        ).fetchone()
        conn.close()
        return dict(updated)

    conn.execute(
        "DELETE FROM known_words WHERE user_id = ? AND term_key = ?",
        (user_id, tkey),
    )

    max_rank = conn.execute(
        "SELECT COALESCE(MAX(frequency_rank), 0) FROM vocab_items WHERE episode_id = ?",
        (episode_id,),
    ).fetchone()[0]

    cur = conn.execute(
        """
        INSERT INTO vocab_items (
            episode_id, term, term_key, category, phonetic, pronunciation_tip,
            meaning_zh, nuance_note, safe_example, safe_example_zh,
            original_line, original_line_zh, difficulty, frequency_rank,
            status, next_review_at, interval_days, ease_factor, review_count, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'learning', ?, 0, 2.5, 0, ?)
        """,
        (
            episode_id,
            term,
            tkey,
            item.get("category") or ("phrase" if " " in term else "vocab"),
            item.get("phonetic", ""),
            item.get("pronunciation_tip", ""),
            item.get("meaning_zh", ""),
            item.get("nuance_note", ""),
            item.get("safe_example", ""),
            item.get("safe_example_zh", ""),
            item.get("original_line", ""),
            item.get("original_line_zh", ""),
            item.get("difficulty", "B2"),
            max_rank + 1,
            next_review,
            now_iso,
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM vocab_items WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)


def get_script_line_count(episode_id: int) -> int:
    conn = get_conn()
    cnt = conn.execute(
        "SELECT COUNT(*) FROM script_lines WHERE episode_id = ?", (episode_id,)
    ).fetchone()[0]
    conn.close()
    return cnt


def update_item_status(item_id: int, status: str, user_id: int = 0) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute(
        """
        SELECT v.* FROM vocab_items v
        JOIN episodes e ON e.id = v.episode_id
        WHERE v.id = ? AND e.user_id = ?
        """,
        (item_id, user_id),
    ).fetchone()
    if not row:
        conn.close()
        return None

    now = datetime.now()
    if status == "known":
        conn.execute(
            "INSERT OR IGNORE INTO known_words (user_id, term_key, display_term, added_at) VALUES (?, ?, ?, ?)",
            (user_id, row["term_key"], row["term"], now.isoformat(timespec="seconds")),
        )
        conn.execute(
            """
            UPDATE vocab_items SET status = 'known', next_review_at = NULL
            WHERE term_key = ? AND episode_id IN (SELECT id FROM episodes WHERE user_id = ?)
            """,
            (row["term_key"], user_id),
        )
    elif status == "mastered":
        next_review = (now + timedelta(days=7)).isoformat(timespec="seconds")
        conn.execute(
            "UPDATE vocab_items SET status = 'mastered', interval_days = 7, next_review_at = ? WHERE id = ?",
            (next_review, item_id),
        )
    elif status == "starred":
        next_review = now.isoformat(timespec="seconds")
        conn.execute(
            "UPDATE vocab_items SET status = 'starred', next_review_at = ? WHERE id = ?",
            (next_review, item_id),
        )
    else:
        next_review = (now + timedelta(days=1)).isoformat(timespec="seconds")
        conn.execute(
            "UPDATE vocab_items SET status = 'learning', next_review_at = ? WHERE id = ?",
            (next_review, item_id),
        )

    conn.commit()
    updated = conn.execute("SELECT * FROM vocab_items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return dict(updated) if updated else None


def review_item(item_id: int, rating: str, user_id: int = 0) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute(
        """
        SELECT v.* FROM vocab_items v
        JOIN episodes e ON e.id = v.episode_id
        WHERE v.id = ? AND e.user_id = ?
        """,
        (item_id, user_id),
    ).fetchone()
    if not row:
        conn.close()
        return None

    interval = row["interval_days"]
    ease = row["ease_factor"]
    count = row["review_count"] + 1
    now = datetime.now()

    if rating == "again":
        interval = 0
        ease = max(1.3, ease - 0.2)
        next_dt = now + timedelta(minutes=15)
        new_status = "starred"
    elif rating == "hard":
        interval = max(1, int(interval * 1.2) if interval > 0 else 1)
        ease = max(1.3, ease - 0.1)
        next_dt = now + timedelta(days=interval)
        new_status = "learning"
    elif rating == "good":
        if interval == 0:
            interval = 1
        elif interval == 1:
            interval = 3
        else:
            interval = int(round(interval * ease))
        next_dt = now + timedelta(days=interval)
        new_status = "mastered" if interval >= 7 else "learning"
    else:
        interval = max(4, int(round((interval or 2) * ease * 1.3)))
        ease = min(3.0, ease + 0.15)
        next_dt = now + timedelta(days=interval)
        new_status = "mastered"

    conn.execute(
        """
        UPDATE vocab_items
        SET status = ?, interval_days = ?, ease_factor = ?, review_count = ?, next_review_at = ?
        WHERE id = ?
        """,
        (
            new_status,
            interval,
            round(ease, 2),
            count,
            next_dt.isoformat(timespec="seconds"),
            item_id,
        ),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM vocab_items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return dict(updated) if updated else None


def get_due_reviews(user_id: int = 0, limit: int = 30) -> List[Dict[str, Any]]:
    conn = get_conn()
    now_iso = datetime.now().isoformat(timespec="seconds")
    rows = conn.execute(
        """
        SELECT v.*, e.show_title, e.season, e.episode
        FROM vocab_items v
        JOIN episodes e ON e.id = v.episode_id
        WHERE e.user_id = ?
          AND v.status IN ('learning', 'starred', 'mastered')
          AND v.category != 'plot'
          AND (v.next_review_at IS NULL OR v.next_review_at <= ?)
        ORDER BY
            CASE v.status WHEN 'starred' THEN 1 WHEN 'learning' THEN 2 ELSE 3 END,
            v.next_review_at ASC
        LIMIT ?
        """,
        (user_id, now_iso, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats(user_id: int = 0) -> Dict[str, Any]:
    conn = get_conn()
    now_iso = datetime.now().isoformat(timespec="seconds")
    episodes_count = conn.execute(
        "SELECT COUNT(*) FROM episodes WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    total_vocab = conn.execute(
        "SELECT COUNT(*) FROM vocab_items v JOIN episodes e ON e.id = v.episode_id WHERE e.user_id = ?",
        (user_id,),
    ).fetchone()[0]
    phrases_count = conn.execute(
        "SELECT COUNT(*) FROM vocab_items v JOIN episodes e ON e.id = v.episode_id WHERE e.user_id = ? AND v.category = 'phrase'",
        (user_id,),
    ).fetchone()[0]
    mastered_count = conn.execute(
        "SELECT COUNT(*) FROM vocab_items v JOIN episodes e ON e.id = v.episode_id WHERE e.user_id = ? AND v.status IN ('mastered', 'known')",
        (user_id,),
    ).fetchone()[0]
    known_vault_count = conn.execute(
        "SELECT COUNT(*) FROM known_words WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    due_count = conn.execute(
        """
        SELECT COUNT(*) FROM vocab_items v
        JOIN episodes e ON e.id = v.episode_id
        WHERE e.user_id = ?
          AND v.status IN ('learning', 'starred', 'mastered')
          AND v.category != 'plot'
          AND (v.next_review_at IS NULL OR v.next_review_at <= ?)
        """,
        (user_id, now_iso),
    ).fetchone()[0]
    conn.close()
    return {
        "episodes_count": episodes_count,
        "total_vocab": total_vocab,
        "phrases_count": phrases_count,
        "mastered_count": mastered_count,
        "known_vault_count": known_vault_count,
        "due_count": due_count,
    }


def seed_demo_episode_if_empty(user_id: int = 0) -> None:
    conn = get_conn()
    count = conn.execute(
        "SELECT COUNT(*) FROM episodes WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    conn.close()
    if count > 0:
        return

    demo_items = [
        {
            "term": "get over (someone/something)",
            "category": "phrase",
            "phonetic": "/ɡet ˈoʊvər/",
            "pronunciation_tip": "t 与 o 连读并轻微闪音，听起来像 ge-dover",
            "meaning_zh": "走出失恋/从打击中恢复过来",
            "nuance_note": "美剧情感戏超高频短语，既能指走出分手，也能指克服困难或惊讶。",
            "safe_example": "It took her almost a year to get over the breakup.",
            "safe_example_zh": "她花了差不多一年才从那段分手中走出来。",
            "original_line": "I just want to be married again. — And I just want a million dollars! You'll get over it.",
            "original_line_zh": "我只是想重新结婚。——我还想要一百万美元呢！你会挺过去的。",
            "difficulty": "B1",
            "frequency_rank": 1,
        },
        {
            "term": "hit on (someone)",
            "category": "phrase",
            "phonetic": "/hɪt ɒn/",
            "pronunciation_tip": "t 闪音连读成 hi-don，语速快时几乎听不到清晰 t 音",
            "meaning_zh": "搭讪、撩某人",
            "nuance_note": "日常口语里比 flirt 更直接，常指主动上前搭讪示好。",
            "safe_example": "Wait, was that guy at the coffee shop hitting on you?",
            "safe_example_zh": "等等，咖啡店里那个男的是在搭讪你吗？",
            "original_line": "Are you hitting on me? Because it's kinda working.",
            "original_line_zh": "你是在撩我吗？因为好像有点管用。",
            "difficulty": "B2",
            "frequency_rank": 2,
        },
        {
            "term": "fix someone up with",
            "category": "phrase",
            "phonetic": "/fɪks ... ʌp wɪð/",
            "pronunciation_tip": "fix up 连读成 fik-sup，with 弱读成 wə",
            "meaning_zh": "给某人介绍对象、牵线搭桥",
            "nuance_note": "与 set someone up with 同义，美剧里朋友撮合相亲时天天出现。",
            "safe_example": "My coworker tried to fix me up with her cousin.",
            "safe_example_zh": "我同事想把她表弟介绍给我。",
            "original_line": "She wants to fix me up with Paul the Wine Guy.",
            "original_line_zh": "她想把“红酒男”保罗介绍给我。",
            "difficulty": "B2",
            "frequency_rank": 3,
        },
        {
            "term": "cut someone off",
            "category": "phrase",
            "phonetic": "/kʌt ... ɒf/",
            "pronunciation_tip": "cut off 连读成 cu-doff；剧中指“断掉经济来源”",
            "meaning_zh": "断供（停掉生活费）/ 打断说话 / 突然插队",
            "nuance_note": "美剧经典一词多义短语，在家庭剧里常指父母停掉孩子的信用卡。",
            "safe_example": "His parents threatened to cut him off if he dropped out of college.",
            "safe_example_zh": "他父母威胁说如果他退学就停掉他的生活费。",
            "original_line": "If I cut up my credit cards, I'm basically cutting myself off from Daddy's money.",
            "original_line_zh": "如果我把信用卡剪了，就等于自己断掉了老爸的经济来源。",
            "difficulty": "B2",
            "frequency_rank": 4,
        },
        {
            "term": "freak out",
            "category": "phrase",
            "phonetic": "/friːk aʊt/",
            "pronunciation_tip": "k 与 out 连读成 free-kout，结尾 t 常常不爆破",
            "meaning_zh": "崩溃、吓坏、情绪失控",
            "nuance_note": "既可以表示“我自己快疯了”，也可以表示“把某人吓坏了（freak someone out）”。",
            "safe_example": "Don't freak out, we still have plenty of time to catch the train.",
            "safe_example_zh": "别慌，我们还有大把时间赶火车。",
            "original_line": "I just freaked out at the wedding and climbed out the bathroom window.",
            "original_line_zh": "我在婚礼上突然崩溃了，然后从洗手间窗户爬了出来。",
            "difficulty": "B1",
            "frequency_rank": 5,
        },
        {
            "term": "metaphor",
            "category": "vocab",
            "phonetic": "/ˈmetəfɔːr/",
            "pronunciation_tip": "中间 t 在美音里常轻读为 d：ME-də-for",
            "meaning_zh": "比喻、暗喻",
            "nuance_note": "美剧吐槽别人把比喻当真时经常说 It's a metaphor!",
            "safe_example": "Relax, I wasn't being literal — it was just a metaphor.",
            "safe_example_zh": "放松，我不是字面意思——那只是个比喻。",
            "original_line": "It's a metaphor, Daddy! You see, all my life everyone has always told me, 'You're a shoe!'",
            "original_line_zh": "那是个比喻，爸爸！你看，我一辈子所有人都跟我说“你就是一只鞋！”",
            "difficulty": "B2",
            "frequency_rank": 6,
        },
    ]

    create_episode(
        show_query="老友记 S01E01（内置演示示例）",
        show_title="Friends",
        season=1,
        episode=1,
        episode_title="The One Where Monica Gets a Roommate",
        source_type="demo",
        source_url="",
        summary_zh="【新用户欢迎集】可先体验“整集带说话人剧本 + 点词查短语 + 盲听闪卡”，也欢迎先去「🧪 词汇量测评」测出你的专属难度！",
        items=demo_items,
        user_id=user_id,
    )
