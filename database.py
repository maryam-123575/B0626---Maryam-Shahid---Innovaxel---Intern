import sqlite3
import threading

# Thread-local storage for connections
_local = threading.local()

DB_PATH = "events.db"

def get_connection():
    """Get a thread-local database connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL;")   # better concurrency
        _local.conn.execute("PRAGMA foreign_keys=ON;")
    return _local.conn

def init_db():
    """Create tables if they don't exist."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL UNIQUE,
            total_seats INTEGER NOT NULL CHECK(total_seats > 0),
            available_seats INTEGER NOT NULL,
            event_date  TEXT    NOT NULL,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS registrations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id    INTEGER NOT NULL REFERENCES events(id),
            user_name   TEXT    NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'active'
                            CHECK(status IN ('active','cancelled')),
            registered_at TEXT  NOT NULL DEFAULT (datetime('now')),
            UNIQUE(event_id, user_name)          -- prevents duplicate registrations
        );
    """)
    conn.commit()
    conn.close()
