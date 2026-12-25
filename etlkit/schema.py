"""Declarative validation. Bad records are not dropped silently: they are
returned with the reasons so they can be quarantined and fixed."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%m/%d/%Y")
NULLS = {"", "na", "n/a", "null", "none", "-", "nil"}


def _parse_date(value):
    if isinstance(value, (date, datetime)):
        return value if isinstance(value, date) else value.date()
    s = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{value}'")


def _parse_number(value, kind):
    if isinstance(value, (int, float, Decimal)):
        return int(value) if kind == "int" else float(value)
    s = re.sub(r"[₦$,\s]|NGN", "", str(value), flags=re.IGNORECASE)
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"not a number '{value}'") from None
    if kind == "int":
        if d != d.to_integral_value():
            raise ValueError(f"not a whole number '{value}'")
        return int(d)
    return float(d)


CASTERS = {
    "str": lambda v: str(v).strip(),
    "int": lambda v: _parse_number(v, "int"),
    "float": lambda v: _parse_number(v, "float"),
    "date": _parse_date,
    "bool": lambda v: {"true": True, "yes": True, "1": True, "y": True,
                       "false": False, "no": False, "0": False, "n": False}[str(v).strip().lower()],
}


@dataclass
class Column:
    name: str
    dtype: str = "str"
    required: bool = True
    min: float | None = None
    max: float | None = None
    allowed: list | None = None
    pattern: str | None = None
    unique: bool = False
    default: object = None
    source: str | None = None          # name in the raw data, if different
    normalise: callable = None          # applied after casting, for example str.title


@dataclass
class Schema:
    columns: list
    keep_extra: bool = False
    _seen: dict = field(default_factory=dict, init=False, repr=False)

    def validate(self, record: dict) -> tuple[dict | None, list[str]]:
        out, errors = {}, []
        for col in self.columns:
            raw = record.get(col.source or col.name)
            if raw is None or (isinstance(raw, str) and raw.strip().lower() in NULLS):
                if col.default is not None:
                    out[col.name] = col.default
                    continue
                if col.required:
                    errors.append(f"{col.name}: missing")
                else:
                    out[col.name] = None
                continue
            try:
                value = CASTERS[col.dtype](raw)
            except (ValueError, KeyError) as exc:
                errors.append(f"{col.name}: {exc if str(exc) else 'invalid ' + col.dtype}")
                continue
            if col.normalise:
                value = col.normalise(value)
            if col.min is not None and value < col.min:
                errors.append(f"{col.name}: {value} is below minimum {col.min}")
            if col.max is not None and value > col.max:
                errors.append(f"{col.name}: {value} is above maximum {col.max}")
            if col.allowed is not None and value not in col.allowed:
                errors.append(f"{col.name}: '{value}' not in {col.allowed}")
            if col.pattern and not re.fullmatch(col.pattern, str(value)):
                errors.append(f"{col.name}: '{value}' does not match pattern")
            if col.unique:
                seen = self._seen.setdefault(col.name, set())
                if value in seen:
                    errors.append(f"{col.name}: duplicate value '{value}'")
                seen.add(value)
            out[col.name] = value
        if self.keep_extra:
            names = {c.source or c.name for c in self.columns}
            out.update({k: v for k, v in record.items() if k not in names})
        return (None, errors) if errors else (out, [])

    def reset(self):
        self._seen.clear()
