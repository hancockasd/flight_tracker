"""Ctrip API scraper — uses Ctrip's internal price-calendar API directly.

This scraper calls the FlightIntlAndInlandLowestPriceSearch endpoint to get
cheapest prices per date (no login required).  Individual flight offers are
not available from Ctrip without login, so search_offers() returns empty and
the orchestrator falls back to Amadeus.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta

import aiohttp

from db.models import FlightOffer
from scrapers.base import FlightScraper

logger = logging.getLogger(__name__)

# Ctrip price-calendar endpoint (no auth required)
_CTRIP_CALENDAR_URL = (
    "https://m.ctrip.com/restapi/soa2/15380/bjjson/FlightIntlAndInlandLowestPriceSearch"
)
# Some airports don't share their IATA code with the city.
# Ctrip's calendar API needs the city code, not the airport code.
_AIRPORT_TO_CITY: dict[str, str] = {
    "TFU": "CTU",  # Chengdu Tianfu → Chengdu city
    "PKX": "BJS",  # Beijing Daxing → Beijing city
    "PEK": "BJS",  # Beijing Capital → Beijing city
    "SHA": "SHH",  # Shanghai Hongqiao → Shanghai city
    "PVG": "SHH",  # Shanghai Pudong → Shanghai city
}


def _city_code(iata: str) -> str:
    """Return Ctrip city code for a given IATA code."""
    return _AIRPORT_TO_CITY.get(iata.upper(), iata.upper())


_HEADERS = {
    "Content-Type": "application/json;charset=UTF-8",
    "Referer": "https://flights.ctrip.com/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


class BrowserScraper(FlightScraper):
    """
    Queries Ctrip's price-calendar API to find cheapest travel dates.
    Returns real CNY prices for search_cheapest_dates().
    search_offers() is not supported (requires login) — returns empty list
    so the orchestrator falls through to Amadeus for individual offers.
    """

    source_name = "ctrip"

    def __init__(self):
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(headers=_HEADERS)
        return self._session

    async def shutdown(self):
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def is_available(self) -> bool:
        try:
            import aiohttp as _aiohttp  # noqa: F401
            return True
        except ImportError:
            logger.warning("BrowserScraper: aiohttp not available")
            return False

    async def search_cheapest_dates(
        self, origin: str, destination: str, months_ahead: int = 6
    ) -> list[dict]:
        """
        Query Ctrip's price calendar for cheapest prices over the next N months.
        Returns list of {"date": "YYYY-MM-DD", "price": float, "currency": "CNY"}.
        Falls back to Saturday-sampling if the API call fails.
        """
        today = datetime.utcnow().date()
        start_date = today.isoformat()

        body = {
            "departNewCityCode": _city_code(origin),
            "arriveNewCityCode": _city_code(destination),
            "startDate": start_date,
            "grade": 1,
            "flag": 1,
            "channelName": "FlightIntlOnline",
            "searchType": 2,
            "passengerList": [{"passengercount": 1, "passengertype": "Adult"}],
            "calendarSelections": [{"selectionType": 8, "selectionContent": ["1"]}],
        }

        try:
            session = await self._get_session()
            async with session.post(
                _CTRIP_CALENDAR_URL,
                json=body,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status != 200:
                    logger.debug(
                        f"Ctrip calendar API returned {resp.status} for {origin}->{destination}"
                    )
                    return self._fallback_dates(today, months_ahead)

                data = await resp.json(content_type=None)

        except Exception as e:
            logger.debug(f"Ctrip calendar API error ({origin}->{destination}): {e}")
            return self._fallback_dates(today, months_ahead)

        price_list = data.get("priceList", [])
        if not price_list:
            logger.debug(
                f"Ctrip calendar: no price data for {origin}->{destination}, using fallback"
            )
            return self._fallback_dates(today, months_ahead)

        # Parse the MS-timestamp dates and filter to the horizon
        cutoff = today + timedelta(days=months_ahead * 30)
        results: list[dict] = []
        for entry in price_list:
            price = entry.get("price", 0) or entry.get("totalPrice", 0)
            if price <= 0:
                continue
            raw_date = entry.get("departDate", "")
            # Format: "/Date(1773676800000+0800)/"
            try:
                ms = int(raw_date.split("(")[1].split("+")[0].split("-")[0])
                dt = datetime.utcfromtimestamp(ms / 1000).date()
            except Exception:
                continue
            if dt < today or dt > cutoff:
                continue
            results.append({
                "date": dt.isoformat(),
                "price": float(price),
                "currency": "CNY",
            })

        if not results:
            return self._fallback_dates(today, months_ahead)

        # Sort by price, keep top N cheapest days (up to 12 spread across months)
        results.sort(key=lambda x: x["price"])
        selected = self._spread_across_months(results, months_ahead)
        logger.info(
            f"Ctrip calendar {origin}->{destination}: "
            f"{len(price_list)} days, {len(selected)} cheapest selected"
        )
        return selected

    def _spread_across_months(
        self, sorted_results: list[dict], months_ahead: int
    ) -> list[dict]:
        """Pick up to 2 cheapest dates per month, capped at months_ahead*2 total."""
        per_month: dict[str, list[dict]] = {}
        for r in sorted_results:
            ym = r["date"][:7]  # "YYYY-MM"
            per_month.setdefault(ym, []).append(r)
        selected = []
        for entries in per_month.values():
            selected.extend(entries[:2])  # cheapest 2 per month
        selected.sort(key=lambda x: x["date"])
        return selected

    def _fallback_dates(self, today, months_ahead: int) -> list[dict]:
        """Return one Saturday per month as a last resort."""
        dates = []
        for month_offset in range(months_ahead):
            year = today.year + (today.month - 1 + month_offset) // 12
            month = (today.month - 1 + month_offset) % 12 + 1
            first_day = today.replace(year=year, month=month, day=1)
            candidate = first_day.replace(day=7)
            days_until_saturday = (5 - candidate.weekday()) % 7
            saturday = candidate + timedelta(days=days_until_saturday)
            if saturday > today:
                dates.append({"date": saturday.isoformat(), "price": 0, "currency": "CNY"})
        return dates

    async def search_offers(
        self, origin: str, destination: str, departure_date: str
    ) -> list[FlightOffer]:
        """
        Ctrip's detailed flight list requires login — not available without auth.
        Returns empty list so the orchestrator falls back to Amadeus.
        """
        return []
