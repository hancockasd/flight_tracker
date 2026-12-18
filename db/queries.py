"""SQL CRUD operations for all tables."""

from datetime import datetime
import json
import aiosqlite

from db.models import Destination, FlightOffer, ScrapeJob


# --- Destinations ---

async def upsert_destination(db: aiosqlite.Connection, dest: Destination):
    await db.execute(
        """INSERT INTO destinations (iata_code, city_name, city_name_zh, country, region, is_direct, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(iata_code) DO UPDATE SET
             city_name=excluded.city_name,
             city_name_zh=excluded.city_name_zh,
             country=excluded.country,
             region=excluded.region,
             is_direct=excluded.is_direct,
             updated_at=excluded.updated_at""",
        (dest.iata_code, dest.city_name, dest.city_name_zh, dest.country,
         dest.region, int(dest.is_direct), dest.updated_at),
    )
    await db.commit()


async def get_all_destinations(db: aiosqlite.Connection) -> list[dict]:
    cursor = await db.execute("SELECT * FROM destinations ORDER BY region, city_name")
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_destination(db: aiosqlite.Connection, iata_code: str) -> dict | None:
    cursor = await db.execute("SELECT * FROM destinations WHERE iata_code = ?", (iata_code,))
    row = await cursor.fetchone()
    return dict(row) if row else None


# --- Flight Offers ---

async def upsert_flight_offer(db: aiosqlite.Connection, offer: FlightOffer):
    await db.execute(
        """INSERT INTO flight_offers
           (origin, destination, departure_date, price_original, currency_original,
            price_cny, airline, airline_code, flight_number, departure_time,
            arrival_time, stops, transit_cities, duration, source, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (offer.origin, offer.destination, offer.departure_date,
         offer.price_original, offer.currency_original, offer.price_cny,
         offer.airline, offer.airline_code, offer.flight_number,
         offer.departure_time, offer.arrival_time, offer.stops,
         offer.transit_cities, offer.duration, offer.source, offer.fetched_at),
    )


async def bulk_upsert_offers(db: aiosqlite.Connection, offers: list[FlightOffer]):
    for offer in offers:
        await upsert_flight_offer(db, offer)
    await db.commit()


async def get_cheapest_per_destination(
    db: aiosqlite.Connection,
    region: str | None = None,
    max_stops: int | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    sort_by: str = "price_cny",
    sort_order: str = "asc",
    source: str | None = None,
) -> list[dict]:
    """Get the cheapest offer for each destination, with optional filters."""
    source_filter = "AND fo2.source = ?" if source else ""
    base = f"""
        SELECT fo.*, d.city_name, d.city_name_zh, d.country, d.region, d.is_direct
        FROM flight_offers fo
        JOIN destinations d ON fo.destination = d.iata_code
        WHERE fo.id IN (
            SELECT fo2.id FROM flight_offers fo2
            WHERE fo2.destination = fo.destination
            {source_filter}
            ORDER BY fo2.price_cny ASC LIMIT 1
        )
    """
    params: list = [source] if source else []
    if region:
        base += " AND d.region = ?"
        params.append(region)
    if max_stops is not None:
        base += " AND fo.stops <= ?"
        params.append(max_stops)
    if min_price is not None:
        base += " AND fo.price_cny >= ?"
        params.append(min_price)
    if max_price is not None:
        base += " AND fo.price_cny <= ?"
        params.append(max_price)

    allowed_sorts = {"price_cny", "city_name", "departure_date", "stops"}
    col = sort_by if sort_by in allowed_sorts else "price_cny"
    direction = "DESC" if sort_order.lower() == "desc" else "ASC"
    base += f" ORDER BY {col} {direction}"

    cursor = await db.execute(base, params)
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_offers_for_destination(
    db: aiosqlite.Connection, iata_code: str
) -> list[dict]:
    cursor = await db.execute(
        """SELECT * FROM flight_offers
           WHERE destination = ?
           ORDER BY departure_date, price_cny""",
        (iata_code,),
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_cheapest_per_destination_by_dates(
    db: aiosqlite.Connection,
    date_from: str,
    date_to: str,
    region: str | None = None,
    max_stops: int | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    sort_by: str = "price_cny",
    sort_order: str = "asc",
    source: str | None = None,
    destinations: list[str] | None = None,
) -> list[dict]:
    """Get the cheapest offer per destination within a departure date range."""
    source_filter = "AND fo2.source = ?" if source else ""
    dest_placeholders = ",".join("?" * len(destinations)) if destinations else ""
    dest_filter_inner = f"AND fo2.destination IN ({dest_placeholders})" if destinations else ""
    dest_filter_outer = f"AND fo.destination IN ({dest_placeholders})" if destinations else ""
    base = f"""
        SELECT fo.*, d.city_name, d.city_name_zh, d.country, d.region, d.is_direct
        FROM flight_offers fo
        JOIN destinations d ON fo.destination = d.iata_code
        WHERE fo.departure_date >= ?
          AND fo.departure_date <= ?
          {dest_filter_outer}
          AND fo.id IN (
              SELECT fo2.id FROM flight_offers fo2
              WHERE fo2.destination = fo.destination
                AND fo2.departure_date >= ?
                AND fo2.departure_date <= ?
                {dest_filter_inner}
                {source_filter}
              ORDER BY fo2.price_cny ASC LIMIT 1
          )
    """
    params: list = [date_from, date_to]
    if destinations:
        params.extend(destinations)
    params.extend([date_from, date_to])
    if destinations:
        params.extend(destinations)
    if source:
        params.append(source)
    if region:
        base += " AND d.region = ?"
        params.append(region)
    if max_stops is not None:
        base += " AND fo.stops <= ?"
        params.append(max_stops)
    if min_price is not None:
        base += " AND fo.price_cny >= ?"
        params.append(min_price)
    if max_price is not None:
        base += " AND fo.price_cny <= ?"
        params.append(max_price)

    allowed_sorts = {"price_cny", "city_name", "departure_date", "stops"}
    col = sort_by if sort_by in allowed_sorts else "price_cny"
    direction = "DESC" if sort_order.lower() == "desc" else "ASC"
    base += f" ORDER BY {col} {direction}"

    cursor = await db.execute(base, params)
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_regions(db: aiosqlite.Connection) -> list[str]:
    cursor = await db.execute(
        "SELECT DISTINCT region FROM destinations ORDER BY region"
    )
    rows = await cursor.fetchall()
    return [r["region"] for r in rows]


async def get_last_scrape_time(db: aiosqlite.Connection) -> str | None:
    cursor = await db.execute(
        "SELECT completed_at FROM scrape_jobs WHERE status='completed' ORDER BY completed_at DESC LIMIT 1"
    )
    row = await cursor.fetchone()
    return row["completed_at"] if row else None


# --- Scrape Jobs ---

async def create_scrape_job(db: aiosqlite.Connection, total_destinations: int) -> int:
    cursor = await db.execute(
        """INSERT INTO scrape_jobs (started_at, status, total_destinations)
           VALUES (?, 'running', ?)""",
        (datetime.utcnow().isoformat(), total_destinations),
    )
    await db.commit()
    return cursor.lastrowid


async def update_scrape_job_progress(
    db: aiosqlite.Connection, job_id: int, processed: int, offers_found: int
):
    await db.execute(
        """UPDATE scrape_jobs
           SET processed_destinations = ?, total_offers_found = ?
           WHERE id = ?""",
        (processed, offers_found, job_id),
    )
    await db.commit()


async def complete_scrape_job(
    db: aiosqlite.Connection, job_id: int, status: str = "completed", error: str = ""
):
    await db.execute(
        """UPDATE scrape_jobs
           SET completed_at = ?, status = ?, error_message = ?
           WHERE id = ?""",
        (datetime.utcnow().isoformat(), status, error, job_id),
    )
    await db.commit()


async def get_scrape_job(db: aiosqlite.Connection, job_id: int) -> dict | None:
    cursor = await db.execute("SELECT * FROM scrape_jobs WHERE id = ?", (job_id,))
    row = await cursor.fetchone()
    return dict(row) if row else None


async def get_latest_scrape_job(db: aiosqlite.Connection) -> dict | None:
    cursor = await db.execute(
        "SELECT * FROM scrape_jobs ORDER BY id DESC LIMIT 1"
    )
    row = await cursor.fetchone()
    return dict(row) if row else None
