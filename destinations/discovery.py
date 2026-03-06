"""Destination discovery: merge curated list with API-discovered destinations."""

from datetime import datetime

import aiosqlite

from db.models import Destination
from db.queries import upsert_destination, get_all_destinations
from destinations.airport_data import DESTINATIONS


async def load_curated_destinations(db: aiosqlite.Connection) -> list[Destination]:
    """Load the curated destination list into the database."""
    now = datetime.utcnow().isoformat()
    destinations = []
    for iata, city, city_zh, country, region, is_direct in DESTINATIONS:
        dest = Destination(
            iata_code=iata,
            city_name=city,
            city_name_zh=city_zh,
            country=country,
            region=region,
            is_direct=is_direct,
            updated_at=now,
        )
        await upsert_destination(db, dest)
        destinations.append(dest)
    return destinations


async def get_or_load_destinations(db: aiosqlite.Connection) -> list[dict]:
    """Return destinations from DB; if empty, load curated list first."""
    destinations = await get_all_destinations(db)
    if not destinations:
        await load_curated_destinations(db)
        destinations = await get_all_destinations(db)
    return destinations
