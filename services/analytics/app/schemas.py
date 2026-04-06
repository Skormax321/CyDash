from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Scope = Literal["whole_market", "compatible", "district", "district_compatible"]
PropertyKind = Literal["apartment", "house"]


class UnitInput(BaseModel):
    property_kind: PropertyKind
    city: str = Field(..., min_length=1)
    district: str = ""
    bedrooms: float | None = None
    is_studio: bool = False
    bathrooms: float | None = None
    area_m2: float = Field(..., gt=0)
    parking_covered: bool | None = None
    area_band_pct: float = Field(0.2, ge=0.05, le=0.5)


class SalesAnalyzeRequest(UnitInput):
    asking_price_eur: float = Field(..., gt=0)
    scope: Scope = "district_compatible"


class RentAnalyzeRequest(UnitInput):
    purchase_price_eur: float | None = Field(None, gt=0)
    monthly_rent_eur: float = Field(..., gt=0)
    scope: Scope = "district_compatible"


class VerdictRequest(BaseModel):
    sales: SalesAnalyzeRequest
    rent: RentAnalyzeRequest | None = None
