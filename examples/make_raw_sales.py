"""Generate messy point of sale exports from three branches, the kind of files real businesses send.

    python examples/make_raw_sales.py
"""

import csv
import random
from pathlib import Path

BRANCH_FORMATS = {
    "lagos_ikeja": {"date": "%Y-%m-%d", "branch": "LOS"},
    "abuja_wuse": {"date": "%d/%m/%Y", "branch": "ABJ"},
    "ph_gra": {"date": "%d %b %Y", "branch": "PH"},
}
PRODUCTS = [("SKU-100", "Indomie Carton", 9800), ("SKU-101", "Peak Milk Tin", 1250), ("SKU-102", "Golden Penny Rice 5kg", 12500),
            ("SKU-103", "Dangote Sugar 1kg", 1900), ("SKU-104", "Kings Oil 3L", 8700), ("SKU-105", "Milo 500g", 3600)]


def main(out_dir=None, rows_per_branch=400, seed=11):
    import datetime as dt
    rng = random.Random(seed)
    out = Path(out_dir or Path(__file__).resolve().parent.parent / "data" / "raw")
    out.mkdir(parents=True, exist_ok=True)
    for name, fmt in BRANCH_FORMATS.items():
        rows = []
        for i in range(rows_per_branch):
            sku, product, price = rng.choice(PRODUCTS)
            day = dt.date(2026, 1, 1) + dt.timedelta(days=rng.randint(0, 89))
            qty = rng.randint(1, 12)
            row = {
                "Receipt No": f"{fmt['branch']}-{i:05d}",
                "Date": day.strftime(fmt["date"]),
                "Branch": rng.choice([fmt["branch"], fmt["branch"].lower(), f" {fmt['branch']} "]),
                "SKU": sku,
                "Product": product,
                "Qty": str(qty),
                "Unit Price": rng.choice([f"₦{price:,}", str(price), f"NGN {price}"]),
                "Payment": rng.choice(["cash", "POS", "transfer", "Transfer", "pos"]),
                "Cashier": rng.choice(["Ada", "Musa", "Tari", "Bayo"]),
            }
            r = rng.random()
            if r < 0.02:
                row["Qty"] = "-3"
            elif r < 0.04:
                row["Unit Price"] = "N/A"
            elif r < 0.05:
                row["Date"] = "32/13/2026"
            rows.append(row)
        rows += rng.sample(rows, 8)  # duplicate receipts from double exports
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    print(f"Wrote raw exports to {out}")


if __name__ == "__main__":
    main()
