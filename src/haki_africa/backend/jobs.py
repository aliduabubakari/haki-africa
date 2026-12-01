"""SQLite job queue with leased claims and guarded completion."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


LEASE_SECONDS = 90
MAX_ATTEMPTS = 3
MAX_PENDING = 20


class QueueFull(ValueError):
    """The local queue has reached its submission limit."""


class JobStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            # Short transactions and low write volume suit SQLite’s default rollback journal.
            db.execute("PRAGMA journal_mode=DELETE").fetchone()
            db.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                    status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                    created REAL NOT NULL, updated REAL NOT NULL, token TEXT,
                    lease_until REAL, detail TEXT, artifacts TEXT, metadata TEXT
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS job_queue ON jobs(status, created)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def ping(self):
        with self.connect() as db:
            db.execute("SELECT id FROM jobs LIMIT 1").fetchone()

    def submit(self, kind, payload):
        now, job_id = time.time(), uuid4().hex
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
            if pending >= MAX_PENDING:
                raise QueueFull("The local run queue is full. Try again after a job finishes.")
            db.execute("INSERT INTO jobs(id,kind,payload,status,created,updated) VALUES (?,?,?,'queued',?,?)",
                       (job_id, kind, json.dumps(payload, allow_nan=False), now, now))
        return job_id

    def claim(self, now=None):
        now = time.time() if now is None else now
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                UPDATE jobs SET status='failed', updated=?, token=NULL, lease_until=NULL,
                    detail='The worker was interrupted too many times. Submit a new run.'
                WHERE status='running' AND lease_until <= ? AND attempts >= ?
            """, (now, now, MAX_ATTEMPTS))
            job = db.execute("""
                SELECT * FROM jobs WHERE status='queued' OR (status='running' AND lease_until <= ?)
                ORDER BY created, id LIMIT 1
            """, (now,)).fetchone()
            if job is None:
                return None
            token = uuid4().hex
            db.execute("""
                UPDATE jobs SET status='running', token=?, lease_until=?, attempts=attempts+1, updated=?
                WHERE id=?
            """, (token, now + LEASE_SECONDS, now, job["id"]))
            return {"id": job["id"], "kind": job["kind"], "payload": json.loads(job["payload"]), "token": token}

    def renew(self, job_id, token):
        now = time.time()
        with self.connect() as db:
            return db.execute("""
                UPDATE jobs SET lease_until=?, updated=? WHERE id=? AND token=? AND status='running'
            """, (now + LEASE_SECONDS, now, job_id, token)).rowcount == 1

    def finish(self, job_id, token, *, artifacts=None, metadata=None, detail=None):
        status = "failed" if detail is not None else "complete"
        with self.connect() as db:
            return db.execute("""
                UPDATE jobs SET status=?, updated=?, artifacts=?, metadata=?, detail=?,
                    token=NULL, lease_until=NULL WHERE id=? AND token=? AND status='running'
            """, (status, time.time(), json.dumps(artifacts or {}), json.dumps(metadata or {}),
                  detail, job_id, token)).rowcount == 1

    def get(self, job_id):
        with self.connect() as db:
            row = db.execute("""
                SELECT id,kind,status,attempts,created,updated,detail,artifacts,metadata FROM jobs WHERE id=?
            """, (job_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        for field in ("artifacts", "metadata"):
            result[field] = json.loads(result[field] or "{}")
        return result

    def list(self, limit, offset):
        with self.connect() as db:
            rows = db.execute("""
                SELECT id,kind,status,attempts,created,updated,detail FROM jobs
                WHERE status != 'deleting'
                ORDER BY created DESC, id DESC LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
        return [dict(row) for row in rows]

    def clearable_simulations(self):
        with self.connect() as db:
            return db.execute("""
                SELECT COUNT(*) FROM jobs
                WHERE kind='simulation' AND status IN ('complete','failed','deleting')
            """).fetchone()[0]

    def begin_simulation_cleanup(self):
        """Hide finished simulations until their artifact cleanup is confirmed."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                UPDATE jobs SET status='deleting'
                WHERE kind='simulation' AND status IN ('complete','failed')
            """)
            ids = db.execute("SELECT id FROM jobs WHERE kind='simulation' AND status='deleting'").fetchall()
            active = db.execute("""
                SELECT COUNT(*) FROM jobs
                WHERE kind='simulation' AND status IN ('queued','running')
            """).fetchone()[0]
        return [row["id"] for row in ids], active

    def finish_simulation_cleanup(self, job_id):
        with self.connect() as db:
            return db.execute("""
                DELETE FROM jobs WHERE id=? AND kind='simulation' AND status='deleting'
            """, (job_id,)).rowcount
