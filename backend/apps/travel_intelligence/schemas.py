from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ExtractedBusinessContactSchema(BaseModel):
    """Public business contact fields extracted strictly from advertisement text."""

    company_name: str | None = None
    contact_person: str | None = None
    phone: str | None = None
    whatsapp: str | None = None
    email: str | None = None
    website: str | None = None
    address: str | None = None
    social_profile_url: str | None = None
    evidence_text: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class ExtractedItineraryDaySchema(BaseModel):
    day_number: int = Field(ge=1)
    calendar_date: date | None = None
    from_city: str = ""
    to_city: str = ""
    summary: str = ""


class ExtractedItineraryNightSchema(BaseModel):
    night_number: int = Field(ge=1)
    city_name: str = ""
    accommodation_status: Literal[
        "CONFIRMED_OVERNIGHT",
        "POSSIBLE_OVERNIGHT",
        "NO_OVERNIGHT",
        "UNKNOWN",
    ] = "UNKNOWN"
    evidence_text: str = ""


class FieldEvidenceSchema(BaseModel):
    field_name: str
    extracted_value: str
    evidence_text: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class TravelAdExtractionSchema(BaseModel):
    """
    Canonical Pydantic schema for LLM structured outputs.
    Missing values MUST remain null/None or UNKNOWN—never fabricated.
    """

    business_contact: ExtractedBusinessContactSchema | None = None
    package_name: str | None = None
    origin_city: str | None = None
    destination_city: str | None = None
    route: list[str] = Field(default_factory=list)
    departure_date: date | None = None
    return_date: date | None = None
    duration_days: int | None = Field(default=None, ge=1)
    duration_nights: int | None = Field(default=None, ge=0)
    group_size: int | None = Field(default=None, ge=1)
    package_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = None
    transport_details: str | None = None
    itinerary_days: list[ExtractedItineraryDaySchema] = Field(default_factory=list)
    itinerary_nights: list[ExtractedItineraryNightSchema] = Field(default_factory=list)
    field_evidences: list[FieldEvidenceSchema] = Field(default_factory=list)

    @field_validator("route", mode="before")
    @classmethod
    def clean_route(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            return []
        return [str(city).strip() for city in v if str(city).strip()]
