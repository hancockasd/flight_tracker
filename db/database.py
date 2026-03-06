"""SQLite database initialization and connection management."""

import aiosqlite
from config import settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS destinations (
    iata_code TEXT PRIMARY KEY,
    city_name TEXT NOT NULL,
    city_name_zh TEXT DEFAULT '',
    country TEXT NOT NULL,
    region TEXT NOT NULL,
    is_direct INTEGER DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flight_offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    departure_date TEXT NOT NULL,
    price_original REAL NOT NULL,
    currency_original TEXT NOT NULL,
    price_cny REAL NOT NULL,
    airline TEXT NOT NULL,
    airline_code TEXT DEFAULT '',
    flight_number TEXT DEFAULT '',
    departure_time TEXT DEFAULT '',
    arrival_time TEXT DEFAULT '',
    stops INTEGER NOT NULL DEFAULT 0,
    transit_cities TEXT DEFAULT '[]',
    duration TEXT DEFAULT '',
    source TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(origin, destination, departure_date, source) ON CONFLICT REPLACE
);

CREATE TABLE IF NOT EXISTS scrape_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    total_destinations INTEGER DEFAULT 0,
    processed_destinations INTEGER DEFAULT 0,
    total_offers_found INTEGER DEFAULT 0,
    error_message TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_offers_dest ON flight_offers(destination);
CREATE INDEX IF NOT EXISTS idx_offers_price ON flight_offers(price_cny);
CREATE INDEX IF NOT EXISTS idx_offers_dest_date ON flight_offers(destination, departure_date);
"""


async def get_db() -> aiosqlite.Connection:
    """Get a database connection with WAL mode enabled."""
    db = await aiosqlite.connect(settings.db_path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db


async def init_db():
    """Initialize the database schema."""
    db = await get_db()
    try:
        await db.executescript(SCHEMA_SQL)
        await db.commit()
    finally:
        await db.close()
