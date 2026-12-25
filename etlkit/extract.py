"""Extractors yield dictionaries, one per record, so memory stays flat for big files."""

from __future__ import annotations

import csv
import glob
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Iterator


def from_csv(pattern: str, encoding: str = "utf-8-sig", delimiter: str = ",", add_source: bool = True) -> Iterator[dict]:
    """Read one file or many (glob pattern such as data/raw/*.csv)."""
    files = sorted(glob.glob(pattern)) or ([pattern] if Path(pattern).exists() else [])
    if not files:
        raise FileNotFoundError(f"No files match {pattern}")
    for file in files:
        with open(file, newline="", encoding=encoding) as f:
            for row in csv.DictReader(f, delimiter=delimiter):
                if add_source:
                    row["_source"] = Path(file).name
                yield row


def from_jsonl(path: str) -> Iterator[dict]:
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def from_json(path: str, records_key: str | None = None) -> Iterator[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    yield from (data[records_key] if records_key else data)


def from_sqlite(db_path: str, query: str, params: tuple = ()) -> Iterator[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        for row in con.execute(query, params):
            yield dict(row)
    finally:
        con.close()


def from_http_json(url: str, records_key: str | None = None, headers: dict | None = None, timeout: int = 30) -> Iterator[dict]:
    req = urllib.request.Request(url, headers=headers or {"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    yield from (data[records_key] if records_key else data)
