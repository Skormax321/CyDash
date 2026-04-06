from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);

CREATE TABLE IF NOT EXISTS listings_sale (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id TEXT,
  source_row INTEGER,
  market TEXT,
  property_kind TEXT,
  title TEXT,
  price_raw TEXT,
  price_eur REAL,
  bedrooms_raw TEXT,
  bathrooms_raw TEXT,
  bedrooms REAL,
  is_studio INTEGER,
  bedrooms_plus_min REAL,
  bathrooms REAL,
  bathrooms_plus_min REAL,
  area_m2 REAL,
  property_type_raw TEXT,
  parking_covered INTEGER,
  parking_allowed INTEGER,
  city TEXT,
  district TEXT,
  url TEXT,
  price_per_m2 REAL,
  etl_version TEXT,
  outlier_ok INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS listings_rent (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id TEXT,
  source_row INTEGER,
  market TEXT,
  property_kind TEXT,
  title TEXT,
  price_raw TEXT,
  rent_monthly_eur REAL,
  bedrooms_raw TEXT,
  bathrooms_raw TEXT,
  bedrooms REAL,
  is_studio INTEGER,
  bedrooms_plus_min REAL,
  bathrooms REAL,
  bathrooms_plus_min REAL,
  area_m2 REAL,
  property_type_raw TEXT,
  parking_covered INTEGER,
  parking_allowed INTEGER,
  city TEXT,
  district TEXT,
  url TEXT,
  rent_per_m2_month REAL,
  etl_version TEXT,
  outlier_ok INTEGER DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_sale_city_district ON listings_sale(city, district);
CREATE INDEX IF NOT EXISTS idx_rent_city_district ON listings_rent(city, district);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def replace_table(
    conn: sqlite3.Connection,
    table: str,
    df: pd.DataFrame,
) -> None:
    conn.execute(f"DELETE FROM {table}")
    if df.empty:
        conn.commit()
        return
    df2 = df.copy()
    for c in df2.columns:
        if df2[c].dtype == bool:
            df2[c] = df2[c].astype("Int64").fillna(pd.NA).astype(object)
    df2.to_sql(table, conn, if_exists="append", index=False)
    conn.commit()


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    conn.commit()


def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    cur = conn.execute("SELECT value FROM meta WHERE key=?", (key,))
    row = cur.fetchone()
    if row is None:
        return default
    return row[0]


def load_sales_df(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM listings_sale", conn)


def load_rent_df(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM listings_rent", conn)
