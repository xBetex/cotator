"""Banco local (SQLite) com anúncios, preço mínimo e histórico de preços."""

import json
import sqlite3
from contextlib import closing
from datetime import date

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS minimums (id TEXT PRIMARY KEY, price REAL NOT NULL);
CREATE TABLE IF NOT EXISTS history (
    id TEXT NOT NULL, day TEXT NOT NULL, price REAL NOT NULL,
    PRIMARY KEY (id, day)
);
"""


class Store:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self._open()) as db:
            db.executescript(SCHEMA)

    def _open(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _put(db, item, day):
        db.execute("INSERT OR REPLACE INTO items VALUES (?, ?)",
                   (item["id"], json.dumps(item)))
        if item["price"] is not None:
            db.execute("INSERT OR REPLACE INTO history VALUES (?, ?, ?)",
                       (item["id"], day or date.today().isoformat(), item["price"]))

    def replace_all(self, items, day=None):
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM items")
            for item in items:
                self._put(db, item, day)

    def save(self, item, day=None):
        with closing(self._open()) as db, db:
            self._put(db, item, day)

    def get(self, item_id):
        return next((i for i in self.all() if i["id"] == item_id), None)

    def all(self):
        with closing(self._open()) as db:
            minimums = dict(db.execute("SELECT id, price FROM minimums"))
            history = {}
            for item_id, day, price in db.execute(
                    "SELECT id, day, price FROM history ORDER BY day"):
                history.setdefault(item_id, []).append([day, price])
            items = [json.loads(row[0]) for row in db.execute("SELECT data FROM items")]
        for item in items:
            item["min_price"] = minimums.get(item["id"])
            item["history"] = history.get(item["id"], [])
        return sorted(items, key=lambda i: i["title"].lower())

    def set_minimum(self, item_id, price):
        with closing(self._open()) as db, db:
            if price is None:
                db.execute("DELETE FROM minimums WHERE id = ?", (item_id,))
            else:
                db.execute("INSERT OR REPLACE INTO minimums VALUES (?, ?)",
                           (item_id, price))

    def clear(self):
        with closing(self._open()) as db, db:
            for table in ("items", "minimums", "history"):
                db.execute(f"DELETE FROM {table}")
