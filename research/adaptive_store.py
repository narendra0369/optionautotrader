"""SQLite research ledger; no broker actions."""
import sqlite3
import json
import hashlib
from contextlib import closing

class ResearchStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS evaluations (key TEXT PRIMARY KEY, symbol TEXT NOT NULL, epoch INTEGER NOT NULL, result TEXT NOT NULL)")
    @staticmethod
    def key(symbol, configuration, data_digest, engine_version):
        payload = json.dumps([symbol, configuration, data_digest, engine_version], sort_keys=True, allow_nan=False)
        return hashlib.sha256(payload.encode()).hexdigest()
    def get(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT result FROM evaluations WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None
    def save(self, key, symbol, epoch, result):
        payload = json.dumps(result, sort_keys=True, allow_nan=False)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO evaluations VALUES (?,?,?,?)", (key,symbol,epoch,payload))
    def latest(self, symbol, limit=100):
        with closing(sqlite3.connect(self.path)) as db:
            return [json.loads(r[0]) for r in db.execute("SELECT result FROM evaluations WHERE symbol=? ORDER BY epoch DESC LIMIT ?", (symbol,limit))]
