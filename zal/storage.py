"""SQLite-репозитории и граница транзакции для одного сценария приложения."""

import json
import secrets
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .catalog import VenueCard
from .domain import validate_venue
from .events import CatalogEvent


_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
    preferences TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS venues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version INTEGER NOT NULL,
    fields TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    request_data TEXT NOT NULL,
    result TEXT NOT NULL,
    winner TEXT NOT NULL,
    count INTEGER NOT NULL,
    stale INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS history_by_owner ON history(owner, id DESC);
-- Ссылка на зал должна пережить его удаление. Идентификаторы залов не переиспользуем.
CREATE TABLE IF NOT EXISTS history_venues (
    venue_id INTEGER NOT NULL,
    history_id INTEGER NOT NULL REFERENCES history(id) ON DELETE CASCADE,
    PRIMARY KEY (venue_id, history_id)
);
CREATE INDEX IF NOT EXISTS snapshot_venues ON history_venues(history_id);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    actor INTEGER NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL,
    payload TEXT NOT NULL
);
"""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Users:
    def __init__(self, conn):
        self.conn = conn

    def empty(self):
        return self.conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None

    def find(self, email):
        return self.conn.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()

    def profile(self, user_id):
        row = self.conn.execute(
            "SELECT id, name, email, role, preferences FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data.update(json.loads(data.pop("preferences")))
        return data

    def insert(self, name, email, password_hash, role, preferences):
        return self.conn.execute(
            "INSERT INTO users(name,email,password_hash,role,preferences) VALUES (?,?,?,?,?)",
            (name, email, password_hash, role, _json(preferences)),
        ).lastrowid

    def change(self, user_id, name, preferences):
        self.conn.execute(
            "UPDATE users SET name=?, preferences=? WHERE id=?",
            (name, _json(preferences), user_id),
        )


class Venues:
    def __init__(self, conn):
        self.conn = conn

    @staticmethod
    def _card(row):
        return VenueCard(row["id"], row["version"], json.loads(row["fields"]))

    def all(self):
        rows = self.conn.execute("SELECT id, version, fields FROM venues ORDER BY id")
        return [self._card(row).public() for row in rows]

    def get(self, venue_id):
        row = self.conn.execute(
            "SELECT id, version, fields FROM venues WHERE id = ?", (venue_id,)
        ).fetchone()
        return self._card(row) if row else None

    def insert(self, fields):
        cursor = self.conn.execute(
            "INSERT INTO venues(version,fields) VALUES (1,?)", (_json(fields),)
        )
        return VenueCard(cursor.lastrowid, 1, fields)

    def update(self, card: VenueCard):
        self.conn.execute(
            "UPDATE venues SET version=?, fields=? WHERE id=?",
            (card.version, _json(card.fields), card.id),
        )

    def remove(self, venue_id):
        self.conn.execute("DELETE FROM venues WHERE id=?", (venue_id,))


class History:
    """Снимок содержит входы и ответ SIR, включая исключённые залы и причину."""

    def __init__(self, conn):
        self.conn = conn

    def save(self, owner, query, result):
        items = result["items"]
        created_at = _now()
        winner = ", ".join(item["venue"]["name"] for item in items if item["place"] == 1)
        key = self.conn.execute(
            """INSERT INTO history(owner,created_at,request_data,result,winner,count)
               VALUES (?,?,?,?,?,?)""",
            (owner, created_at, _json(query), _json(result), winner, len(items)),
        ).lastrowid
        self.conn.executemany(
            "INSERT INTO history_venues(venue_id,history_id) VALUES (?,?)",
            ((entry["venue"]["id"], key) for entry in items + result["excluded"]),
        )
        return dict(id=key, created_at=created_at, query=query, result=result, stale=False)

    def list_for(self, owner):
        rows = self.conn.execute(
            """SELECT id,created_at,request_data,winner,count,stale
               FROM history WHERE owner=? ORDER BY id DESC""", (owner,)
        )
        return [
            dict(id=r["id"], created_at=r["created_at"], query=json.loads(r["request_data"]),
                 winner=r["winner"], count=r["count"], stale=bool(r["stale"]))
            for r in rows
        ]

    def snapshot(self, owner, key):
        row = self.conn.execute(
            "SELECT * FROM history WHERE id=? AND owner=?", (key, owner)
        ).fetchone()
        if row is None:
            return None
        return dict(id=row["id"], created_at=row["created_at"],
                    query=json.loads(row["request_data"]), result=json.loads(row["result"]),
                    stale=bool(row["stale"]))

    def remove(self, owner, key):
        return self.conn.execute(
            "DELETE FROM history WHERE id=? AND owner=?", (key, owner)
        ).rowcount == 1

    def mark_stale(self, venue_id):
        self.conn.execute(
            """UPDATE history SET stale=1 WHERE stale=0 AND id IN (
                 SELECT history_id FROM history_venues WHERE venue_id=?
               )""", (venue_id,)
        )

    def mark_dataset_stale(self, dataset):
        # Заявки без фильтра охватывают оба набора, в том числе старые снимки.
        self.conn.execute(
            """UPDATE history SET stale=1 WHERE stale=0 AND (
                 json_extract(request_data, '$.dataset') IS NULL OR
                 json_extract(request_data, '$.dataset') = ?
               )""", (dataset,)
        )


class UnitOfWork:
    def __init__(self, conn):
        self.conn = conn
        self.users = Users(conn)
        self.venues = Venues(conn)
        self.history = History(conn)

    def record(self, actor: int, event: CatalogEvent):
        self.conn.execute(
            "INSERT INTO events(created_at,actor,kind,payload) VALUES (?,?,?,?)",
            (_now(), actor, type(event).__name__, _json(asdict(event))),
        )


class Database:
    def __init__(self, path):
        self.path = str(path)
        self.memory = self.path == ":memory:"
        if self.memory:
            # Разные HTTP-запросы должны видеть одну и ту же тестовую БД.
            self.path = f"file:zal-{secrets.token_hex(8)}?mode=memory&cache=shared"
            self._anchor = self._connect()
        else:
            Path(path).parent.mkdir(exist_ok=True, parents=True)

    def _connect(self):
        conn = sqlite3.connect(self.path, uri=self.memory, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def transaction(self, *, write=False):
        # Явный BEGIN также для чтения даёт согласованный снимок нескольких запросов.
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield UnitOfWork(conn)

    def initialize(self, seed):
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
        with self.transaction(write=True) as tx:
            conn = tx.conn
            conn.execute(
                "INSERT OR IGNORE INTO settings VALUES ('session_key', ?)",
                (secrets.token_hex(32),),
            )
            # Маркер нужен и после удаления администратором последнего зала.
            if not conn.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone():
                for venue in seed():
                    tx.venues.insert(validate_venue(venue))
                conn.execute("INSERT INTO settings VALUES ('seeded', '1')")
            return conn.execute("SELECT value FROM settings WHERE key='session_key'").fetchone()[0]
