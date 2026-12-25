# etl-pipeline-kit

![tests](https://github.com/Laskenta-Technologies-Limited/etl-pipeline-kit/actions/workflows/ci.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

Small, dependency free ETL pipelines for real world business data. Declare a schema, chain transforms, load into SQLite or files, and get a clear report of what was loaded, what was rejected and why.

Not every data job needs Airflow and Spark. Most businesses have messy spreadsheets and POS exports from a few branches. This kit turns them into a clean, queryable warehouse with a script you can schedule on any server.

Built by [Laskenta Technologies Limited](https://laskentatech.pro).

## Features

* **Extract** from CSV (single file or glob), JSON, JSON lines, SQLite or an HTTP JSON API
* **Validate** with a declarative `Schema`: types (int, float, date, bool), required fields, defaults, min and max, allowed values, regex patterns, uniqueness, column renames and normalisers
* **Understands local formats:** `₦1,200.50`, `NGN 3500`, dates like `05/03/2026` or `5 Mar 2026`
* **Quarantine** every rejected record with its reasons in a JSON lines file, nothing disappears silently
* **Transform** with composable helpers: `rename`, `derive`, `map_values`, `where`, `dedupe`, `keep`, `drop`
* **Load** into SQLite with **upserts**, so reruns never create duplicates, or into CSV and JSON lines
* **Batching** for large files, run history log and a reject rate alarm

## Quick start

```bash
git clone https://github.com/Laskenta-Technologies-Limited/etl-pipeline-kit.git
cd etl-pipeline-kit
python examples/make_raw_sales.py     # messy exports from Lagos, Abuja and Port Harcourt branches
python examples/sales_pipeline.py
```

```
[branch_sales] success: extracted 1224, loaded 1155, rejected 69 in 0.04s.
Top issues: receipt_no (24), unit_price (20), quantity (19), sale_date (7)

Revenue by branch and month:
  Abuja Wuse         2026-01  ₦  5,614,000.00  (129 receipts)
  Lagos Ikeja        2026-01  ₦  5,153,100.00  (129 receipts)
  Port Harcourt GRA  2026-01  ₦  5,599,400.00  (138 receipts)
  ...
```

Look in `data/quarantine/branch_sales.jsonl` to see each bad row and the exact problem (negative quantity, `N/A` price, impossible date, duplicate receipt).

## Write your own pipeline

```python
from etlkit import Pipeline, Schema, Column, SQLiteLoader, extract, transform as T

schema = Schema([
    Column("customer_id", "int", source="Customer ID", unique=True),
    Column("email", pattern=r"[^@]+@[^@]+\.[a-z]+", normalise=str.lower),
    Column("joined", "date", source="Join Date"),
    Column("plan", allowed=["basic", "pro"], normalise=str.lower),
    Column("monthly_fee", "float", min=0),
])

pipeline = Pipeline(
    name="customers",
    extract=lambda: extract.from_csv("exports/customers_*.csv"),
    schema=schema,
    transforms=[T.derive("annual_fee", lambda r: r["monthly_fee"] * 12)],
    load=SQLiteLoader("warehouse.db", "customers", key=["customer_id"]),
    quarantine_path="quarantine/customers.jsonl",
)
print(pipeline.run().summary())
```

## Schedule it

Windows Task Scheduler, cron or a systemd timer can run the script daily. Because loads are upserts, running twice is safe.

```
0 2 * * * cd /opt/etl && python examples/sales_pipeline.py >> etl.log 2>&1
```

## Tests

```bash
pip install pytest
pytest -q
```

## Need a data platform?

Laskenta Technologies builds data pipelines, dashboards and AI systems for businesses. support@laskentatech.pro

## License

MIT, Copyright 2026 Laskenta Technologies Limited. Stars help other data engineers find this.
