"""SQLite-backed work for the single MixMaster service process."""
import json
import sqlite3
import uuid
from contextlib import closing


class DurableJobs:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS durable_jobs (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                status TEXT NOT NULL, error TEXT)""")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def enqueue(self, kind, payload):
        contents = json.dumps(payload, sort_keys=True)
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute(
                "SELECT id FROM durable_jobs WHERE kind=? AND payload=? AND status IN ('queued','running')",
                (kind, contents)).fetchone()
            if existing:
                return existing['id']
            ident = uuid.uuid4().hex
            db.execute("INSERT INTO durable_jobs VALUES (?,?,?,'queued',NULL)", (ident, kind, contents))
            return ident

    def recover(self):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE durable_jobs SET status='queued' WHERE status='running'")

    def claim(self):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT * FROM durable_jobs WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE durable_jobs SET status='running' WHERE id=?", (row['id'],))
            return row['id'], row['kind'], json.loads(row['payload'])

    def finish(self, ident, error=None):
        with closing(self.connect()) as db, db:
            db.execute('UPDATE durable_jobs SET status=?,error=? WHERE id=?',
                       ('error' if error else 'ready', error, ident))

    def status(self, ident):
        with closing(self.connect()) as db:
            row = db.execute('SELECT id,kind,status,error FROM durable_jobs WHERE id=?', (ident,)).fetchone()
            return dict(row) if row else None
