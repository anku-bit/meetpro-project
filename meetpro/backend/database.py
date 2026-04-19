"""
MeetPro - Real-Time Communication App
Database: SQLite with users, rooms, messages, files, participants
"""
import sqlite3, os, bcrypt

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "meetpro.db")

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            email      TEXT UNIQUE NOT NULL,
            password   TEXT NOT NULL,
            avatar     TEXT DEFAULT '',
            status     TEXT DEFAULT 'offline',
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rooms (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id      TEXT UNIQUE NOT NULL,
            name         TEXT NOT NULL,
            host_id      INTEGER NOT NULL,
            password     TEXT DEFAULT '',
            is_locked    INTEGER DEFAULT 0,
            max_users    INTEGER DEFAULT 50,
            created_at   TEXT DEFAULT (datetime('now')),
            ended_at     TEXT DEFAULT '',
            FOREIGN KEY(host_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS participants (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id    TEXT NOT NULL,
            user_id    INTEGER NOT NULL,
            joined_at  TEXT DEFAULT (datetime('now')),
            left_at    TEXT DEFAULT '',
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id    TEXT NOT NULL,
            user_id    INTEGER NOT NULL,
            content    TEXT NOT NULL,
            msg_type   TEXT DEFAULT 'text',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS shared_files (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id    TEXT NOT NULL,
            user_id    INTEGER NOT NULL,
            filename   TEXT NOT NULL,
            file_size  INTEGER DEFAULT 0,
            file_type  TEXT DEFAULT '',
            file_data  TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS whiteboard_data (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id    TEXT UNIQUE NOT NULL,
            data       TEXT DEFAULT '',
            updated_at TEXT DEFAULT (datetime('now'))
        );
    """)

    def h(p): return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()

    for u in [
        ("Alice Johnson","alice@demo.com",  h("Demo@123")),
        ("Bob Smith",    "bob@demo.com",    h("Demo@123")),
        ("Carol White",  "carol@demo.com",  h("Demo@123")),
        ("David Lee",    "david@demo.com",  h("Demo@123")),
    ]:
        c.execute("INSERT OR IGNORE INTO users(name,email,password) VALUES(?,?,?)", u)

    conn.commit()
    conn.close()
    print("✅ MeetPro DB ready")

if __name__ == "__main__":
    init_db()
