import pandas as pd

from app.analytics_core import apply_scope, filter_peers


def _sample_sale_df():
    return pd.DataFrame(
        {
            "outlier_ok": [1] * 6,
            "property_kind": ["apartment"] * 6,
            "city": ["Limassol"] * 6,
            "district": ["A", "A", "B", "B", "B", "B"],
            "bedrooms": [2.0, 2.0, 2.0, 2.0, 3.0, 2.0],
            "is_studio": [0] * 6,
            "bedrooms_plus_min": [None] * 6,
            "bathrooms": [2.0] * 6,
            "bathrooms_plus_min": [None] * 6,
            "area_m2": [80, 82, 90, 100, 85, 84],
            "parking_covered": [None] * 6,
            "price_per_m2": [3000, 3100, 2900, 2800, 3200, 3050],
        }
    )


def test_filter_peers_city_beds_area():
    df = _sample_sale_df()
    peers = filter_peers(
        df,
        property_kind="apartment",
        city="Limassol",
        district=None,
        bedrooms=2.0,
        is_studio=False,
        bathrooms=2.0,
        area_m2=85.0,
        area_band_pct=0.2,
        parking_covered=None,
    )
    assert len(peers) == 5


def test_apply_scope_district():
    df = _sample_sale_df()
    peers = filter_peers(
        df,
        property_kind="apartment",
        city="Limassol",
        district=None,
        bedrooms=2.0,
        is_studio=False,
        bathrooms=2.0,
        area_m2=85.0,
        area_band_pct=0.2,
        parking_covered=None,
    )
    scoped = apply_scope(df, "district", city="Limassol", district="A", peers=peers)
    assert len(scoped) == 2
    assert set(scoped["district"].tolist()) == {"A"}
