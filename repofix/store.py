import json
import os
import sqlite3
from pathlib import Path

def connection():
    root = Path(os.getenv('REPOFIX_DATA', 'data'))
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root/'repofix.sqlite', timeout=30)
    db.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    return db

def save(run):
    with connection() as db:
        db.execute('INSERT OR REPLACE INTO runs VALUES (?,?)', (run['id'], json.dumps(run)))

def get(run_id):
    with connection() as db:
        row = db.execute('SELECT payload FROM runs WHERE id=?', (run_id,)).fetchone()
    return json.loads(row[0]) if row else None

def history():
    with connection() as db:
        rows = db.execute('SELECT payload FROM runs ORDER BY rowid DESC LIMIT 30').fetchall()
    return [json.loads(r[0]) for r in rows]

def cache_get(key):
    with connection() as db:
        row = db.execute('SELECT payload FROM cache WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else None

def cache_set(key, value):
    with connection() as db:
        db.execute('INSERT OR REPLACE INTO cache VALUES (?,?)', (key, json.dumps(value)))
