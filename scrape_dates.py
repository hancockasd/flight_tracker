"""One-shot scrape for a specific date range — inserts results into the database.

Uses Ctrip API for cheapest-date discovery, Amadeus for individual flight offers.
"""

import asyncio
import sys
import logging
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

from db.database import get_db, init_db
from db.queries import bulk_upsert_offers, create_scrape_job, update_scrape_job_progress, complete_scrape_job
from destinations.discovery import get_or_load_destinations
from scrapers.amadeus_scraper import AmadeusScraper


async def scrape_date_range(dates: list[str], concurrency: int = 3):
    await init_db()
    db = await get_db()

    amadeus = AmadeusScraper()

    try:
        destinations = await get_or_load_destinations(db)
        origins = ["TFU"]
        total = len(origins) * len(destinations) * len(dates)
        logger.info(f"Scraping {len(destinations)} destinations × {len(dates)} dates = {total} searches")

        if not await amadeus.is_available():
            logger.error("AmadeusScraper not available — aborting")
            return

        job_id = await create_scrape_job(db, total)
        semaphore = asyncio.Semaphore(concurrency)
        processed = 0
        total_offers = 0

        async def scrape_one(origin, dest, date):
            nonlocal processed, total_offers
            iata = dest["iata_code"]
            city = dest["city_name"]
            async with semaphore:
                try:
                    offers = await amadeus.search_offers(origin, iata, date)
                    if offers:
                        await bulk_upsert_offers(db, offers)
                        total_offers += len(offers)
                        logger.info(f"  {origin}→{city} ({iata}) {date}: {len(offers)} offers saved")
                    else:
                        logger.info(f"  {origin}→{city} ({iata}) {date}: no results")
                except Exception as e:
                    logger.error(f"  {origin}→{city} ({iata}) {date}: {e}")
                finally:
                    processed += 1
                    await update_scrape_job_progress(db, job_id, processed, total_offers)

        tasks = [
            scrape_one(origin, dest, date)
            for date in dates
            for origin in origins
            for dest in destinations
        ]
        await asyncio.gather(*tasks)
        await complete_scrape_job(db, job_id, "completed")
        logger.info(f"Done. {total_offers} offers saved across {len(destinations)} destinations.")

    finally:
        await db.close()


if __name__ == "__main__":
    dates = ["2026-05-01", "2026-05-02", "2026-05-03"]
    asyncio.run(scrape_date_range(dates))
