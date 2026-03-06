"""Skyscanner via RapidAPI adapter (secondary, optional)."""

import logging
import asyncio

import httpx

from config import settings
from db.models import FlightOffer
from scrapers.base import FlightScraper
from datetime import datetime

logger = logging.getLogger(__name__)

RAPIDAPI_HOST = "sky-scanner3.p.rapidapi.com"
BASE_URL = f"https://{RAPIDAPI_HOST}/flights"


class SkyscannerScraper(FlightScraper):
    source_name = "skyscanner"

    def _headers(self) -> dict:
        return {
            "X-RapidAPI-Key": settings.rapidapi_key,
            "X-RapidAPI-Host": RAPIDAPI_HOST,
        }

    async def is_available(self) -> bool:
        return bool(settings.rapidapi_key and settings.skyscanner_enabled)

    def _convert_to_cny(self, price: float, currency: str) -> float:
        if currency == "CNY":
            return price
        if currency == "EUR":
            return round(price * settings.eur_to_cny_rate, 2)
        if currency == "USD":
            return round(price * 7.25, 2)
        if currency == "GBP":
            return round(price * 9.15, 2)
        return round(price * settings.eur_to_cny_rate, 2)

    async def search_cheapest_dates(
        self, origin: str, destination: str, months_ahead: int = 6
    ) -> list[dict]:
        """Skyscanner doesn't have a direct cheapest-dates endpoint;
        return empty and rely on search_offers instead."""
        return []

    async def search_offers(
        self, origin: str, destination: str, departure_date: str
    ) -> list[FlightOffer]:
        """Search flights using Skyscanner's search-one-way endpoint."""
        if not await self.is_available():
            return []

        now = datetime.utcnow().isoformat()
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                # Create search session
                params = {
                    "fromEntityId": origin,
                    "toEntityId": destination,
                    "departDate": departure_date,
                    "currency": "CNY",
                    "market": "CN",
                    "locale": "zh-CN",
                }
                resp = await client.get(
                    f"{BASE_URL}/search-one-way",
                    headers=self._headers(),
                    params=params,
                )
                resp.raise_for_status()
                data = resp.json()

                offers = []
                itineraries = data.get("data", {}).get("itineraries", [])
                for itin in itineraries[:5]:
                    price_raw = itin.get("price", {}).get("raw", 0)
                    currency = "CNY"
                    if price_raw <= 0:
                        continue

                    legs = itin.get("legs", [])
                    if not legs:
                        continue
                    leg = legs[0]
                    segments = leg.get("segments", [])
                    stops = leg.get("stopCount", 0)
                    carrier = leg.get("carriers", {}).get("marketing", [{}])[0]

                    transit = []
                    for seg in segments[:-1]:
                        dest_info = seg.get("destination", {})
                        transit.append(dest_info.get("displayCode", ""))

                    offer = FlightOffer(
                        origin=origin,
                        destination=destination,
                        departure_date=departure_date,
                        price_original=price_raw,
                        currency_original=currency,
                        price_cny=self._convert_to_cny(price_raw, currency),
                        airline=carrier.get("name", "Unknown"),
                        airline_code=carrier.get("alternateId", ""),
                        flight_number="",
                        departure_time=leg.get("departure", ""),
                        arrival_time=leg.get("arrival", ""),
                        stops=stops,
                        transit_cities=str(transit),
                        duration=str(leg.get("durationInMinutes", 0)) + "m",
                        source=self.source_name,
                        fetched_at=now,
                    )
                    offers.append(offer)
                return offers
        except Exception as e:
            logger.warning(f"Skyscanner search {origin}->{destination}: {e}")
            return []
