import sqlite3
from datetime import datetime
from config import DATABASE_PATH

def get_connection():
    """Returns a connection to the SQLite database."""
    conn = sqlite3.connect(DATABASE_PATH)
    # Enable dict-like row access
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schema if it doesn't exist."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS listings (
                id TEXT PRIMARY KEY,
                url TEXT,
                title TEXT,
                price REAL,
                rooms REAL,
                source TEXT,
                scraped_at TEXT,
                emailed INTEGER DEFAULT 0
            )
        """)
        conn.commit()

def is_seen(listing_id):
    """Checks if a listing ID has already been recorded."""
    with get_connection() as conn:
        cursor = conn.execute("SELECT 1 FROM listings WHERE id = ?", (listing_id,))
        return cursor.fetchone() is not None

def add_listing(listing_id, url, title, price, rooms, source):
    """Adds a new listing to the database."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO listings (id, url, title, price, rooms, source, scraped_at, emailed)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (listing_id, url, title, price, rooms, source, datetime.now().isoformat())
        )
        conn.commit()

def get_unemailed_listings():
    """Retrieves all listings that have not been emailed yet."""
    with get_connection() as conn:
        cursor = conn.execute("SELECT * FROM listings WHERE emailed = 0")
        return [dict(row) for row in cursor.fetchall()]

def mark_as_emailed(listing_ids):
    """Marks a list of listing IDs as emailed."""
    if not listing_ids:
        return
    with get_connection() as conn:
        # Generate placeholders (?, ?, ...) based on count of listing_ids
        placeholders = ",".join("?" for _ in listing_ids)
        conn.execute(
            f"UPDATE listings SET emailed = 1 WHERE id IN ({placeholders})",
            listing_ids
        )
        conn.commit()
