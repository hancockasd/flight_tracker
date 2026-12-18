# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Flight Price Monitor is a FastAPI web application that scrapes and monitors international flight prices from Chengdu (TFU/CTU). It supports multiple data sources (Trip.com via Playwright browser automation, Amadeus API) and provides a web UI for price exploration.

## Architecture

### Core Components

- **FastAPI App** (`main.py`) - Entry point with lifespan management, mounts static files and routes
- **Web Routes** (`web/routes.py`) - Handlers for UI and API endpoints, registers Jinja2 filters
- **Database** (`db/`) - SQLite with aiosqlite async driver, Pydantic models, query layer
- **Scrapers** (`scrapers/`) - Pluggable scrapers (Amadeus API, Trip.com browser scraper)
- **Orchestrator** (`scrapers/orchestrator.py`) - Coordinates scraping across all destinations, tracks progress
- **Templates** (`templates/`) - Jinja2 HTML templates with custom filters
- **Static Assets** (`static/css/style.css`) - Self-contained CSS (no external CDNs)

### Data Flow

1. **Destination Discovery** (`destinations/discovery.py`) - Loads curated destination list from `airport_data.py` into `destinations` table if empty
2. **Scrape Job** - Orchestrator iterates origins × destinations, for each:
   - Get cheapest dates from primary scraper (BrowserScraper preferred, fallback to Amadeus)
   - For each date, fetch flight offers (BrowserScraper → Amadeus fallback)
   - Bulk upsert `flight_offers` with `ON CONFLICT REPLACE` deduplication
3. **Query** - Web UI displays cheapest per destination with filters (region, price range, stops)
4. **Date Search** (`/flights/date-search`) - Show prices for a date range across a specific destination set

### Key Tables

- `destinations` - IATA codes, city names, country, region, direct flag
- `flight_offers` - Price offers with `UNIQUE(origin, destination, departure_date, source)`
- `scrape_jobs` - Progress tracking: `status`, `started_at`, `completed_at`, counts

### Data Sources

- **trip**: Playwright browser automation on trip.com, extracts prices and times
- **amadeus**: Official Amadeus API (requires credentials from developers.amadeus.com)

### Important Data Rule

**Never use cached data from the database for display or comparison.** Flight prices change rapidly. Always re-scrape to get fresh data and let the `ON CONFLICT REPLACE` upsert replace old records with new prices. This means:

- When user asks for prices, **always run a fresh scrape FIRST**, wait for it to complete, then display the results
- **Never query database first** to show "existing" data — this violates the user's expectation of fresh data
- Only after the scrape completes, you may query the database to present the newly scraped data
- The web UI will display whatever is in the database, but the assumption is that data was recently scraped

**操作流程（必须严格遵守）：**
1. 用户要求爬取价格 → 立即执行爬取脚本
2. 等待爬取完成 → 检查日志确认成功
3. 爬取完成后 → 才能查询数据库展示结果
4. 展示时说明"最新爬取时间"，证明不是旧数据

---

## Common Development Tasks

### Setup & Configuration

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   npm install  # for Playwright (in project root)
   npx playwright install chromium  # install browser binaries
   ```

2. **Configure environment**:
   Copy `.env.example` to `.env` and fill in:
   ```
   AMADEUS_CLIENT_ID=your_key
   AMADEUS_CLIENT_SECRET=your_secret
   ORIGIN_IATA=TFU  # or comma-separated for multiple origins
   NODE_EXE=C:\Program Files\nodejs\node.exe  # Windows path to node
   PLAYWRIGHT_PATH=C:/Users/YOUR_USERNAME/AppData/Roaming/npm/node_modules/playwright
   ```

3. **Initialize database** (creates `data/flight_tracker.db`):
   ```bash
   python -c "from db.database import init_db; import asyncio; asyncio.run(init_db())"
   ```

### Running the Application

```bash
# Development server with auto-reload
python main.py

# Production
uvicorn main:app --host 0.0.0.0 --port 8000
```

Server runs at http://localhost:8000, redirects `/` → `/flights`.

### Running Scrapes

#### Full automated scrape (all destinations, all origins)
From web UI: Click "Start Scrape" at `/scrape/status` or hit API:
```bash
curl -X POST http://localhost:8000/scrape/start
```
Status displayed at `/scrape/status`, API at `/api/scrape/status`.

#### Manual Trip.com scrape (specific dates and destinations)
The CLI `scrape_dates_trip.py` always scrapes all destinations. To scrape a subset:
```bash
python -c "
import asyncio, sys; sys.path.insert(0, '.')
from scrape_dates_trip import scrape_trip_dates, TRIP_DESTINATIONS
dates = ['2026-04-28', '2026-04-29', '2026-04-30']
destinations = TRIP_DESTINATIONS[:20]  # first 20 cities
asyncio.run(scrape_trip_dates(dates, destinations=destinations))
"
```
Note: `destination_num` must be exact; slice the same list used to build WebUI URLs.

#### Querying the database directly
```python
import asyncio
from db.database import get_db, init_db
from db.queries import get_cheapest_per_destination, get_cheapest_per_destination_by_dates

async def query():
    await init_db()
    db = await get_db()
    # Simple cheapest per destination
    flights = await get_cheapest_per_destination(db, source='trip')
    # With date range and destination filter
    flights = await get_cheapest_per_destination_by_dates(
        db,
        date_from='2026-04-28',
        date_to='2026-04-30',
        source='trip',
        destinations=['BKK', 'SIN', 'HKG']
    )
    await db.close()
    return flights

data = asyncio.run(query())
```

### Web UI Usage

- **Overview**: `/flights` - Cheapest per destination (latest scrape), filter by region, price, stops, source
- **Date Search**: `/flights/date-search?date_from=2026-04-28&date_to=2026-04-30&source=trip&dests=BKK&dests=SIN...` - Compare prices across multiple dates
- **Destination Detail**: `/flights/{iata_code}` - Price history chart and recent offers
- **Scrape Status**: `/scrape/status` - Progress of current or latest job

**Important**: The `source=` parameter is required in date-search URLs. Without it, mixed Trip+Amadeus data appears. Also, `dests=` must be provided to limit destinations otherwise all historical destinations show.

### Testing

No formal test suite exists. Manual test via:
```bash
# Start server
python main.py

# Visit in browser:
# - http://localhost:8000/flights?source=trip
# - http://localhost:8000/flights/date-search?date_from=2026-04-28&source=trip&dests=BKK&dests=ICN
# - http://localhost:8000/scrape/status
```

---

## Important Implementation Notes

### Trip.com Scraper Details

- Uses Node.js Playwright via a generated JS script (`_generate_js_script()` in `scrape_dates_trip.py`)
- Launches headless Chromium, navigates calendar, clicks target date, waits 12s for results
- Extracts cheapest price, airline, departure/arrival times, duration, stops from `.result-item.J_FlightItem` cards
- Runs in subprocess: `node <temp_script.js>`; output JSON to stdout
- Prices stored as `HH:MM` strings (Beijing time, UTC+8)

### Data Format Differences

| Field | Trip.com | Amadeus |
|-------|----------|---------|
| `departure_time` | `14:45` (HH:MM) | `2026-04-30T14:45:00` (ISO datetime) |
| `duration` | `4h 40m` (human) | `PT22H35M` (ISO 8601) |

Always handle both formats in display code.

### Database Concurrency

- Uses SQLite with WAL mode (`PRAGMA journal=WAL`) for concurrent reads/writes
- `aiosqlite` for async operations; always close connections in `finally` blocks
- Unique constraint prevents duplicate offers: same origin/dest/date/source

### Windows-Specific Issues

- **Killing server**: `reload=True` spawns watcher + worker. Use PowerShell to kill all:
  ```powershell
  powershell.exe -Command "Get-Process python | Stop-Process -Force"
  ```
  Bash `taskkill` fails due to path mangling.
- **Node path**: Update `NODE_EXE` and `PLAYWRIGHT_PATH` in `.env` to match your Windows user.
- **URL quoting**: In bash, always quote URLs with `&`: `curl -s "http://...?a=1&b=2"`

### CSS & Styling

- All CSS must be local (`/static/`). External CDNs are blocked in corporate network.
- After changing `static/css/style.css`, increment query string version in `templates/base.html` to bust browser cache.
- Do not rely on CSS framework variables unless framework is locally bundled.

### Form Handling

- Empty string input for `int|None` or `float|None` causes FastAPI 422. Declare as `str|None` and parse manually (see `date_search` handler).
- Hidden fields must preserve all filter state when form submits. Use Jinja2 loops for multi-value filters like `dests`.

### Scraper Troubleshooting

**Common issues encountered during scrape:**

1. **No flight data for certain date** — Some routes have no flights on certain dates (e.g., Jeju on Apr 30). This is normal; check `count` in logs. If `count: 0`, no flights available.

2. **Browser/Playwright not found** — Ensure Node.js and Playwright are installed:
   ```bash
   npm install
   npx playwright install chromium
   ```
   Verify paths in `.env`: `NODE_EXE` and `PLAYWRIGHT_PATH`.

3. **Slow scraping** — Each destination × date takes ~25s (9s page load + 12s wait for results). 20 destinations × 3 dates ≈ 25 minutes. This is expected for browser automation.

4. **Partial scrape results** — If scrape is interrupted, some dates may have data while others don't. Re-scrape the specific missing dates:
   ```bash
   python -c "
   import asyncio, sys; sys.path.insert(0, '.')
   from scrape_dates_trip import scrape_trip_dates
   # Re-scrape just one city, one date
   asyncio.run(scrape_trip_dates(['2026-04-30'], destinations=[{'city':'Jeju','code':'CJU','slug':'chengdu-to-jeju/tickets-tfu-cju','country':'South Korea','region':'East Asia'}]))
   "
   ```

5. **Stale data in WebUI** — After re-scraping, old records remain in DB. The unique constraint (`origin, destination, departure_date, source`) ensures new data replaces old, but only for same dates.

6. **Memory leaks** — Long-running server with many scrapes may accumulate memory. Restart server periodically.

7. **Node process not exiting** — If Playwright crashes, the node process may hang. Kill manually: `taskkill /IM node.exe /F` (Windows) or `pkill -f node` (macOS/Linux).

---

## File Reference (Key Locations)

- Config: `config.py` (Pydantic settings, BASE_DIR)
- Database: `db/database.py` (schema, connections), `db/queries.py` (CRUD operations)
- Models: `db/models.py` (Destination, FlightOffer, ScrapeJob)
- Trip scraper: `scrape_dates_trip.py` (standalone script), `scrapers/browser_scraper.py` (Ctrip API via Browser)
- Amadeus scraper: `scrapers/amadeus_scraper.py` (Amadeus SDK)
- Orchestrator: `scrapers/orchestrator.py` (background coordination)
- Destinations: `destinations/airport_data.py` (master IATA list), `destinations/discovery.py` (DB loader)
- Web: `web/routes.py` (FastAPI router + Jinja2 filters), `templates/` (HTML), `static/` (CSS)

---

## Hot Destinations List (Current)

**When user asks for "hot destinations" or "热门城市", use this exact 20-city list.** If you're unsure about the current list, ask the user to confirm.

After excluding Japan, Hong Kong, Singapore, and Vietnam, plus adding 4 new cities:
```
Manila (MNL)     ✨ 新增  | Seoul Incheon (ICN)   | Bangkok BKK (BKK)
Sydney (SYD)     ✨ 新增  | Busan (PUS)            | Bangkok DMK (DMK)
Jakarta (CGK)    ✨ 新增  | Jeju (CJU)             | Chiang Mai (CNX)
Vientiane (VTE)  ✨ 新增  | Bangkok BKK (BKK)      | Phuket (HKT)
Kuala Lumpur (KUL)       | Bangkok DMK (DMK)      | Penang (PEN)
Langkawi (LGK)           | Chiang Mai (CNX)       | Cebu (CEB)
Bali Denpasar (DPS)      | Siem Reap (REP)         | Phnom Penh (PNH)
Yangon (RGN)             | Luang Prabang (LPQ)     |
```

**IATA codes for WebUI `dests=` parameter:**
```
MNL SYD CGK VTE ICN PUS CJU BKK DMK CNX HKT KUL PEN LGK CEB DPS REP PNH RGN LPQ
```

If user asks for "top N destinations", use this exact 20-city list and build WebUI `dests=` params from it.

---

## Notes for Contributors

- All scraper code is asynchronous; use `asyncio.run()` or `asyncio.create_task()` for background jobs.
- Respect rate limits: `settings.request_delay_seconds` between requests.
- Check `scrape_jobs` table for troubleshooting failures.
- Logging uses standard Python logging; configure in individual modules.

---

*Last updated*: 2026-04-15 (Hot list: removed Japan/HK/SG/Vietnam, added MNL/CGK/SYD/VTE, scraper troubleshooting added)
