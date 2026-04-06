from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.analytics_core import (
    apply_scope,
    distribution_stats,
    district_scatter_rows,
    filter_peers,
    histogram_bins,
    percentile_rank,
    premium_vs_median,
    value_col_for_market,
)
from app.config import Settings, get_settings
from app.db import connect, get_meta, init_db, load_rent_df, load_sales_df
from app.drive_sync import download_drive_file
from app.ingest import ingest_from_path
from app.schemas import RentAnalyzeRequest, SalesAnalyzeRequest, VerdictRequest

app = FastAPI(title="Cyprus Bazaraki Analytics", version="1.0.0")


def verify_secret(
    authorization: str | None = Header(None),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.api_secret:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.api_secret:
        raise HTTPException(status_code=401, detail="Invalid token")


@app.on_event("startup")
def startup() -> None:
    settings = get_settings()
    conn = connect(settings.database_path)
    init_db(conn)
    conn.close()


@app.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict:
    conn = connect(settings.database_path)
    synced = get_meta(conn, "synced_at")
    conn.close()
    return {"ok": True, "synced_at": synced}


def _load_frames(settings: Settings) -> tuple[pd.DataFrame, pd.DataFrame]:
    conn = connect(settings.database_path)
    sale = load_sales_df(conn)
    rent = load_rent_df(conn)
    conn.close()
    return sale, rent


def run_sales_analysis(settings: Settings, req: SalesAnalyzeRequest) -> dict:
    sale, _ = _load_frames(settings)
    return _analyze_market("sale", sale, req, req.asking_price_eur / req.area_m2, req.asking_price_eur, None)


def run_rent_analysis(settings: Settings, req: RentAnalyzeRequest) -> dict:
    _, rent = _load_frames(settings)
    user_rpm = req.monthly_rent_eur / req.area_m2
    return _analyze_market(
        "rent",
        rent,
        req,
        user_rpm,
        None,
        req.monthly_rent_eur,
    )


def _analyze_market(
    market: str,
    df: pd.DataFrame,
    req: SalesAnalyzeRequest | RentAnalyzeRequest,
    user_value_per_m2: float,
    asking_price_eur: float | None,
    monthly_rent_eur: float | None,
) -> dict:
    pk = req.property_kind
    sdf = df[df["property_kind"].str.lower() == pk.lower()].copy()
    out_ok = sdf["outlier_ok"] == 1 if "outlier_ok" in sdf.columns else pd.Series(True, index=sdf.index)
    total_market = int(out_ok.sum())

    peers = filter_peers(
        sdf,
        property_kind=pk,
        city=req.city,
        district=req.district or None,
        bedrooms=req.bedrooms,
        is_studio=req.is_studio,
        bathrooms=req.bathrooms,
        area_m2=req.area_m2,
        area_band_pct=req.area_band_pct,
        parking_covered=req.parking_covered,
    )
    scoped = apply_scope(sdf, req.scope, city=req.city, district=req.district, peers=peers)

    vc = value_col_for_market(market)
    scatter_source = filter_peers(
        sdf,
        property_kind=pk,
        city=req.city,
        district=None,
        bedrooms=req.bedrooms,
        is_studio=req.is_studio,
        bathrooms=req.bathrooms,
        area_m2=req.area_m2,
        area_band_pct=req.area_band_pct,
        parking_covered=req.parking_covered,
    )
    scatter = district_scatter_rows(scatter_source, vc)
    for row in scatter:
        row["highlight"] = bool(
            req.district and req.district.strip().lower() == row["district"].strip().lower()
        )

    series = pd.to_numeric(scoped[vc], errors="coerce").dropna()
    stats = distribution_stats(series)
    hist = histogram_bins(series, bins=25)
    pct = percentile_rank(user_value_per_m2, series)
    prem = premium_vs_median(user_value_per_m2, stats.get("median"))

    p25, p75 = stats.get("p25"), stats.get("p75")
    bracket_low = p25 * req.area_m2 if p25 is not None else None
    bracket_high = p75 * req.area_m2 if p75 is not None else None

    dist_peers = (
        len(peers[peers["district"].str.lower() == req.district.strip().lower()])
        if req.district
        else len(peers)
    )

    warnings: list[str] = []
    if stats["count"] < 10:
        warnings.append("Low peer count in this scope; interpret ranges with caution.")
    if peers.empty:
        warnings.append("No strictly compatible peers found; check city/bedrooms/area band.")

    kpis: dict = {
        "total_listings_market": total_market,
        "compatible_listings": int(len(peers)),
        "scoped_listings": stats["count"],
        "district_compatible_listings": dist_peers,
        "premium_vs_scoped_median_pct": prem,
        "percentile_rank": pct,
        "bracket_price_low_eur": bracket_low,
        "bracket_price_high_eur": bracket_high,
    }

    if asking_price_eur is not None:
        kpis["asking_price_eur"] = asking_price_eur
        kpis["user_price_per_m2"] = user_value_per_m2
    if monthly_rent_eur is not None:
        kpis["monthly_rent_eur"] = monthly_rent_eur
        kpis["user_rent_per_m2_month"] = user_value_per_m2

    gross = None
    if (
        market == "rent"
        and getattr(req, "purchase_price_eur", None)
        and req.purchase_price_eur
        and monthly_rent_eur
    ):
        gross = float(monthly_rent_eur * 12 / req.purchase_price_eur * 100.0)
        kpis["gross_yield_pct"] = gross
        med = stats.get("median")
        if med:
            kpis["implied_gross_yield_at_median_rent_pct"] = float(
                med * 12 * req.area_m2 / req.purchase_price_eur * 100.0
            )

    return {
        "market": market,
        "scope": req.scope,
        "value_metric": vc,
        "user_value_per_m2": user_value_per_m2,
        "kpis": kpis,
        "stats": stats,
        "histogram": hist,
        "scatter_districts": scatter,
        "warnings": warnings,
    }


@app.post("/analyze/sales")
def analyze_sales(
    req: SalesAnalyzeRequest,
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_secret),
) -> dict:
    return run_sales_analysis(settings, req)


@app.post("/analyze/rent")
def analyze_rent(
    req: RentAnalyzeRequest,
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_secret),
) -> dict:
    return run_rent_analysis(settings, req)


@app.post("/analyze/verdict")
def analyze_verdict(
    req: VerdictRequest,
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_secret),
) -> dict:
    sale_res = run_sales_analysis(settings, req.sales)
    rent_res = run_rent_analysis(settings, req.rent) if req.rent else None

    prem = sale_res["kpis"].get("premium_vs_scoped_median_pct")
    verdict = "fair"
    if prem is not None:
        if prem > 12:
            verdict = "overpriced"
        elif prem < -12:
            verdict = "underpriced"
    note: list[str] = []
    ppm = sale_res["kpis"].get("user_price_per_m2")
    med = sale_res["stats"].get("median")
    if ppm is not None and med is not None:
        note.append(f"Sale €/m² is {ppm:.0f} vs scoped median {med:.0f}.")
    note.extend(sale_res.get("warnings") or [])

    return {
        "verdict": verdict,
        "summary_lines": note,
        "sales": sale_res,
        "rent": rent_res,
    }


@app.post("/sync")
def sync(
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_secret),
) -> dict:
    tmp: Path | None = None
    try:
        if settings.local_xlsx_path.strip() and Path(settings.local_xlsx_path).exists():
            path = Path(settings.local_xlsx_path)
        elif settings.google_service_account_json:
            tmp = Path(tempfile.mkstemp(suffix=".xlsx")[1])
            download_drive_file(settings, tmp)
            path = tmp
        else:
            raise HTTPException(
                status_code=400,
                detail="Set LOCAL_XLSX_PATH or Google Drive credentials + file id",
            )
        counts = ingest_from_path(path, settings)
        return {"ok": True, "sheets": counts}
    finally:
        if tmp and tmp.exists():
            tmp.unlink(missing_ok=True)


def _cors_origins(s: str) -> list[str]:
    if s == "*":
        return ["*"]
    return [x.strip() for x in s.split(",") if x.strip()]


_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(_settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
