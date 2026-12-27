"""Scoped SQLite repository with immutable records and serialized session leases."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .models import Episode, MemoryScope, PortfolioSnapshot
from ..trading.models import utcnow


def encode(value):
    text = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    if len(text.encode("utf-8")) > 4_000_000:
        raise ValueError("Memory record exceeds 4 MB")
    return text


class MemoryRepository:
    def __init__(self, root, scope: MemoryScope):
        self.root = Path(root).resolve()
        self.scope = MemoryScope.model_validate(scope)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "memory.sqlite"
        with self.transaction() as db:
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='metadata'"
            ).fetchone():
                version = db.execute(
                    "SELECT value FROM metadata WHERE key='schema'"
                ).fetchone()
                if not version or version[0] != "1":
                    raise ValueError("Unsupported memory schema")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            INSERT OR IGNORE INTO metadata VALUES('schema','1');
            CREATE TABLE IF NOT EXISTS scopes(id TEXT PRIMARY KEY,owner TEXT NOT NULL,account TEXT NOT NULL,
              broker_account TEXT,backend TEXT,ledger TEXT,UNIQUE(owner,account));
            CREATE TABLE IF NOT EXISTS records(scope TEXT NOT NULL REFERENCES scopes(id),kind TEXT NOT NULL,
              id TEXT NOT NULL,episode TEXT,session TEXT,created REAL NOT NULL,payload TEXT NOT NULL,
              PRIMARY KEY(scope,kind,id));
            CREATE INDEX IF NOT EXISTS records_history ON records(scope,kind,created);
            CREATE INDEX IF NOT EXISTS records_episode ON records(scope,episode,kind,created);
            CREATE UNIQUE INDEX IF NOT EXISTS reflection_context ON records(scope,json_extract(payload,'$.context_key')) WHERE kind='reflection';
            CREATE TABLE IF NOT EXISTS leases(scope TEXT NOT NULL,session TEXT NOT NULL,token TEXT NOT NULL,
              expires REAL NOT NULL,PRIMARY KEY(scope,session));
            CREATE TRIGGER IF NOT EXISTS records_immutable_update BEFORE UPDATE ON records
              BEGIN SELECT RAISE(ABORT,'immutable memory record'); END;
            CREATE TRIGGER IF NOT EXISTS records_immutable_delete BEFORE DELETE ON records
              BEGIN SELECT RAISE(ABORT,'immutable memory record'); END;
            """)
            if (
                db.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()[
                    0
                ]
                != "1"
            ):
                raise ValueError("Unsupported memory schema")
            db.execute(
                "INSERT OR IGNORE INTO scopes(id,owner,account) VALUES(?,?,?)",
                (str(uuid4()), scope.owner, scope.account),
            )
            self.scope_id = db.execute(
                "SELECT id FROM scopes WHERE owner=? AND account=?",
                (scope.owner, scope.account),
            ).fetchone()[0]

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @contextmanager
    def reader(self):
        db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA query_only=ON")
            yield db
        finally:
            db.close()

    def binding(self):
        with self.reader() as db:
            return dict(
                db.execute(
                    "SELECT broker_account,backend,ledger FROM scopes WHERE id=?",
                    (self.scope_id,),
                ).fetchone()
            )

    def bind_account(self, account_id, backend, ledger=None):
        if not account_id or backend not in ("mock", "alpaca-paper"):
            raise ValueError("Invalid account binding")
        with self.transaction() as db:
            row = db.execute(
                "SELECT * FROM scopes WHERE id=?", (self.scope_id,)
            ).fetchone()
            if row["broker_account"] and (
                row["broker_account"] != account_id or row["backend"] != backend
            ):
                raise ValueError("Memory scope is bound to another account")
            if ledger and row["ledger"] and row["ledger"] != ledger:
                raise ValueError("Memory scope is bound to another ledger")
            db.execute(
                "UPDATE scopes SET broker_account=?,backend=?,ledger=COALESCE(ledger,?) WHERE id=?",
                (account_id, backend, ledger, self.scope_id),
            )

    def put(
        self, kind, record_id, payload, *, episode=None, session=None, observed_at=None
    ):
        if kind not in ("episode", "outcome", "portfolio", "reflection"):
            raise ValueError("Unsupported memory record")
        serialized = encode(payload)
        with self.transaction() as db:
            row = db.execute(
                "SELECT payload FROM records WHERE scope=? AND kind=? AND id=?",
                (self.scope_id, kind, record_id),
            ).fetchone()
            if row:
                if row[0] != serialized:
                    raise ValueError("Conflicting immutable memory record")
                return json.loads(row[0])
            if (
                episode
                and kind != "episode"
                and not db.execute(
                    "SELECT 1 FROM records WHERE scope=? AND kind='episode' AND id=?",
                    (self.scope_id, episode),
                ).fetchone()
            ):
                raise KeyError("Episode unavailable in this scope")
            db.execute(
                "INSERT INTO records VALUES(?,?,?,?,?,?,?)",
                (
                    self.scope_id,
                    kind,
                    record_id,
                    episode,
                    session,
                    (observed_at or utcnow()).timestamp(),
                    serialized,
                ),
            )
        return payload

    def get(self, kind, record_id, *, before=None):
        with self.reader() as db:
            row = db.execute(
                "SELECT payload FROM records WHERE scope=? AND kind=? AND id=? AND created<=?",
                (self.scope_id, kind, record_id, (before or utcnow()).timestamp()),
            ).fetchone()
        if row is None:
            raise KeyError("Record unavailable in this scope")
        return json.loads(row[0])

    def list(self, kind, *, episode=None, limit=20, before=None):
        if not 1 <= limit <= 100:
            raise ValueError("History limit must be 1 to 100")
        with self.reader() as db:
            rows = db.execute(
                "SELECT payload FROM records WHERE scope=? AND kind=? AND (? IS NULL OR episode=?) AND created<=? ORDER BY created DESC,id DESC LIMIT ?",
                (
                    self.scope_id,
                    kind,
                    episode,
                    episode,
                    (before or utcnow()).timestamp(),
                    limit,
                ),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def save_episode(self, result, session):
        payload = Episode(
            run_id=result["run_id"],
            query=result["query"],
            as_of=result["as_of"],
            symbol=result["scope"].symbol if result.get("scope") else None,
            status=result["status"],
            evidence=tuple(result["evidence"].values()),
            summary=result["summary"],
            proposal=result.get("proposal"),
            analyses=result.get("analyses", {}),
            reviews=tuple(result.get("reviews", [])),
            errors=tuple(result["errors"]),
        )
        return self.put(
            "episode", payload.run_id, payload.model_dump(mode="json"), session=session
        )

    def save_portfolio(self, snapshot):
        snapshot = PortfolioSnapshot.model_validate(snapshot)
        if snapshot.captured_at > utcnow():
            raise ValueError("Future portfolio observation")
        self.bind_account(snapshot.account_id, snapshot.backend)
        return self.put(
            "portfolio",
            snapshot.id,
            snapshot.model_dump(mode="json"),
            observed_at=snapshot.captured_at,
        )

    def reflection_for(self, context_key):
        with self.reader() as db:
            row = db.execute(
                "SELECT payload FROM records WHERE scope=? AND kind='reflection' AND json_extract(payload,'$.context_key')=?",
                (self.scope_id, context_key),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def save_reflection(self, payload):
        serialized = encode(payload)
        with self.transaction() as db:
            row = db.execute(
                "SELECT payload FROM records WHERE scope=? AND kind='reflection' AND json_extract(payload,'$.context_key')=?",
                (self.scope_id, payload["context_key"]),
            ).fetchone()
            if row:
                return json.loads(row[0])
            if not db.execute(
                "SELECT 1 FROM records WHERE scope=? AND kind='episode' AND id=?",
                (self.scope_id, payload["episode_id"]),
            ).fetchone():
                raise KeyError("Episode unavailable in this scope")
            db.execute(
                "INSERT INTO records VALUES(?,?,?,?,?,?,?)",
                (
                    self.scope_id,
                    "reflection",
                    payload["id"],
                    payload["episode_id"],
                    None,
                    utcnow().timestamp(),
                    serialized,
                ),
            )
        return payload

    def acquire(self, session, seconds):
        if not session or len(session) > 128 or not 1 <= seconds <= 600:
            raise ValueError("Invalid session lease")
        token = str(uuid4())
        now = utcnow().timestamp()
        with self.transaction() as db:
            row = db.execute(
                "SELECT expires FROM leases WHERE scope=? AND session=?",
                (self.scope_id, session),
            ).fetchone()
            if row and row[0] > now:
                raise RuntimeError(
                    "Session is already active; wait for its lease to expire"
                )
            db.execute(
                "INSERT OR REPLACE INTO leases VALUES(?,?,?,?)",
                (self.scope_id, session, token, now + seconds),
            )
        return token

    def release(self, session, token):
        with self.transaction() as db:
            db.execute(
                "DELETE FROM leases WHERE scope=? AND session=? AND token=?",
                (self.scope_id, session, token),
            )
