"""Orchestrator: coordinates the full scrape workflow with progress tracking."""

import asyncio
import logging
from datetime import datetime

import aiosqlite

from config import settings
from db.database import get_db
from db.queries import (
    create_scrape_job,
    update_scrape_job_progress,
    complete_scrape_job,
    bulk_upsert_offers,
)
from destinations.discovery import get_or_load_destinations
from scrapers.amadeus_scraper import AmadeusScraper
from scrapers.skyscanner_scraper import SkyscannerScraper

logger = logging.getLogger(__name__)

# Module-level state for the currently running job
_current_job_id: int | None = None
_running = False


def is_scrape_running() -> bool:
    return _running


def current_job_id() -> int | None:
    return _current_job_id


async def run_scrape():
    """Execute a full scrape across all destinations."""
    global _current_job_id, _running

    if _running:
        logger.warning("Scrape already in progress")
        return

    _running = True
    db = await get_db()

    try:
        # Load destinations
        destinations = await get_or_load_destinations(db)
        origins = settings.origin_iata_list
        total = len(destinations) * len(origins)

        # Create job record
        job_id = await create_scrape_job(db, total)
        _current_job_id = job_id
        logger.info(f"Scrape job {job_id} started: {total} origin×destination pairs ({origins})")

        # Initialize scrapers
        amadeus = AmadeusScraper()
        skyscanner = SkyscannerScraper()
        amadeus_ok = await amadeus.is_available()
        skyscanner_ok = await skyscanner.is_available()

        if not amadeus_ok:
            logger.warning("Amadeus API not configured — scrape will have no data")

        semaphore = asyncio.Semaphore(settings.max_concurrent_requests)
        processed = 0
        total_offers = 0

        async def scrape_destination(origin: str, dest: dict):
            nonlocal processed, total_offers
            iata = dest["iata_code"]
            city = dest["city_name"]

            async with semaphore:
                try:
                    offers = []
                    cheapest = []

                    if amadeus_ok:
                        # Step 1: Find cheapest dates
                        cheapest = await amadeus.search_cheapest_dates(
                            origin, iata, settings.search_months_ahead
                        )

                        # Step 2: Get detailed offers for all sample dates
                        for entry in cheapest:
                            date_offers = await amadeus.search_offers(
                                origin, iata, entry["date"]
                            )
                            offers.extend(date_offers)
                            await asyncio.sleep(settings.request_delay_seconds)

                    # Optional: cross-reference with Skyscanner for some destinations
                    if skyscanner_ok and dest.get("is_direct"):
                        if amadeus_ok and cheapest:
                            sky_offers = await skyscanner.search_offers(
                                origin, iata, cheapest[0]["date"]
                            )
                            offers.extend(sky_offers)

                    # Store results
                    if offers:
                        await bulk_upsert_offers(db, offers)
                        total_offers += len(offers)
                        logger.info(f"  {origin}→{city} ({iata}): {len(offers)} offers saved")
                    else:
                        logger.info(f"  {origin}→{city} ({iata}): no offers found")

                except Exception as e:
                    logger.error(f"  {origin}→{city} ({iata}) failed: {e}")
                finally:
                    processed += 1
                    await update_scrape_job_progress(db, job_id, processed, total_offers)

        # Run all origin × destination pairs with controlled concurrency
        tasks = [
            scrape_destination(origin, dest)
            for origin in origins
            for dest in destinations
        ]
        await asyncio.gather(*tasks)

        await complete_scrape_job(db, job_id, "completed")
        logger.info(f"Scrape job {job_id} completed: {total_offers} total offers")

    except Exception as e:
        logger.error(f"Scrape job failed: {e}")
        if _current_job_id:
            await complete_scrape_job(db, _current_job_id, "failed", str(e))
    finally:
        _running = False
        _current_job_id = None
        await db.close()
