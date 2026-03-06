"""Amadeus API adapter for flight price data."""

import logging
from datetime import datetime, timedelta

from amadeus import Client, ResponseError

from config import settings
from db.models import FlightOffer
from scrapers.base import FlightScraper

logger = logging.getLogger(__name__)


class AmadeusScraper(FlightScraper):
    source_name = "amadeus"

    def __init__(self):
        self._client: Client | None = None

    def _get_client(self) -> Client:
        if self._client is None:
            self._client = Client(
                client_id=settings.amadeus_client_id,
                client_secret=settings.amadeus_client_secret,
                hostname=settings.amadeus_hostname,
                logger=logger,
            )
        return self._client

    async def is_available(self) -> bool:
        if not settings.amadeus_client_id or not settings.amadeus_client_secret:
            return False
        try:
            self._get_client()
            return True
        except Exception:
            return False

    def _convert_to_cny(self, price: float, currency: str) -> float:
        if currency == "CNY":
            return price
        if currency == "EUR":
            return round(price * settings.eur_to_cny_rate, 2)
        # Rough fallback for USD
        if currency == "USD":
            return round(price * 7.25, 2)
        # Default: treat as EUR
        return round(price * settings.eur_to_cny_rate, 2)

    def _sample_dates(self, months_ahead: int) -> list[str]:
        """Generate one representative Saturday per month for the next N months.

        The Flight Cheapest Dates endpoint is unavailable on the Amadeus test
        tier (returns 500 for every route). Instead we probe a fixed set of
        dates spread across the search window using flight-offers directly.
        """
        dates = []
        today = datetime.utcnow().date()
        for m in range(1, months_ahead + 1):
            # First day of that calendar month
            target = (today.replace(day=1) + timedelta(days=32 * m)).replace(day=1)
            # Advance to the first Saturday of that month (weekday 5)
            days_to_saturday = (5 - target.weekday()) % 7
            saturday = target + timedelta(days=days_to_saturday)
            dates.append(saturday.isoformat())
        return dates

    async def search_cheapest_dates(
        self, origin: str, destination: str, months_ahead: int = 6
    ) -> list[dict]:
        """Return one candidate date per month across the search window.

        The Amadeus /v1/shopping/flight-dates endpoint is restricted on the
        test environment. We fall back to locally-generated sample dates so
        the orchestrator can proceed to flight-offers lookups.
        """
        return [{"date": d, "price": 0, "currency": "EUR"}
                for d in self._sample_dates(months_ahead)]

    async def search_offers(
        self, origin: str, destination: str, departure_date: str
    ) -> list[FlightOffer]:
        """Use Flight Offers Search for detailed offers on a specific date."""
        client = self._get_client()
        now = datetime.utcnow().isoformat()

        try:
            response = client.shopping.flight_offers_search.get(
                originLocationCode=origin,
                destinationLocationCode=destination,
                departureDate=departure_date,
                adults=1,
                max=5,
                currencyCode="EUR",
            )

            offers = []
            for item in response.data:
                price = float(item.get("price", {}).get("total", 0))
                currency = item.get("price", {}).get("currency", "EUR")
                if price <= 0:
                    continue

                # Parse first itinerary
                itineraries = item.get("itineraries", [])
                if not itineraries:
                    continue
                itinerary = itineraries[0]
                segments = itinerary.get("segments", [])
                if not segments:
                    continue

                first_seg = segments[0]
                last_seg = segments[-1]
                stops = len(segments) - 1
                transit_cities = [
                    seg.get("arrival", {}).get("iataCode", "")
                    for seg in segments[:-1]
                ]

                # Airline info
                carrier_code = first_seg.get("carrierCode", "")
                flight_num = first_seg.get("number", "")
                airline_name = response.result.get("dictionaries", {}).get(
                    "carriers", {}
                ).get(carrier_code, carrier_code)

                offer = FlightOffer(
                    origin=origin,
                    destination=destination,
                    departure_date=departure_date,
                    price_original=price,
                    currency_original=currency,
                    price_cny=self._convert_to_cny(price, currency),
                    airline=airline_name,
                    airline_code=carrier_code,
                    flight_number=f"{carrier_code}{flight_num}",
                    departure_time=first_seg.get("departure", {}).get("at", ""),
                    arrival_time=last_seg.get("arrival", {}).get("at", ""),
                    stops=stops,
                    transit_cities=str(transit_cities),
                    duration=itinerary.get("duration", ""),
                    source=self.source_name,
                    fetched_at=now,
                )
                offers.append(offer)
            return offers
        except ResponseError as e:
            logger.warning(f"Amadeus offers {origin}->{destination} {departure_date}: {e}")
            return []
        except Exception as e:
            logger.error(f"Amadeus offers error: {e}")
            return []
