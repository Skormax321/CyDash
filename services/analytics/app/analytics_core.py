"""
Peer filters, market scopes, KPIs, chart series.
"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
import pandas as pd

Scope = Literal["whole_market", "compatible", "district", "district_compatible"]


def _bedrooms_match(row: pd.Series, user_br: float | None, user_studio: bool) -> bool:
    if user_studio:
        return bool(row.get("is_studio") == 1)
    if user_br is None:
        return True
    r_br = row.get("bedrooms")
    if pd.isna(r_br):
        return False
    plus_min = row.get("bedrooms_plus_min")
    if pd.notna(plus_min) and plus_min is not None:
        return user_br >= float(plus_min)
    return float(r_br) == float(user_br)


def _bathrooms_match(row: pd.Series, user_baths: float | None, exact: bool = True) -> bool:
    if user_baths is None:
        return True
    r = row.get("bathrooms")
    if pd.isna(r):
        return True
    if exact:
        return float(r) == float(user_baths)
    return float(r) >= float(user_baths)


def _area_band(row: pd.Series, user_area: float, pct: float) -> bool:
    a = row.get("area_m2")
    if pd.isna(a) or not user_area or user_area <= 0:
        return True
    lo, hi = user_area * (1 - pct), user_area * (1 + pct)
    return lo <= float(a) <= hi


def _city_match(row: pd.Series, city: str) -> bool:
    if not city:
        return True
    return str(row.get("city", "")).strip().lower() == city.strip().lower()


def _district_match(row: pd.Series, district: str) -> bool:
    if not district:
        return True
    return str(row.get("district", "")).strip().lower() == district.strip().lower()


def filter_peers(
    df: pd.DataFrame,
    *,
    property_kind: str,
    city: str,
    district: str | None,
    bedrooms: float | None,
    is_studio: bool,
    bathrooms: float | None,
    area_m2: float,
    area_band_pct: float = 0.2,
    parking_covered: bool | None = None,
) -> pd.DataFrame:
    if df.empty:
        return df
    m = df["outlier_ok"] == 1 if "outlier_ok" in df.columns else pd.Series(True, index=df.index)
    m &= df["property_kind"].str.lower() == property_kind.lower()
    m &= df.apply(lambda r: _city_match(r, city), axis=1)
    m &= df.apply(lambda r: _bedrooms_match(r, bedrooms, is_studio), axis=1)
    m &= df.apply(lambda r: _bathrooms_match(r, bathrooms, exact=True), axis=1)
    m &= df.apply(lambda r: _area_band(r, area_m2, area_band_pct), axis=1)
    if parking_covered is True and "parking_covered" in df.columns:
        m &= df["parking_covered"].fillna(False).astype(bool)
    out = df.loc[m].copy()
    return out


def apply_scope(
    df: pd.DataFrame,
    scope: Scope,
    *,
    city: str,
    district: str,
    peers: pd.DataFrame,
) -> pd.DataFrame:
    if df.empty:
        return df
    base = df[df["outlier_ok"] == 1] if "outlier_ok" in df.columns else df
    city_m = base["city"].str.lower() == city.strip().lower()
    if scope == "whole_market":
        return base
    if scope == "compatible":
        return peers if not peers.empty else base.iloc[0:0]
    if scope == "district":
        if not district:
            return base[city_m]
        return base[city_m & (base["district"].str.lower() == district.strip().lower())]
    if scope == "district_compatible":
        if not district:
            return peers
        d = peers[peers["district"].str.lower() == district.strip().lower()]
        return d
    return base


def value_col_for_market(market: str) -> str:
    return "price_per_m2" if market == "sale" else "rent_per_m2_month"


def distribution_stats(series: pd.Series) -> dict[str, Any]:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return {
            "count": 0,
            "median": None,
            "p25": None,
            "p75": None,
            "p90": None,
            "mean": None,
            "min": None,
            "max": None,
        }
    return {
        "count": int(s.count()),
        "median": float(s.median()),
        "p25": float(s.quantile(0.25)),
        "p75": float(s.quantile(0.75)),
        "p90": float(s.quantile(0.90)),
        "mean": float(s.mean()),
        "min": float(s.min()),
        "max": float(s.max()),
    }


def percentile_rank(value: float, series: pd.Series) -> float | None:
    s = pd.to_numeric(series, errors="coerce").dropna().sort_values()
    if s.empty or pd.isna(value):
        return None
    return float((s < value).sum() / len(s))


def premium_vs_median(user_val: float, median: float | None) -> float | None:
    if median is None or median == 0 or pd.isna(user_val):
        return None
    return (user_val - median) / median * 100.0


def district_scatter_rows(
    df_peers: pd.DataFrame,
    value_col: str,
) -> list[dict[str, Any]]:
    """Per district: count of peers, median value_col."""
    if df_peers.empty or value_col not in df_peers.columns:
        return []
    rows = []
    for dist, g in df_peers.groupby(df_peers["district"].fillna("")):
        vc = pd.to_numeric(g[value_col], errors="coerce").dropna()
        if vc.empty:
            continue
        rows.append(
            {
                "district": str(dist) or "(unknown)",
                "listing_count": int(len(g)),
                "median_value": float(vc.median()),
            }
        )
    return sorted(rows, key=lambda x: x["district"])


def histogram_bins(series: pd.Series, bins: int = 25) -> dict[str, Any]:
    s = pd.to_numeric(series, errors="coerce").dropna().values
    if len(s) == 0:
        return {"counts": [], "edges": []}
    counts, edges = np.histogram(s, bins=bins)
    return {"counts": counts.tolist(), "edges": edges.tolist()}
