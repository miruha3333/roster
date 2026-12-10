import sqlite3
import hashlib

DB_FILE = "news.db"

def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS posted_news (
                news_hash TEXT PRIMARY KEY,
                player_name TEXT,
                category TEXT,
                post_text TEXT,
                post_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS skipped_alerts (
                news_hash TEXT PRIMARY KEY,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("PRAGMA table_info(posted_news)")
        existing_columns = {row[1] for row in cursor.fetchall()}
        if "post_text" not in existing_columns:
            cursor.execute("ALTER TABLE posted_news ADD COLUMN post_text TEXT")
        if "post_hash" not in existing_columns:
            cursor.execute("ALTER TABLE posted_news ADD COLUMN post_hash TEXT")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_posted_news_post_hash ON posted_news (post_hash)")
        conn.commit()

def generate_hash(*args) -> str:
    """Генерирует уникальный цифровой отпечаток новости"""
    if len(args) == 3:
        raw_key = f"{str(args[0]).strip().lower()}_{str(args[1]).strip().lower()}_{str(args[2]).strip()[:60].lower()}"
    else:
        raw_key = "|".join(str(x).strip().lower() for x in args)
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

def generate_post_hash(post_text: str) -> str:
    """Генерирует цифровой отпечаток готового поста для Telegram"""
    normalized = "\n".join(line.strip() for line in post_text.strip().lower().splitlines())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

def is_already_published(news_hash: str) -> bool:
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM posted_news WHERE news_hash = ?", (news_hash,))
        return cursor.fetchone() is not None

def is_post_already_published(post_text: str, hours_window: int = 168) -> bool:
    """
    Проверяет, публиковался ли такой готовый пост за последние hours_window часов.
    Для вратарей и звеньев — 18 часов (1 игровой день), для травм и контрактов — 168 часов (7 дней).
    """
    if not post_text:
        return False
    post_hash = generate_post_hash(post_text)
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT 1 FROM posted_news
            WHERE (post_hash = ? OR post_text = ?)
              AND created_at >= datetime('now', ?)
            """,
            (post_hash, post_text, f"-{hours_window} hours")
        )
        return cursor.fetchone() is not None

def mark_as_published(news_hash: str, player: str, category: str, post_text: str = ""):
    post_hash = generate_post_hash(post_text) if post_text else None
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR IGNORE INTO posted_news (news_hash, player_name, category, post_text, post_hash) VALUES (?, ?, ?, ?, ?)",
            (news_hash, player, category, post_text, post_hash)
        )
        conn.commit()

def is_skip_alerted(news_hash: str) -> bool:
    """Проверяет, отправлялось ли уже админу уведомление об этом пропуске"""
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM skipped_alerts WHERE news_hash = ?", (news_hash,))
        return cursor.fetchone() is not None

def mark_skip_alerted(news_hash: str):
    """Запоминает, что админ уже оповещён о пропущенной новости"""
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO skipped_alerts (news_hash) VALUES (?)", (news_hash,))
        conn.commit()
