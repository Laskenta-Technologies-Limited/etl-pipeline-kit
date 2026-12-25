"""Composable record transformations. Each returns a function record -> record (or None to drop)."""

from __future__ import annotations

from typing import Callable


def rename(mapping: dict) -> Callable:
    def _t(r):
        return {mapping.get(k, k): v for k, v in r.items()}
    return _t


def derive(name: str, func: Callable) -> Callable:
    def _t(r):
        r = dict(r)
        r[name] = func(r)
        return r
    return _t


def keep(*columns) -> Callable:
    def _t(r):
        return {k: r.get(k) for k in columns}
    return _t


def drop(*columns) -> Callable:
    def _t(r):
        return {k: v for k, v in r.items() if k not in columns}
    return _t


def where(predicate: Callable) -> Callable:
    def _t(r):
        return r if predicate(r) else None
    return _t


def map_values(column: str, mapping: dict, default=None) -> Callable:
    """Standardise codes, for example {'PH': 'Port Harcourt', 'LOS': 'Lagos'}."""
    lowered = {str(k).lower(): v for k, v in mapping.items()}

    def _t(r):
        r = dict(r)
        value = r.get(column)
        r[column] = lowered.get(str(value).lower(), value if default is None else default)
        return r
    return _t


def dedupe(*key_columns) -> Callable:
    """Drop records whose key was already seen in this run (keeps the first)."""
    seen = set()

    def _t(r):
        key = tuple(r.get(c) for c in key_columns)
        if key in seen:
            return None
        seen.add(key)
        return r
    return _t
