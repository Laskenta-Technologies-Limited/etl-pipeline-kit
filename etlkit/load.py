"""Loaders receive batches of clean records."""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

_SQL_TYPES = {int: "INTEGER", float: "REAL", bool: "INTEGER", date: "TEXT", datetime: "TEXT", str: "TEXT"}


def _ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"invalid identifier {name!r}")
    return f'"{name}"'


def _plain(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else v


class SQLiteLoader:
    """Creates the table on first use and upserts on key columns, so reruns are idempotent."""

    def __init__(self, db_path: str, table: str, key: list[str] | None = None):
        self.db_path = db_path
        self.table = table
        self.key = key or []
        self.con = None

    def open(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.db_path)

    def _ensure_table(self, sample: dict):
        cols = ", ".join(f"{_ident(k)} {_SQL_TYPES.get(type(v), 'TEXT')}" for k, v in sample.items())
        pk = f", PRIMARY KEY ({', '.join(_ident(k) for k in self.key)})" if self.key else ""
        self.con.execute(f"CREATE TABLE IF NOT EXISTS {_ident(self.table)} ({cols}{pk})")

    def write(self, batch: list[dict]) -> int:
        if not batch:
            return 0
        self._ensure_table(batch[0])
        columns = list(batch[0].keys())
        col_sql = ", ".join(_ident(c) for c in columns)
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {_ident(self.table)} ({col_sql}) VALUES ({placeholders})"
        if self.key:
            updates = ", ".join(f"{_ident(c)} = excluded.{_ident(c)}" for c in columns if c not in self.key)
            sql += f" ON CONFLICT ({', '.join(_ident(k) for k in self.key)}) DO UPDATE SET {updates}"
        self.con.executemany(sql, [[_plain(r.get(c)) for c in columns] for r in batch])
        self.con.commit()
        return len(batch)

    def close(self):
        if self.con:
            self.con.close()


class CSVLoader:
    def __init__(self, path: str):
        self.path = Path(path)
        self.file = None
        self.writer = None

    def open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = open(self.path, "w", newline="", encoding="utf-8")

    def write(self, batch):
        if not batch:
            return 0
        if self.writer is None:
            self.writer = csv.DictWriter(self.file, fieldnames=list(batch[0].keys()), extrasaction="ignore")
            self.writer.writeheader()
        self.writer.writerows({k: _plain(v) for k, v in r.items()} for r in batch)
        return len(batch)

    def close(self):
        if self.file:
            self.file.close()


class JSONLinesLoader(CSVLoader):
    def write(self, batch):
        for r in batch:
            self.file.write(json.dumps({k: _plain(v) for k, v in r.items()}) + "\n")
        return len(batch)
