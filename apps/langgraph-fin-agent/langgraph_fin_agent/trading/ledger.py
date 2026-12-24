"""SQLite approval/order-intent ledger with serialized writes and immutable payloads."""

import json
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path

from .models import utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT OR IGNORE INTO metadata VALUES('schema_version', '1');
INSERT OR IGNORE INTO metadata VALUES('kill_switch', 'false');
CREATE TABLE IF NOT EXISTS proposals(
 id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL,
 client_id TEXT NOT NULL UNIQUE, outcome TEXT, submitted_day TEXT);
CREATE TABLE IF NOT EXISTS approvals(
 proposal_id TEXT PRIMARY KEY REFERENCES proposals(id), payload TEXT NOT NULL,
 actor TEXT NOT NULL, decision TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT, kind TEXT NOT NULL,
 created_at TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS immutable_proposals BEFORE UPDATE OF payload, client_id ON proposals
 BEGIN SELECT RAISE(ABORT, 'immutable proposal'); END;
CREATE TRIGGER IF NOT EXISTS immutable_approvals BEFORE UPDATE ON approvals
 BEGIN SELECT RAISE(ABORT, 'immutable approval'); END;
"""


class Ledger:
    def __init__(self, path: str | Path):
        self.path = str(Path(path).resolve())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)
            if (
                db.execute(
                    "SELECT value FROM metadata WHERE key='schema_version'"
                ).fetchone()[0]
                != "1"
            ):
                raise ValueError("Unsupported ledger schema")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def audit(db, proposal_id, kind, detail):
        db.execute(
            "INSERT INTO audit(proposal_id,kind,created_at,detail) VALUES(?,?,?,?)",
            (proposal_id, kind, utcnow().isoformat(), json.dumps(detail)),
        )

    def get(self, proposal_id):
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT * FROM proposals WHERE id=?", (proposal_id,)
            ).fetchone()
            if row is None:
                raise KeyError("Unknown proposal")
            return dict(row)

    def history(self, proposal_id):
        with closing(self.connect()) as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM audit WHERE proposal_id=? ORDER BY seq",
                    (proposal_id,),
                )
            ]
