"""Pydantic models for data validation and serialization."""

from datetime import datetime
from pydantic import BaseModel, Field


class Destination(BaseModel):
    iata_code: str
    city_name: str
    city_name_zh: str = ""
    country: str
    region: str
    is_direct: bool = False
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class FlightOffer(BaseModel):
    id: int | None = None
    origin: str
    destination: str
    departure_date: str
    price_original: float
    currency_original: str
    price_cny: float
    airline: str
    airline_code: str = ""
    flight_number: str = ""
    departure_time: str = ""
    arrival_time: str = ""
    stops: int = 0
    transit_cities: str = "[]"
    duration: str = ""
    source: str
    fetched_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class ScrapeJob(BaseModel):
    id: int | None = None
    started_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: str | None = None
    status: str = "running"
    total_destinations: int = 0
    processed_destinations: int = 0
    total_offers_found: int = 0
    error_message: str = ""
