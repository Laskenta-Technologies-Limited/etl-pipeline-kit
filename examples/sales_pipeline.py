"""Load three branches' messy POS exports into a clean SQLite warehouse.

    python examples/make_raw_sales.py
    python examples/sales_pipeline.py
"""

import logging
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from etlkit import Column, Pipeline, Schema, SQLiteLoader, extract, transform as T  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def build_pipeline(raw_glob=None, db=None, quarantine=None, history=None):
    schema = Schema([
        Column("receipt_no", source="Receipt No", pattern=r"[A-Z]{2,3}-\d{5}", unique=True),
        Column("sale_date", "date", source="Date"),
        Column("branch", source="Branch", normalise=str.upper),
        Column("sku", source="SKU", pattern=r"SKU-\d{3}"),
        Column("product", source="Product"),
        Column("quantity", "int", source="Qty", min=1, max=500),
        Column("unit_price", "float", source="Unit Price", min=1),
        Column("payment_method", source="Payment", normalise=str.lower, allowed=["cash", "pos", "transfer"]),
        Column("cashier", source="Cashier", required=False, default="unknown"),
    ])
    transforms = [
        T.map_values("branch", {"LOS": "Lagos Ikeja", "ABJ": "Abuja Wuse", "PH": "Port Harcourt GRA"}),
        T.derive("revenue", lambda r: round(r["quantity"] * r["unit_price"], 2)),
        T.derive("month", lambda r: r["sale_date"].strftime("%Y-%m")),
    ]
    return Pipeline(
        name="branch_sales",
        extract=lambda: extract.from_csv(raw_glob or os.path.join(ROOT, "data", "raw", "*.csv"), add_source=False),
        schema=schema,
        transforms=transforms,
        load=SQLiteLoader(db or os.path.join(ROOT, "data", "warehouse.db"), "sales", key=["receipt_no"]),
        quarantine_path=quarantine or os.path.join(ROOT, "data", "quarantine", "branch_sales.jsonl"),
        history_path=history or os.path.join(ROOT, "data", "run_history.jsonl"),
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    report = build_pipeline().run()
    print("\n" + report.summary())
    con = sqlite3.connect(os.path.join(ROOT, "data", "warehouse.db"))
    print("\nRevenue by branch and month:")
    for row in con.execute("SELECT branch, month, SUM(revenue), COUNT(*) FROM sales GROUP BY 1, 2 ORDER BY 1, 2"):
        print(f"  {row[0]:<18} {row[1]}  ₦{row[2]:>14,.2f}  ({row[3]} receipts)")
