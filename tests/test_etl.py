import json
import os
import sqlite3
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "examples"))

from etlkit import Column, CSVLoader, Pipeline, Schema, SQLiteLoader, extract, transform as T  # noqa: E402
from make_raw_sales import main as make_raw  # noqa: E402
from sales_pipeline import build_pipeline  # noqa: E402


def test_schema_casts_and_rejects():
    schema = Schema([
        Column("id", "int", unique=True), Column("amount", "float", min=0), Column("day", "date"),
        Column("status", allowed=["paid", "pending"]), Column("note", required=False),
    ])
    good, errs = schema.validate({"id": "1", "amount": "₦1,200.50", "day": "05/03/2026", "status": "paid"})
    assert errs == [] and good["amount"] == 1200.5 and good["day"] == date(2026, 3, 5) and good["note"] is None
    bad, errs = schema.validate({"id": "1", "amount": "-5", "day": "nope", "status": "lost"})
    assert bad is None
    joined = " ".join(errs)
    assert "duplicate" in joined and "below minimum" in joined and "unrecognised date" in joined and "not in" in joined


def test_transforms():
    r = {"a": 1, "b": "ph"}
    r = T.rename({"a": "x"})(r)
    r = T.map_values("b", {"PH": "Port Harcourt"})(r)
    r = T.derive("y", lambda rec: rec["x"] * 10)(r)
    assert r == {"x": 1, "b": "Port Harcourt", "y": 10}
    assert T.where(lambda rec: rec["x"] > 5)(r) is None
    d = T.dedupe("x")
    assert d(r) is not None and d(r) is None


def test_full_sales_pipeline(tmp_path):
    make_raw(tmp_path / "raw", rows_per_branch=150)
    db, q, hist = tmp_path / "wh.db", tmp_path / "q.jsonl", tmp_path / "h.jsonl"
    p = build_pipeline(str(tmp_path / "raw" / "*.csv"), str(db), str(q), str(hist))
    report = p.run()
    assert report.extracted == 3 * 158
    assert report.rejected > 0 and report.loaded + report.rejected == report.extracted
    con = sqlite3.connect(db)
    rows = con.execute("SELECT COUNT(*), COUNT(DISTINCT receipt_no) FROM sales").fetchone()
    assert rows[0] == rows[1] == report.loaded
    branches = {r[0] for r in con.execute("SELECT DISTINCT branch FROM sales")}
    assert branches == {"Lagos Ikeja", "Abuja Wuse", "Port Harcourt GRA"}
    payments = {r[0] for r in con.execute("SELECT DISTINCT payment_method FROM sales")}
    assert payments <= {"cash", "pos", "transfer"}
    quarantined = [json.loads(line) for line in q.read_text().splitlines()]
    assert len(quarantined) == report.rejected and all(item["errors"] for item in quarantined)

    # Rerunning is idempotent thanks to the upsert key.
    report2 = build_pipeline(str(tmp_path / "raw" / "*.csv"), str(db), str(q), str(hist)).run()
    assert con.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == report2.loaded
    assert len(hist.read_text().splitlines()) == 2


def test_csv_loader_and_batches(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("n\n" + "\n".join(str(i) for i in range(1, 1201)))
    out = tmp_path / "out.csv"
    p = Pipeline("numbers", lambda: extract.from_csv(str(src), add_source=False), CSVLoader(str(out)),
                 schema=Schema([Column("n", "int")]), transforms=[T.where(lambda r: r["n"] % 2 == 0)], batch_size=100)
    report = p.run()
    assert report.loaded == 600 and report.dropped == 600
    assert out.read_text().splitlines()[1] == "2"


def test_sqlite_loader_upsert(tmp_path):
    loader = SQLiteLoader(str(tmp_path / "x.db"), "t", key=["id"])
    loader.open()
    loader.write([{"id": 1, "v": "a"}, {"id": 2, "v": "b"}])
    loader.write([{"id": 1, "v": "changed"}])
    rows = dict(loader.con.execute("SELECT id, v FROM t").fetchall())
    loader.close()
    assert rows == {1: "changed", 2: "b"}
