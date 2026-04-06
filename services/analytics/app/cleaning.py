"""
Bazaraki listing cleaning: prices (Cyprus thousands-dot notation), column repair, parsing.
Business rule: when multiple prices are concatenated, the first is treated as the advertised/discounted price.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

THOUSANDS_PATTERN = re.compile(r"\d{1,3}(?:\.\d{3})+")


def _normalize_price_string(raw: Any) -> str:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    s = str(raw).strip()
    s = s.replace("€", "").replace("EUR", "").replace("eur", "").strip()
    s = re.sub(r"\s+", "", s)
    return s


def extract_euro_amounts(s: str) -> list[int]:
    """
    Extract integer EUR amounts from messy strings.
    Primary: dot-separated thousands groups (e.g. 254.000, 1.650.000).
    Then: plain integers for small rents (750, 585) not captured above.
    """
    if not s:
        return []
    amounts: list[int] = []
    consumed = [False] * len(s)

    for m in THOUSANDS_PATTERN.finditer(s):
        grp = m.group(0)
        amounts.append(int(grp.replace(".", "")))
        for j in range(m.start(), m.end()):
            consumed[j] = True

    rest_parts: list[str] = []
    i = 0
    while i < len(s):
        if consumed[i]:
            i += 1
            continue
        if s[i].isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            chunk = s[i:j]
            if len(chunk) >= 2:
                rest_parts.append(chunk)
            i = j
        else:
            i += 1

    for part in rest_parts:
        val = int(part)
        if val > 0 and val not in amounts:
            amounts.append(val)

    if not amounts:
        digits = re.sub(r"[^\d]", "", s)
        if digits.isdigit() and int(digits) > 0:
            return [int(digits)]

    seen: set[int] = set()
    uniq: list[int] = []
    for a in amounts:
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    return uniq


def parse_sale_price(raw: Any) -> float | None:
    s = _normalize_price_string(raw)
    if not s:
        return None
    amounts = extract_euro_amounts(s)
    if not amounts:
        return None
    return float(amounts[0])


def parse_rent_price(raw: Any) -> float | None:
    s = _normalize_price_string(raw)
    if not s:
        return None
    amounts = extract_euro_amounts(s)
    if not amounts:
        return None
    return float(amounts[0])


def parse_area_m2(raw: Any) -> float | None:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    s = str(raw).strip()
    m = re.search(r"([\d]+[.,]?\d*)\s*m", s, re.I)
    if m:
        return float(m.group(1).replace(",", "."))
    if re.search(r"m²|m2", s, re.I):
        m2 = re.search(r"([\d]+[.,]?\d*)", s)
        if m2:
            return float(m2.group(1).replace(",", "."))
    return None


def looks_like_area_in_bathrooms(val: Any) -> bool:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return False
    s = str(val).strip()
    return bool(re.search(r"m²|m2|m\s*$", s, re.I)) or bool(re.match(r"^\d+\s*m", s, re.I))


def parse_bedrooms(raw: Any) -> tuple[int | None, bool, int | None]:
    """
    Returns (numeric bedrooms or None for studio, is_studio, min_for_plus e.g. 2 for '2+').
    """
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None, False, None
    s = str(raw).strip().lower()
    if "studio" in s:
        return 0, True, None
    m = re.match(r"^(\d+)\s*\+", s)
    if m:
        return int(m.group(1)), False, int(m.group(1))
    m = re.match(r"^(\d+)$", s)
    if m:
        return int(m.group(1)), False, None
    m = re.search(r"(\d+)", s)
    if m:
        return int(m.group(1)), False, None
    return None, False, None


def parse_bathrooms(raw: Any) -> tuple[float | None, int | None]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None, None
    if looks_like_area_in_bathrooms(raw):
        return None, None
    s = str(raw).strip().lower()
    m = re.match(r"^(\d+)\s*\+", s)
    plus_min = int(m.group(1)) if m else None
    m = re.search(r"(\d+(\.\d+)?)", s)
    if m:
        return float(m.group(1)), plus_min
    return None, plus_min


def parse_parking_flags(property_type: Any, market: str) -> tuple[bool | None, bool | None]:
    """
    covered: True if 'Covered' in sale context often means parking feature.
    allowed: rent Allowed/Not allowed.
    """
    if property_type is None or (isinstance(property_type, float) and pd.isna(property_type)):
        return None, None
    s = str(property_type).strip().lower()
    covered = None
    allowed = None
    if "covered" in s:
        covered = True
    if market == "rent":
        if "not allowed" in s or s == "no":
            allowed = False
        elif "allowed" in s:
            allowed = True
    return covered, allowed


def repair_row_misalignment(row: dict[str, Any], market: str) -> dict[str, Any]:
    """Fix area stuck in bathrooms, area/property_type swap."""
    b = row.get("bathrooms")
    a = row.get("area")
    pt = row.get("property_type")

    if looks_like_area_in_bathrooms(b):
        if a is None or (isinstance(a, str) and str(a).strip() in ("", "Not allowed", "Allowed", "Covered")):
            row["area"] = b
        row["bathrooms"] = None

    a_str = str(a).strip() if a is not None and not (isinstance(a, float) and pd.isna(a)) else ""
    pt_str = str(pt).strip() if pt is not None and not (isinstance(pt, float) and pd.isna(pt)) else ""

    if re.search(r"m²|m2", pt_str, re.I) and not re.search(r"m²|m2", a_str, re.I):
        row["area"] = pt
        row["property_type"] = a if a_str else None
    elif pt_str.lower() in ("not allowed", "allowed", "covered") and re.search(r"m²|m2", a_str, re.I):
        row["property_type"] = pt
        row["area"] = a
    elif a_str.lower() in ("not allowed", "allowed") and re.search(r"m²|m2", pt_str, re.I):
        row["area"] = pt
        row["property_type"] = a

    return row


def clean_sheet(
    df: pd.DataFrame,
    market: str,
    property_kind: str,
    etl_version: str,
) -> pd.DataFrame:
    expected = ["id", "title", "price", "bedrooms", "bathrooms", "area", "property_type", "city", "district", "url"]
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    for c in expected:
        if c not in df.columns:
            df[c] = None

    rows: list[dict[str, Any]] = []
    for idx, r in df.iterrows():
        row = {k: r.get(k) for k in expected}
        row = repair_row_misalignment(row, market)

        price_raw = row.get("price")
        if market == "sale":
            price_val = parse_sale_price(price_raw)
        else:
            price_val = parse_rent_price(price_raw)

        area_m2 = parse_area_m2(row.get("area"))
        br, is_studio, br_plus = parse_bedrooms(row.get("bedrooms"))
        baths, bath_plus = parse_bathrooms(row.get("bathrooms"))
        cov, allow = parse_parking_flags(row.get("property_type"), market)

        rows.append(
            {
                "source_row": int(idx) + 1,
                "market": market,
                "property_kind": property_kind,
                "listing_id": str(row.get("id", "")).strip(),
                "title": str(row.get("title", "") or "")[:500],
                "price_raw": str(price_raw) if price_raw is not None else "",
                "price_eur": price_val if market == "sale" else None,
                "rent_monthly_eur": price_val if market == "rent" else None,
                "bedrooms_raw": str(row.get("bedrooms", "") or ""),
                "bathrooms_raw": str(row.get("bathrooms", "") or ""),
                "bedrooms": br,
                "is_studio": 1 if is_studio else 0,
                "bedrooms_plus_min": br_plus,
                "bathrooms": baths,
                "bathrooms_plus_min": bath_plus,
                "area_m2": area_m2,
                "property_type_raw": str(row.get("property_type", "") or ""),
                "parking_covered": cov,
                "parking_allowed": allow,
                "city": str(row.get("city", "") or "").strip(),
                "district": str(row.get("district", "") or "").strip(),
                "url": str(row.get("url", "") or "").strip(),
                "etl_version": etl_version,
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return out

    out["price_per_m2"] = out.apply(
        lambda r: (r["price_eur"] / r["area_m2"]) if r["price_eur"] and r["area_m2"] and r["area_m2"] > 0 else None,
        axis=1,
    )
    out["rent_per_m2_month"] = out.apply(
        lambda r: (r["rent_monthly_eur"] / r["area_m2"])
        if r["rent_monthly_eur"] and r["area_m2"] and r["area_m2"] > 0
        else None,
        axis=1,
    )
    return out


def apply_outlier_mask(
    df: pd.DataFrame,
    value_col: str,
    group_cols: list[str],
) -> pd.Series:
    """True = keep row. Uses 1–99 percentile within market+property_kind+city when enough rows."""
    if df.empty or value_col not in df.columns:
        return pd.Series([True] * len(df), index=df.index)
    v = pd.to_numeric(df[value_col], errors="coerce")
    mask = v.notna()
    if mask.sum() < 20:
        return mask
    out = pd.Series(False, index=df.index)
    for _, part in df.loc[mask].groupby(group_cols if group_cols else [True] * len(group_cols)):
        vals = pd.to_numeric(part[value_col], errors="coerce").dropna()
        if len(vals) < 10:
            out.loc[part.index] = True
            continue
        lo, hi = vals.quantile(0.01), vals.quantile(0.99)
        sel = (v >= lo) & (v <= hi)
        out.loc[part.index] = sel.loc[part.index]
    return out.fillna(True)
