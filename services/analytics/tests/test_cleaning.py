import pandas as pd

from app.cleaning import (
    clean_sheet,
    extract_euro_amounts,
    parse_sale_price,
    parse_rent_price,
)


def test_extract_concatenated_sale_prices():
    assert extract_euro_amounts("254.000299.999") == [254_000, 299_999]
    assert parse_sale_price("254.000299.999") == 254_000.0
    assert parse_sale_price("325.000") == 325_000.0


def test_extract_million_range():
    amounts = extract_euro_amounts("1.650.0001.963.000")
    assert amounts[0] == 1_650_000
    assert parse_sale_price("1.650.0001.963.000") == 1_650_000.0


def test_rent_prices():
    assert parse_rent_price("1.5001.600") == 1500.0
    assert parse_rent_price("750") == 750.0
    assert parse_rent_price("3.700") == 3700.0


def test_bathroom_has_area_shift():
    rows = [
        {
            "id": 1,
            "title": "x",
            "price": "350.000390.000",
            "bedrooms": "2",
            "bathrooms": "99 m²",
            "area": None,
            "property_type": "",
            "city": "Limassol",
            "district": "A",
            "url": "",
        }
    ]
    df = pd.DataFrame(rows)
    out = clean_sheet(df, "sale", "apartment", "t")
    assert out.iloc[0]["area_m2"] == 99.0


def test_area_property_swap_rent():
    rows = [
        {
            "id": 1,
            "title": "Studio",
            "price": "1500",
            "bedrooms": "Studio",
            "bathrooms": "1",
            "area": "Not allowed",
            "property_type": "45 m²",
            "city": "Limassol",
            "district": "H",
            "url": "",
        }
    ]
    df = pd.DataFrame(rows)
    out = clean_sheet(df, "rent", "apartment", "t")
    row = out.iloc[0]
    assert row["area_m2"] == 45.0
