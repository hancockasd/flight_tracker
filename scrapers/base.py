"""Abstract base class for flight data scrapers."""

from abc import ABC, abstractmethod

from config import settings
from db.models import FlightOffer


class FlightScraper(ABC):
    """Base class that all flight data scrapers must implement."""

    source_name: str = "unknown"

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

    @abstractmethod
    async def search_cheapest_dates(
        self, origin: str, destination: str, months_ahead: int = 6
    ) -> list[dict]:
        """Return a list of {date, price, currency} for cheapest travel dates."""
        ...

    @abstractmethod
    async def search_offers(
        self, origin: str, destination: str, departure_date: str
    ) -> list[FlightOffer]:
        """Return detailed flight offers for a specific date."""
        ...

    @abstractmethod
    async def is_available(self) -> bool:
        """Check if the scraper is configured and reachable."""
        ...
