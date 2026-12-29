"""Durable run envelopes and allowlisted activity, separate from graph checkpoints."""

import json
import sqlite3
from contextlib import contextmanager
from uuid import uuid4

from ..trading.models import utcnow


class RunStore:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='metadata'"
            ).fetchone():
                version = db.execute(
                    "SELECT value FROM metadata WHERE key='schema'"
                ).fetchone()
                if not version or version[0] != "1":
                    raise ValueError("Unsupported API store schema")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            INSERT OR IGNORE INTO metadata VALUES('schema','1');
            CREATE TABLE IF NOT EXISTS runs(
              seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,
              actor TEXT NOT NULL,request_key TEXT NOT NULL,request TEXT NOT NULL,
              session TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL,
              episode TEXT,error TEXT,UNIQUE(actor,request_key));
            CREATE TABLE IF NOT EXISTS events(
              seq INTEGER PRIMARY KEY AUTOINCREMENT,run TEXT NOT NULL,
              payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS event_run ON events(run,seq);
            CREATE TABLE IF NOT EXISTS reviews(proposal TEXT PRIMARY KEY,payload TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS review_immutable BEFORE UPDATE ON reviews
              BEGIN SELECT RAISE(ABORT,'immutable review'); END;
            """)

    def save_review(self, proposal, artifact):
        encoded = json.dumps(artifact, sort_keys=True)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT payload FROM reviews WHERE proposal=?", (proposal,)
            ).fetchone()
            if old and old[0] != encoded:
                raise ValueError("Conflicting staged review")
            db.execute("INSERT OR IGNORE INTO reviews VALUES(?,?)", (proposal, encoded))

    def review(self, proposal):
        with self.connect() as db:
            row = db.execute(
                "SELECT payload FROM reviews WHERE proposal=?", (proposal,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def recover(self):
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET status='interrupted',error='server_restarted' WHERE status IN ('queued','running')"
            )

    def create(self, actor, key, request, session, max_pending):
        encoded = json.dumps(request, sort_keys=True)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(
                "SELECT * FROM runs WHERE actor=? AND request_key=?", (actor, key)
            ).fetchone()
            if prior:
                if prior["request"] != encoded:
                    raise ValueError("Idempotency key was used for a different request")
                return dict(prior), False
            if (
                db.execute(
                    "SELECT COUNT(*) FROM runs WHERE status IN ('queued','running')"
                ).fetchone()[0]
                >= max_pending
            ):
                raise OverflowError("Research queue is full")
            if db.execute(
                "SELECT 1 FROM runs WHERE actor=? AND session=? AND status IN ('queued','running')",
                (actor, session),
            ).fetchone():
                raise ValueError("Session already has an active request")
            run = str(uuid4())
            db.execute(
                "INSERT INTO runs(id,actor,request_key,request,session,status,created) VALUES(?,?,?,?,?,'queued',?)",
                (run, actor, key, encoded, session, utcnow().isoformat()),
            )
        return self.get(actor, run), True

    def get(self, actor, run):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM runs WHERE actor=? AND id=?", (actor, run)
            ).fetchone()
        if row is None:
            raise KeyError("Run not found")
        return dict(row)

    def list(self, actor, limit, after):
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM runs WHERE actor=? AND seq>? ORDER BY seq LIMIT ?",
                    (actor, after, limit),
                )
            ]

    def update(self, run, status, *, episode=None, error=None):
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET status=?,episode=?,error=? WHERE id=?",
                (status, episode, error, run),
            )

    def event(self, run, kind, name="", duration_ms=None):
        # Never persist callback inputs, outputs, prompts, exception text or reasoning.
        payload = {
            "kind": kind,
            "name": name,
            "at": utcnow().isoformat(),
            "duration_ms": duration_ms,
        }
        with self.connect() as db:
            if (
                db.execute(
                    "SELECT COUNT(*) FROM events WHERE run=?", (run,)
                ).fetchone()[0]
                < 512
            ):
                db.execute(
                    "INSERT INTO events(run,payload) VALUES(?,?)",
                    (run, json.dumps(payload)),
                )

    def events(self, run, after=0, limit=100):
        with self.connect() as db:
            return [
                {"id": row["seq"], **json.loads(row["payload"])}
                for row in db.execute(
                    "SELECT * FROM events WHERE run=? AND seq>? ORDER BY seq LIMIT ?",
                    (run, after, limit),
                )
            ]
