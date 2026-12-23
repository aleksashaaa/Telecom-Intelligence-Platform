"""Generic PostgreSQL insert and upsert helpers."""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

import numpy as np
import pandas as pd
from psycopg2.extras import Json, execute_values
from sqlalchemy.engine import Connection


def to_py(value: Any) -> Any: #convert types
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, (dt.datetime, dt.date)):
        return value
    return value


def quote_ident(name: str) -> str:
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


def insert_df(conn: Connection, table: str, frame: pd.DataFrame, json_columns: tuple[str, ...] = (),) -> int:
    if frame.empty:
        return 0
    columns = list(frame.columns)
    column_sql = ", ".join(quote_ident(column) for column in columns)
    sql = f"INSERT INTO {table} ({column_sql}) VALUES %s"
    rows: list[tuple[Any, ...]] = []
    for row in frame.itertuples(index=False, name=None):
        values = []
        for column, value in zip(columns, row):
            values.append(Json(value) if column in json_columns else to_py(value))
        rows.append(tuple(values))
    with conn.connection.cursor() as cursor:
        execute_values(cursor, sql, rows, page_size=1000)
    return len(rows)


def upsert_df(
    conn: Connection,
    table: str,
    frame: pd.DataFrame,
    conflict_columns: list[str],
    exclude_from_update: tuple[str, ...] = (),
    json_columns: tuple[str, ...] = (),
) -> int:
    if frame.empty:
        return 0
    columns = list(frame.columns)
    column_sql = ", ".join(quote_ident(column) for column in columns)
    conflict_sql = ", ".join(quote_ident(column) for column in conflict_columns)
    update_columns = [
        column
        for column in columns
        if column not in conflict_columns and column not in exclude_from_update
    ]
    if update_columns:
        action = "DO UPDATE SET " + ", ".join(
            f"{quote_ident(column)} = EXCLUDED.{quote_ident(column)}"
            for column in update_columns
        )
    else:
        action = "DO NOTHING"
    sql = (
        f"INSERT INTO {table} ({column_sql}) VALUES %s "
        f"ON CONFLICT ({conflict_sql}) {action}"
    )
    json_columns_set = set(json_columns)
    rows = [
        tuple(
            Json(value) if column in json_columns_set else to_py(value)
            for column, value in zip(columns, row)
        )
        for row in frame.itertuples(index=False, name=None)
    ]
    with conn.connection.cursor() as cursor:
        execute_values(cursor, sql, rows, page_size=1000)
    return len(rows)
