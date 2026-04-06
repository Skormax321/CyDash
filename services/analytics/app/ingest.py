from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.cleaning import apply_outlier_mask, clean_sheet
from app.config import Settings
from app.db import connect, init_db, replace_table, set_meta


SHEETS = {
    ("sale", "apartment"): "sale_march_aparts",
    ("sale", "house"): "houses_sale_march",
    ("rent", "apartment"): "rent_aparts_march",
    ("rent", "house"): "houses_rent_march",
}


def read_excel_all(path: Path) -> dict[str, pd.DataFrame]:
    xl = pd.ExcelFile(path, engine="openpyxl")
    return {name: xl.parse(name) for name in xl.sheet_names}


def prepare_dataframe(df: pd.DataFrame, market: str, kind: str, etl_version: str) -> pd.DataFrame:
    cleaned = clean_sheet(df, market=market, property_kind=kind, etl_version=etl_version)
    if cleaned.empty:
        return cleaned
    vcol = "price_per_m2" if market == "sale" else "rent_per_m2_month"
    mask = apply_outlier_mask(cleaned, vcol, ["city"])
    cleaned = cleaned.copy()
    cleaned["outlier_ok"] = mask.astype(int)
    for col in ("parking_covered", "parking_allowed"):
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].apply(lambda x: int(x) if x is True else (0 if x is False else None))
    return cleaned


def ingest_from_path(path: Path, settings: Settings) -> dict[str, int]:
    conn = connect(settings.database_path)
    init_db(conn)
    sheets = read_excel_all(path)
    counts: dict[str, int] = {}
    sale_parts: list[pd.DataFrame] = []
    rent_parts: list[pd.DataFrame] = []

    for (market, kind), sheet_name in SHEETS.items():
        if sheet_name not in sheets:
            continue
        df = sheets[sheet_name]
        c = prepare_dataframe(df, market, kind, settings.etl_version)
        counts[sheet_name] = len(c)
        if market == "sale":
            sale_parts.append(c)
        else:
            rent_parts.append(c)

    sale_df = pd.concat(sale_parts, ignore_index=True) if sale_parts else pd.DataFrame()
    rent_df = pd.concat(rent_parts, ignore_index=True) if rent_parts else pd.DataFrame()

    sale_cols = [
        "listing_id",
        "source_row",
        "market",
        "property_kind",
        "title",
        "price_raw",
        "price_eur",
        "bedrooms_raw",
        "bathrooms_raw",
        "bedrooms",
        "is_studio",
        "bedrooms_plus_min",
        "bathrooms",
        "bathrooms_plus_min",
        "area_m2",
        "property_type_raw",
        "parking_covered",
        "parking_allowed",
        "city",
        "district",
        "url",
        "price_per_m2",
        "etl_version",
        "outlier_ok",
    ]
    rent_cols = [
        "listing_id",
        "source_row",
        "market",
        "property_kind",
        "title",
        "price_raw",
        "rent_monthly_eur",
        "bedrooms_raw",
        "bathrooms_raw",
        "bedrooms",
        "is_studio",
        "bedrooms_plus_min",
        "bathrooms",
        "bathrooms_plus_min",
        "area_m2",
        "property_type_raw",
        "parking_covered",
        "parking_allowed",
        "city",
        "district",
        "url",
        "rent_per_m2_month",
        "etl_version",
        "outlier_ok",
    ]
    if not sale_df.empty:
        sale_df = sale_df[[c for c in sale_cols if c in sale_df.columns]]
    if not rent_df.empty:
        rent_df = rent_df[[c for c in rent_cols if c in rent_df.columns]]

    replace_table(conn, "listings_sale", sale_df)
    replace_table(conn, "listings_rent", rent_df)
    set_meta(conn, "synced_at", datetime.now(timezone.utc).isoformat())
    set_meta(conn, "etl_version", settings.etl_version)
    set_meta(conn, "source_file", str(path))
    conn.close()
    return counts
