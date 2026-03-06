"""Abstract base class for flight data scrapers."""

from abc import ABC, abstractmethod

from db.models import FlightOffer


class FlightScraper(ABC):
    """Base class that all flight data scrapers must implement."""

    source_name: str = "unknown"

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
