import sqlite3
import os
import json
from datetime import datetime
from config import DB_PATH


def get_db():
    """Get database connection."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database tables."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            is_banned INTEGER DEFAULT 0,
            is_admin INTEGER DEFAULT 0,
            joined_at TEXT DEFAULT CURRENT_TIMESTAMP,
            last_active TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS cookies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            session_id TEXT UNIQUE,
            username_ig TEXT,
            status TEXT DEFAULT 'unchecked',
            last_checked TEXT,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS proxies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            proxy_url TEXT UNIQUE,
            proxy_type TEXT DEFAULT 'http',
            is_active INTEGER DEFAULT 1,
            fail_count INTEGER DEFAULT 0,
            last_used TEXT,
            last_checked TEXT,
            response_time REAL,
            added_by INTEGER,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS check_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            cookie_id INTEGER,
            proxy_id INTEGER,
            status TEXT,
            result TEXT,
            checked_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)

    conn.commit()
    conn.close()


# ========== USER OPERATIONS ==========

def add_user(user_id, username=None, first_name=None):
    conn = get_db()
    conn.execute(
        "INSERT OR IGNORE INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
        (user_id, username, first_name)
    )
    conn.execute(
        "UPDATE users SET last_active = ?, username = ?, first_name = ? WHERE user_id = ?",
        (datetime.now().isoformat(), username, first_name, user_id)
    )
    conn.commit()
    conn.close()


def get_user(user_id):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return user


def ban_user(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


def unban_user(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET is_banned = 0 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


def is_banned(user_id):
    user = get_user(user_id)
    return user and user["is_banned"] == 1


def get_all_users():
    conn = get_db()
    users = conn.execute("SELECT * FROM users ORDER BY last_active DESC").fetchall()
    conn.close()
    return users


def get_user_count():
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    conn.close()
    return count


# ========== COOKIE OPERATIONS ==========

def add_cookie(user_id, session_id, username_ig=None, status="unchecked"):
    conn = get_db()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO cookies (user_id, session_id, username_ig, status, added_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, session_id, username_ig, status, datetime.now().isoformat())
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()


def get_cookies_by_user(user_id):
    conn = get_db()
    cookies = conn.execute("SELECT * FROM cookies WHERE user_id = ? ORDER BY added_at DESC", (user_id,)).fetchall()
    conn.close()
    return cookies


def get_all_cookies():
    conn = get_db()
    cookies = conn.execute("SELECT * FROM cookies ORDER BY added_at DESC").fetchall()
    conn.close()
    return cookies


def update_cookie_status(cookie_id, status, username_ig=None):
    conn = get_db()
    if username_ig:
        conn.execute(
            "UPDATE cookies SET status = ?, username_ig = ?, last_checked = ? WHERE id = ?",
            (status, username_ig, datetime.now().isoformat(), cookie_id)
        )
    else:
        conn.execute(
            "UPDATE cookies SET status = ?, last_checked = ? WHERE id = ?",
            (status, datetime.now().isoformat(), cookie_id)
        )
    conn.commit()
    conn.close()


def get_cookie_stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM cookies").fetchone()[0]
    valid = conn.execute("SELECT COUNT(*) FROM cookies WHERE status = 'valid'").fetchone()[0]
    invalid = conn.execute("SELECT COUNT(*) FROM cookies WHERE status = 'invalid'").fetchone()[0]
    unchecked = conn.execute("SELECT COUNT(*) FROM cookies WHERE status = 'unchecked'").fetchone()[0]
    conn.close()
    return {"total": total, "valid": valid, "invalid": invalid, "unchecked": unchecked}


# ========== PROXY OPERATIONS ==========

def add_proxy(proxy_url, proxy_type="http", added_by=None):
    conn = get_db()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO proxies (proxy_url, proxy_type, added_by) VALUES (?, ?, ?)",
            (proxy_url, proxy_type, added_by)
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()


def get_active_proxies():
    conn = get_db()
    proxies = conn.execute(
        "SELECT * FROM proxies WHERE is_active = 1 ORDER BY fail_count ASC, last_used ASC"
    ).fetchall()
    conn.close()
    return proxies


def get_all_proxies():
    conn = get_db()
    proxies = conn.execute("SELECT * FROM proxies ORDER BY added_at DESC").fetchall()
    conn.close()
    return proxies


def update_proxy_usage(proxy_id, success=True):
    conn = get_db()
    if success:
        conn.execute(
            "UPDATE proxies SET last_used = ?, fail_count = 0 WHERE id = ?",
            (datetime.now().isoformat(), proxy_id)
        )
    else:
        conn.execute(
            "UPDATE proxies SET fail_count = fail_count + 1, last_used = ? WHERE id = ?",
            (datetime.now().isoformat(), proxy_id)
        )
        # Disable proxy if too many failures
        conn.execute(
            "UPDATE proxies SET is_active = 0 WHERE id = ? AND fail_count >= ?",
            (proxy_id, 5)
        )
    conn.commit()
    conn.close()


def remove_proxy(proxy_id):
    conn = get_db()
    conn.execute("DELETE FROM proxies WHERE id = ?", (proxy_id,))
    conn.commit()
    conn.close()


def toggle_proxy(proxy_id):
    conn = get_db()
    conn.execute("UPDATE proxies SET is_active = NOT is_active WHERE id = ?", (proxy_id,))
    conn.commit()
    conn.close()


def get_proxy_stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM proxies").fetchone()[0]
    active = conn.execute("SELECT COUNT(*) FROM proxies WHERE is_active = 1").fetchone()[0]
    dead = conn.execute("SELECT COUNT(*) FROM proxies WHERE is_active = 0").fetchone()[0]
    conn.close()
    return {"total": total, "active": active, "dead": dead}


# ========== LOG OPERATIONS ==========

def add_log(user_id, cookie_id, proxy_id, status, result=""):
    conn = get_db()
    conn.execute(
        "INSERT INTO check_logs (user_id, cookie_id, proxy_id, status, result) VALUES (?, ?, ?, ?, ?)",
        (user_id, cookie_id, proxy_id, status, result)
    )
    conn.commit()
    conn.close()


def get_recent_logs(limit=50):
    conn = get_db()
    logs = conn.execute(
        "SELECT * FROM check_logs ORDER BY checked_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return logs
