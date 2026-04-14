"""
database.py
-----------
Handles all SQLite operations for the drowsiness detection system.
Creates the database/table on first run, provides insert and query helpers.
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "logs.db")


def get_connection():
    """Return a new SQLite connection with row_factory for dict-like rows."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    Create the events table if it does not already exist.
    Called once at application startup.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT    NOT NULL,
            status      TEXT    NOT NULL,   -- 'focused' | 'drowsy' | 'inattentive'
            ear_value   REAL,               -- Eye Aspect Ratio at time of log
            attention_score INTEGER         -- 0-100 score
        )
    """)
    conn.commit()
    conn.close()


def log_event(status: str, ear_value: float = None, attention_score: int = None):
    """
    Insert a new event row into the database.

    Args:
        status          : 'focused', 'drowsy', or 'inattentive'
        ear_value       : computed EAR float (optional)
        attention_score : integer 0-100 (optional)
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO events (timestamp, status, ear_value, attention_score) VALUES (?, ?, ?, ?)",
        (datetime.now().isoformat(timespec="seconds"), status, ear_value, attention_score),
    )
    conn.commit()
    conn.close()


def get_all_logs(limit: int = 200) -> list[dict]:
    """
    Fetch the most recent `limit` log rows, newest first.

    Returns:
        List of dicts with keys: id, timestamp, status, ear_value, attention_score
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
    )
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


def get_summary() -> dict:
    """
    Aggregate counts used by the dashboard.

    Returns dict with:
        total_events, drowsy_count, inattentive_count, focused_count,
        avg_attention_score, recent_events (last 50 rows for charts)
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM events")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM events WHERE status = 'drowsy'")
    drowsy = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM events WHERE status = 'inattentive'")
    inattentive = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM events WHERE status = 'focused'")
    focused = cursor.fetchone()[0]

    cursor.execute("SELECT AVG(attention_score) FROM events WHERE attention_score IS NOT NULL")
    avg_score = cursor.fetchone()[0]

    # Last 50 events for the timeline chart
    cursor.execute(
        "SELECT timestamp, status, attention_score FROM events ORDER BY id DESC LIMIT 50"
    )
    recent = [dict(row) for row in cursor.fetchall()]
    recent.reverse()  # chronological order

    conn.close()

    return {
        "total_events": total,
        "drowsy_count": drowsy,
        "inattentive_count": inattentive,
        "focused_count": focused,
        "avg_attention_score": round(avg_score, 1) if avg_score else 0,
        "recent_events": recent,
    }
