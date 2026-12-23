# Shared ETL infrastructure

This package contains domain-independent ETL helpers reused by the customer ETL
and intended for the future network ETL. It must not import from
`etl.customers` or `etl.network`.

## Modules

| Module      | Responsibility                                                                                                                                                                    |
| ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `config.py` | Project-wide paths: `PROJECT_ROOT` and `SQL_DIR`                                                                                                                                  |
| `db.py`     | Loads `.env`, resolves `DATABASE_URL`, creates SQLAlchemy engines, creates the target database if missing, and executes `sql/01_schema.sql` and `sql/02_seed.sql` for `--init-db` |
| `load.py`   | Generic DataFrame-to-PostgreSQL helpers: `to_py`, `quote_ident`, `insert_df` (with optional JSONB columns), and `upsert_df` (with `conflict_columns` and `exclude_from_update`)   |
| `issues.py` | `IssueCollector`: collects data-quality findings as JSON-serializable rows with `frame()` and `summary()` helpers                                                                 |

## Usage

```python
from etl.shared.db import get_engine, resolve_database_url
from etl.shared.issues import IssueCollector
from etl.shared.load import insert_df, upsert_df

engine = get_engine(resolve_database_url())
with engine.begin() as conn:
    upsert_df(conn, "schema.table", frame, ["id"])
```

`insert_df` and `upsert_df` use `psycopg2.extras.execute_values` with batches of
1000 rows. `insert_df` converts DataFrame values with `to_py` and serializes
columns listed in `json_columns` as JSON. `upsert_df` updates all non-conflict
columns unless they are listed in `exclude_from_update`.

## Boundaries

- Keep reusable, domain-agnostic infrastructure here.
- Keep domain constants, transformations, table loaders, and CLIs in
  `etl/customers` or `etl/network`.
- Do not add customer- or network-specific defaults or table names to this
  package.
