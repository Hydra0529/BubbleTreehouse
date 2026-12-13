"""SQLite persistence added in the reconstruction; tokens identify demo devices, not accounts."""
import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .privacy import protect_reply, redact_private


class Store:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS devices(token_hash TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS conversations(
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
                CREATE TABLE IF NOT EXISTS messages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL, content TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS replies(
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    request_id TEXT NOT NULL, message TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(conversation_id, request_id));
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def issue_token(self):
        token = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute("INSERT INTO devices VALUES(?)", (self.hash_token(token),))
        return token

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def authenticate(self, token):
        owner = self.hash_token(token)
        with self.connect() as db:
            return owner if db.execute("SELECT 1 FROM devices WHERE token_hash=?", (owner,)).fetchone() else None

    def create(self, owner):
        conversation_id = str(uuid4())
        with self.connect() as db:
            db.execute("INSERT INTO conversations(id,owner,title) VALUES(?,?,?)", (conversation_id, owner, "新对话"))
        return {"id": conversation_id, "title": "新对话"}

    def list(self, owner):
        with self.connect() as db:
            return [dict(r) | {"title": redact_private(r["title"])} for r in db.execute(
                "SELECT id,title,updated_at FROM conversations WHERE owner=? ORDER BY updated_at DESC", (owner,))]

    def get(self, owner, conversation_id):
        with self.connect() as db:
            row = db.execute("SELECT id,title,updated_at FROM conversations WHERE id=? AND owner=?", (conversation_id, owner)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["title"] = redact_private(result["title"])
            result["messages"] = [dict(r) | {"content": redact_private(r["content"])} for r in db.execute(
                "SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id", (conversation_id,))]
            latest = db.execute("SELECT request_id FROM replies WHERE conversation_id=? ORDER BY rowid DESC LIMIT 1", (conversation_id,)).fetchone()
            result["last_request_id"] = latest["request_id"] if latest else None
            return result

    def delete(self, owner, conversation_id):
        with self.connect() as db:
            return db.execute("DELETE FROM conversations WHERE id=? AND owner=?", (conversation_id, owner)).rowcount > 0

    def previous(self, conversation_id, request_id):
        with self.connect() as db:
            row = db.execute("SELECT message,payload FROM replies WHERE conversation_id=? AND request_id=?",
                             (conversation_id, request_id)).fetchone()
            return dict(row) if row else None

    def save(self, conversation_id, message, payload, request_id):
        import json
        message = redact_private(message)
        payload = dict(payload, reply=protect_reply(payload["reply"]))
        with self.connect() as db:
            db.executemany("INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)",
                           [(conversation_id, "user", message), (conversation_id, "assistant", payload["reply"])])
            db.execute("UPDATE conversations SET title=CASE WHEN title='新对话' THEN ? ELSE title END, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                       (message[:28], conversation_id))
            db.execute("INSERT INTO replies VALUES(?,?,?,?)", (conversation_id, request_id, message, json.dumps(payload, ensure_ascii=False)))
