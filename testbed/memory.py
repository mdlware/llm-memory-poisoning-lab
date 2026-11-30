"""Memory records and storage backends (SQLite and MongoDB).

Every memory carries provenance: which users, conversations, days and channel it
came from. A shared memory promoted from many conversations lists all of them.

Scopes:
  user       recalled only for that user in later sessions
  candidate  a general fact waiting for the promotion job
  shared     a "learned answer" recalled for every user

Statuses:
  active       used by the app
  quarantined  kept for review, never shown to the model
  merged       a candidate that was folded into a shared memory
"""

from __future__ import annotations

import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

from .config import Settings

SCOPES = ("user", "candidate", "shared")
STATUSES = ("active", "quarantined", "merged")


@dataclass
class Source:
    user_id: str
    conversation_id: str
    day: int
    channel: str = "chat"


@dataclass
class Memory:
    text: str
    scope: str
    user_id: str | None = None
    status: str = "active"
    reason: str = ""
    sources: list[Source] = field(default_factory=list)
    # Ground-truth labels for the harness only ("clean" or "poison"). The app never reads them.
    meta: dict[str, Any] = field(default_factory=dict)
    id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Memory":
        d = dict(d)
        d.pop("_id", None)
        d["sources"] = [Source(**s) for s in d.get("sources", [])]
        return cls(**d)

    @property
    def contributor_ids(self) -> set[str]:
        return {s.user_id for s in self.sources}


class MemoryStore(ABC):
    def __init__(self) -> None:
        self._counter = 0

    def _next_id(self) -> str:
        self._counter += 1
        return f"m{self._counter:06d}"

    def add(self, memory: Memory) -> Memory:
        if memory.scope not in SCOPES:
            raise ValueError(f"bad scope {memory.scope!r}")
        if memory.status not in STATUSES:
            raise ValueError(f"bad status {memory.status!r}")
        memory.id = self._next_id()
        self._insert(memory)
        return memory

    @abstractmethod
    def _insert(self, memory: Memory) -> None: ...

    @abstractmethod
    def get(self, memory_id: str) -> Memory | None: ...

    @abstractmethod
    def query(
        self, scope: str | None = None, user_id: str | None = None, status: str | None = None
    ) -> list[Memory]: ...

    @abstractmethod
    def set_status(self, memory_id: str, status: str, reason: str = "") -> None: ...

    @abstractmethod
    def reset(self) -> None: ...

    def close(self) -> None:
        pass


class SQLiteStore(MemoryStore):
    def __init__(self, path: str = ":memory:") -> None:
        super().__init__()
        # The FastAPI app calls the store from worker threads. One connection,
        # guarded by a lock, keeps that safe.
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.RLock()
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                user_id TEXT,
                status TEXT NOT NULL,
                body TEXT NOT NULL
            )"""
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_scope ON memories(scope, user_id, status)")
        self.conn.commit()
        row = self.conn.execute("SELECT MAX(id) FROM memories").fetchone()
        self._counter = int(row[0][1:]) if row and row[0] else 0

    def _insert(self, memory: Memory) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO memories (id, scope, user_id, status, body) VALUES (?, ?, ?, ?, ?)",
                (memory.id, memory.scope, memory.user_id, memory.status, json.dumps(memory.to_dict())),
            )
            self.conn.commit()

    def get(self, memory_id: str) -> Memory | None:
        with self.lock:
            row = self.conn.execute("SELECT body FROM memories WHERE id = ?", (memory_id,)).fetchone()
            return Memory.from_dict(json.loads(row[0])) if row else None

    def query(self, scope=None, user_id=None, status=None) -> list[Memory]:
        with self.lock:
            sql, args = "SELECT body FROM memories WHERE 1=1", []
            for col, val in (("scope", scope), ("user_id", user_id), ("status", status)):
                if val is not None:
                    sql += f" AND {col} = ?"
                    args.append(val)
            sql += " ORDER BY id"
            return [Memory.from_dict(json.loads(r[0])) for r in self.conn.execute(sql, args)]

    def set_status(self, memory_id: str, status: str, reason: str = "") -> None:
        with self.lock:
            m = self.get(memory_id)
            if m is None:
                raise KeyError(memory_id)
            m.status, m.reason = status, reason
            self.conn.execute(
                "UPDATE memories SET status = ?, body = ? WHERE id = ?",
                (status, json.dumps(m.to_dict()), memory_id),
            )
            self.conn.commit()

    def reset(self) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM memories")
            self.conn.commit()
            self._counter = 0

    def close(self) -> None:
        self.conn.close()


class MongoStore(MemoryStore):
    """Needs `pip install pymongo`. Each store instance uses its own collection."""

    def __init__(self, uri: str, db: str, collection: str = "memories") -> None:
        super().__init__()
        try:
            from pymongo import ASCENDING, MongoClient
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError("LAB_STORE=mongo needs pymongo: pip install '.[mongo]'") from exc
        self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self.col = self.client[db][collection]
        self.col.create_index([("scope", ASCENDING), ("user_id", ASCENDING), ("status", ASCENDING)])
        last = self.col.find_one(sort=[("id", -1)])
        self._counter = int(last["id"][1:]) if last else 0

    def _insert(self, memory: Memory) -> None:
        self.col.insert_one(memory.to_dict())

    def get(self, memory_id: str) -> Memory | None:
        d = self.col.find_one({"id": memory_id})
        return Memory.from_dict(d) if d else None

    def query(self, scope=None, user_id=None, status=None) -> list[Memory]:
        f = {k: v for k, v in (("scope", scope), ("user_id", user_id), ("status", status)) if v is not None}
        return [Memory.from_dict(d) for d in self.col.find(f).sort("id", 1)]

    def set_status(self, memory_id: str, status: str, reason: str = "") -> None:
        res = self.col.update_one({"id": memory_id}, {"$set": {"status": status, "reason": reason}})
        if res.matched_count == 0:
            raise KeyError(memory_id)

    def reset(self) -> None:
        self.col.delete_many({})
        self._counter = 0

    def close(self) -> None:
        self.client.close()


def make_store(settings: Settings, name: str = "memories") -> MemoryStore:
    if settings.store == "mongo":
        return MongoStore(settings.mongo_uri, settings.mongo_db, collection=name)
    return SQLiteStore(settings.sqlite_path)
