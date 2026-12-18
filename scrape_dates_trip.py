"""Scrape trip.com for real-time flight prices using Playwright headless browser.

Usage:
    python scrape_dates_trip.py 2026-04-30 2026-05-01

Inserts cheapest prices into flight_offers table with source='trip'.
Requires Node.js and Playwright (Chromium) to be installed.
"""

import asyncio
import json
import logging
import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

from db.database import get_db, init_db
from db.models import FlightOffer
from db.queries import bulk_upsert_offers, create_scrape_job, update_scrape_job_progress, complete_scrape_job
from config import settings

# Node.js and Playwright paths (override in .env via NODE_EXE / PLAYWRIGHT_PATH)
NODE_EXE = settings.node_exe
PLAYWRIGHT_PATH = settings.playwright_path

# Destinations with trip.com URL slugs — full list matching airport_data.py
# Slug pattern: chengdu-to-{cityslug}/tickets-tfu-{iata}
TRIP_DESTINATIONS = [
    # East Asia
    {"city": "Tokyo Narita", "code": "NRT", "slug": "chengdu-to-tokyo/tickets-tfu-nrt", "country": "Japan", "region": "East Asia"},
    {"city": "Osaka Kansai", "code": "KIX", "slug": "chengdu-to-osaka/tickets-tfu-kix", "country": "Japan", "region": "East Asia"},
    {"city": "Nagoya", "code": "NGO", "slug": "chengdu-to-nagoya/tickets-tfu-ngo", "country": "Japan", "region": "East Asia"},
    {"city": "Fukuoka", "code": "FUK", "slug": "chengdu-to-fukuoka/tickets-tfu-fuk", "country": "Japan", "region": "East Asia"},
    {"city": "Sapporo", "code": "CTS", "slug": "chengdu-to-sapporo/tickets-tfu-cts", "country": "Japan", "region": "East Asia"},
    {"city": "Seoul Incheon", "code": "ICN", "slug": "chengdu-to-seoul/tickets-tfu-icn", "country": "South Korea", "region": "East Asia"},
    {"city": "Busan", "code": "PUS", "slug": "chengdu-to-busan/tickets-tfu-pus", "country": "South Korea", "region": "East Asia"},
    {"city": "Jeju", "code": "CJU", "slug": "chengdu-to-jeju/tickets-tfu-cju", "country": "South Korea", "region": "East Asia"},
    {"city": "Tokyo Haneda", "code": "HND", "slug": "chengdu-to-tokyo/tickets-tfu-hnd", "country": "Japan", "region": "East Asia"},
    {"city": "Hong Kong", "code": "HKG", "slug": "chengdu-to-hongkong/tickets-tfu-hkg", "country": "China", "region": "East Asia"},
    {"city": "Taipei", "code": "TPE", "slug": "chengdu-to-taipei/tickets-tfu-tpe", "country": "China", "region": "East Asia"},
    # Southeast Asia
    {"city": "Bangkok (BKK)", "code": "BKK", "slug": "chengdu-to-bangkok/tickets-tfu-bkk", "country": "Thailand", "region": "Southeast Asia"},
    {"city": "Bangkok (DMK)", "code": "DMK", "slug": "chengdu-to-bangkokdonmueang/tickets-tfu-dmk", "country": "Thailand", "region": "Southeast Asia"},
    {"city": "Chiang Mai", "code": "CNX", "slug": "chengdu-to-chiangmai/tickets-tfu-cnx", "country": "Thailand", "region": "Southeast Asia"},
    {"city": "Phuket", "code": "HKT", "slug": "chengdu-to-phuket/tickets-tfu-hkt", "country": "Thailand", "region": "Southeast Asia"},
    {"city": "Ho Chi Minh City", "code": "SGN", "slug": "chengdu-to-hochiminh/tickets-tfu-sgn", "country": "Vietnam", "region": "Southeast Asia"},
    {"city": "Hanoi", "code": "HAN", "slug": "chengdu-to-hanoi/tickets-tfu-han", "country": "Vietnam", "region": "Southeast Asia"},
    {"city": "Da Nang", "code": "DAD", "slug": "chengdu-to-danang/tickets-tfu-dad", "country": "Vietnam", "region": "Southeast Asia"},
    {"city": "Singapore", "code": "SIN", "slug": "chengdu-to-singapore/tickets-tfu-sin", "country": "Singapore", "region": "Southeast Asia"},
    {"city": "Kuala Lumpur", "code": "KUL", "slug": "chengdu-to-kualalumpur/tickets-tfu-kul", "country": "Malaysia", "region": "Southeast Asia"},
    {"city": "Penang", "code": "PEN", "slug": "chengdu-to-penang/tickets-tfu-pen", "country": "Malaysia", "region": "Southeast Asia"},
    {"city": "Langkawi", "code": "LGK", "slug": "chengdu-to-langkawi/tickets-tfu-lgk", "country": "Malaysia", "region": "Southeast Asia"},
    {"city": "Manila", "code": "MNL", "slug": "chengdu-to-manila/tickets-tfu-mnl", "country": "Philippines", "region": "Southeast Asia"},
    {"city": "Cebu", "code": "CEB", "slug": "chengdu-to-cebu/tickets-tfu-ceb", "country": "Philippines", "region": "Southeast Asia"},
    {"city": "Jakarta", "code": "CGK", "slug": "chengdu-to-jakarta/tickets-tfu-cgk", "country": "Indonesia", "region": "Southeast Asia"},
    {"city": "Bali Denpasar", "code": "DPS", "slug": "chengdu-to-bali/tickets-tfu-dps", "country": "Indonesia", "region": "Southeast Asia"},
    {"city": "Siem Reap", "code": "REP", "slug": "chengdu-to-siemreap/tickets-tfu-rep", "country": "Cambodia", "region": "Southeast Asia"},
    {"city": "Phnom Penh", "code": "PNH", "slug": "chengdu-to-phnompenh/tickets-tfu-pnh", "country": "Cambodia", "region": "Southeast Asia"},
    {"city": "Yangon", "code": "RGN", "slug": "chengdu-to-yangon/tickets-tfu-rgn", "country": "Myanmar", "region": "Southeast Asia"},
    {"city": "Vientiane", "code": "VTE", "slug": "chengdu-to-vientiane/tickets-tfu-vte", "country": "Laos", "region": "Southeast Asia"},
    {"city": "Luang Prabang", "code": "LPQ", "slug": "chengdu-to-luangprabang/tickets-tfu-lpq", "country": "Laos", "region": "Southeast Asia"},
    # South Asia
    {"city": "New Delhi", "code": "DEL", "slug": "chengdu-to-delhi/tickets-tfu-del", "country": "India", "region": "South Asia"},
    {"city": "Mumbai", "code": "BOM", "slug": "chengdu-to-mumbai/tickets-tfu-bom", "country": "India", "region": "South Asia"},
    {"city": "Bangalore", "code": "BLR", "slug": "chengdu-to-bangalore/tickets-tfu-blr", "country": "India", "region": "South Asia"},
    {"city": "Kolkata", "code": "CCU", "slug": "chengdu-to-kolkata/tickets-tfu-ccu", "country": "India", "region": "South Asia"},
    {"city": "Colombo", "code": "CMB", "slug": "chengdu-to-colombo/tickets-tfu-cmb", "country": "Sri Lanka", "region": "South Asia"},
    {"city": "Kathmandu", "code": "KTM", "slug": "chengdu-to-kathmandu/tickets-tfu-ktm", "country": "Nepal", "region": "South Asia"},
    {"city": "Dhaka", "code": "DAC", "slug": "chengdu-to-dhaka/tickets-tfu-dac", "country": "Bangladesh", "region": "South Asia"},
    {"city": "Male", "code": "MLE", "slug": "chengdu-to-male/tickets-tfu-mle", "country": "Maldives", "region": "South Asia"},
    # Middle East
    {"city": "Dubai", "code": "DXB", "slug": "chengdu-to-dubai/tickets-tfu-dxb", "country": "UAE", "region": "Middle East"},
    {"city": "Abu Dhabi", "code": "AUH", "slug": "chengdu-to-abudhabi/tickets-tfu-auh", "country": "UAE", "region": "Middle East"},
    {"city": "Doha", "code": "DOH", "slug": "chengdu-to-doha/tickets-tfu-doh", "country": "Qatar", "region": "Middle East"},
    {"city": "Istanbul", "code": "IST", "slug": "chengdu-to-istanbul/tickets-tfu-ist", "country": "Turkey", "region": "Middle East"},
    {"city": "Tel Aviv", "code": "TLV", "slug": "chengdu-to-telaviv/tickets-tfu-tlv", "country": "Israel", "region": "Middle East"},
    {"city": "Riyadh", "code": "RUH", "slug": "chengdu-to-riyadh/tickets-tfu-ruh", "country": "Saudi Arabia", "region": "Middle East"},
    {"city": "Jeddah", "code": "JED", "slug": "chengdu-to-jeddah/tickets-tfu-jed", "country": "Saudi Arabia", "region": "Middle East"},
    {"city": "Astana", "code": "NQZ", "slug": "chengdu-to-astana/tickets-tfu-nqz", "country": "Kazakhstan", "region": "Central Asia"},
    {"city": "Almaty", "code": "ALA", "slug": "chengdu-to-almaty/tickets-tfu-ala", "country": "Kazakhstan", "region": "Central Asia"},
    {"city": "Tashkent", "code": "TAS", "slug": "chengdu-to-tashkent/tickets-tfu-tas", "country": "Uzbekistan", "region": "Central Asia"},
    # Europe
    {"city": "London Heathrow", "code": "LHR", "slug": "chengdu-to-london/tickets-tfu-lhr", "country": "UK", "region": "Europe"},
    {"city": "Paris CDG", "code": "CDG", "slug": "chengdu-to-paris/tickets-tfu-cdg", "country": "France", "region": "Europe"},
    {"city": "Frankfurt", "code": "FRA", "slug": "chengdu-to-frankfurt/tickets-tfu-fra", "country": "Germany", "region": "Europe"},
    {"city": "Amsterdam", "code": "AMS", "slug": "chengdu-to-amsterdam/tickets-tfu-ams", "country": "Netherlands", "region": "Europe"},
    {"city": "Rome", "code": "FCO", "slug": "chengdu-to-rome/tickets-tfu-fco", "country": "Italy", "region": "Europe"},
    {"city": "Madrid", "code": "MAD", "slug": "chengdu-to-madrid/tickets-tfu-mad", "country": "Spain", "region": "Europe"},
    {"city": "Barcelona", "code": "BCN", "slug": "chengdu-to-barcelona/tickets-tfu-bcn", "country": "Spain", "region": "Europe"},
    {"city": "Munich", "code": "MUC", "slug": "chengdu-to-munich/tickets-tfu-muc", "country": "Germany", "region": "Europe"},
    {"city": "Zurich", "code": "ZRH", "slug": "chengdu-to-zurich/tickets-tfu-zrh", "country": "Switzerland", "region": "Europe"},
    {"city": "Vienna", "code": "VIE", "slug": "chengdu-to-vienna/tickets-tfu-vie", "country": "Austria", "region": "Europe"},
    {"city": "Copenhagen", "code": "CPH", "slug": "chengdu-to-copenhagen/tickets-tfu-cph", "country": "Denmark", "region": "Europe"},
    {"city": "Helsinki", "code": "HEL", "slug": "chengdu-to-helsinki/tickets-tfu-hel", "country": "Finland", "region": "Europe"},
    {"city": "Moscow", "code": "SVO", "slug": "chengdu-to-moscow/tickets-tfu-svo", "country": "Russia", "region": "Europe"},
    {"city": "St Petersburg", "code": "LED", "slug": "chengdu-to-stpetersburg/tickets-tfu-led", "country": "Russia", "region": "Europe"},
    {"city": "Athens", "code": "ATH", "slug": "chengdu-to-athens/tickets-tfu-ath", "country": "Greece", "region": "Europe"},
    {"city": "Prague", "code": "PRG", "slug": "chengdu-to-prague/tickets-tfu-prg", "country": "Czech Republic", "region": "Europe"},
    # Oceania
    {"city": "Sydney", "code": "SYD", "slug": "chengdu-to-sydney/tickets-tfu-syd", "country": "Australia", "region": "Oceania"},
    {"city": "Melbourne", "code": "MEL", "slug": "chengdu-to-melbourne/tickets-tfu-mel", "country": "Australia", "region": "Oceania"},
    {"city": "Auckland", "code": "AKL", "slug": "chengdu-to-auckland/tickets-tfu-akl", "country": "New Zealand", "region": "Oceania"},
    {"city": "Brisbane", "code": "BNE", "slug": "chengdu-to-brisbane/tickets-tfu-bne", "country": "Australia", "region": "Oceania"},
    # Africa
    {"city": "Cairo", "code": "CAI", "slug": "chengdu-to-cairo/tickets-tfu-cai", "country": "Egypt", "region": "Africa"},
    {"city": "Addis Ababa", "code": "ADD", "slug": "chengdu-to-addisababa/tickets-tfu-add", "country": "Ethiopia", "region": "Africa"},
    {"city": "Nairobi", "code": "NBO", "slug": "chengdu-to-nairobi/tickets-tfu-nbo", "country": "Kenya", "region": "Africa"},
    {"city": "Johannesburg", "code": "JNB", "slug": "chengdu-to-johannesburg/tickets-tfu-jnb", "country": "South Africa", "region": "Africa"},
    {"city": "Casablanca", "code": "CMN", "slug": "chengdu-to-casablanca/tickets-tfu-cmn", "country": "Morocco", "region": "Africa"},
    # North America
    {"city": "Los Angeles", "code": "LAX", "slug": "chengdu-to-losangeles/tickets-tfu-lax", "country": "USA", "region": "North America"},
    {"city": "San Francisco", "code": "SFO", "slug": "chengdu-to-sanfrancisco/tickets-tfu-sfo", "country": "USA", "region": "North America"},
    {"city": "New York JFK", "code": "JFK", "slug": "chengdu-to-newyork/tickets-tfu-jfk", "country": "USA", "region": "North America"},
    {"city": "Vancouver", "code": "YVR", "slug": "chengdu-to-vancouver/tickets-tfu-yvr", "country": "Canada", "region": "North America"},
    {"city": "Toronto", "code": "YYZ", "slug": "chengdu-to-toronto/tickets-tfu-yyz", "country": "Canada", "region": "North America"},
    {"city": "Chicago", "code": "ORD", "slug": "chengdu-to-chicago/tickets-tfu-ord", "country": "USA", "region": "North America"},
    {"city": "Seattle", "code": "SEA", "slug": "chengdu-to-seattle/tickets-tfu-sea", "country": "USA", "region": "North America"},
]


def _generate_js_script(destinations: list[dict], dates: list[str]) -> str:
    """Generate the Node.js Playwright script for scraping trip.com."""
    import os
    base_dir = os.path.dirname(os.path.abspath(__file__))
    playwright_abs_path = os.path.join(base_dir, "node_modules", "playwright").replace("\\", "/")

    dests_json = json.dumps(destinations)
    dates_json = json.dumps(dates)

    return f"""
const {{ chromium }} = require('{playwright_abs_path}');

const destinations = {dests_json};
const dates = {dates_json};

async function scrapeRoute(browser, dest, date) {{
  const page = await browser.newPage();
  try {{
    const url = `https://www.trip.com/flights/${{dest.slug}}/?depdate=${{date}}&cabin=y&curr=CNY`;
    await page.goto(url, {{ waitUntil: 'domcontentloaded', timeout: 30000 }});
    await page.waitForTimeout(9000);

    const [yr, mo, dy] = date.split('-').map(Number);
    const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    const targetStr = `${{monthNames[mo-1]}} ${{dy}}`;

    // Navigate date bar using dispatchEvent (NOT .click() — see SKILL.md lessons)
    for (let i = 0; i < 60; i++) {{
      const items = await page.evaluate(() =>
        Array.from(document.querySelectorAll('#target-price-calender .calendar-item-wrapper'))
          .map(el => el.innerText?.trim())
      );
      if (items.some(t => t && t.includes(targetStr))) break;
      const moved = await page.evaluate(() => {{
        const icon = document.querySelector('#target-price-calender i.fi-icon_more_line');
        if (!icon) return false;
        icon.parentElement.dispatchEvent(new MouseEvent('click', {{ bubbles: true, cancelable: true, view: window }}));
        return true;
      }});
      if (!moved) break;
      await page.waitForTimeout(400);
    }}

    // Click target date
    const clicked = await page.evaluate(({{ ts }}) => {{
      const items = document.querySelectorAll('#target-price-calender .calendar-item-wrapper');
      for (const item of items) {{
        if (item.innerText?.includes(ts)) {{
          item.dispatchEvent(new MouseEvent('click', {{ bubbles: true, cancelable: true }}));
          return true;
        }}
      }}
      return false;
    }}, {{ ts: targetStr }});

    if (!clicked) {{
      return {{ dest: dest.city, code: dest.code, date, price: null, count: 0, error: targetStr + ' not found' }};
    }}

    // Wait for flight results to load (12s — shorter causes 0-card false negatives)
    await page.waitForTimeout(12000);

    // Extract cheapest price + departure time, duration, stops
    const result = await page.evaluate(() => {{
      const cards = document.querySelectorAll('.result-item.J_FlightItem');
      let cheapest = Infinity;
      let cheapestData = null;
      for (const c of cards) {{
        const m = c.innerText.match(/CNY\\s*([\\d,]+)/);
        if (m) {{
          const p = parseInt(m[1].replace(/,/g, ''));
          if (p < cheapest) {{
            cheapest = p;
            // Airline: stable partial class match
            const airlineEl = c.querySelector('[class*="flight-info-airline__flights"]');
            const airline = airlineEl ? airlineEl.innerText.trim() : '';
            // Duration: stable partial class match
            const durEl = c.querySelector('[class*="duration"]');
            const duration = durEl ? durEl.innerText.trim().split('\\n')[0].trim() : '';
            // Times from regex on full text — first = depart, second = arrive
            const timeMatches = [...c.innerText.matchAll(/(\\d{{2}}:\\d{{2}})/g)];
            const depTime = timeMatches.length > 0 ? timeMatches[0][1] : '';
            const arrTime = timeMatches.length > 1 ? timeMatches[1][1] : '';
            // Stops
            const txt = c.innerText;
            const isNonstop = /nonstop/i.test(txt);
            const stopMatch = txt.match(/(\\d+)\\s*stop/i);
            const stops = isNonstop ? 0 : (stopMatch ? parseInt(stopMatch[1]) : 1);
            cheapestData = {{ airline, depTime, arrTime, duration, stops }};
          }}
        }}
      }}
      if (!cheapestData) return {{ price: null, count: cards.length, airline: '', depTime: '', arrTime: '', duration: '', stops: 0 }};
      return {{ price: cheapest, count: cards.length, ...cheapestData }};
    }});

    return {{ dest: dest.city, code: dest.code, date, ...result }};
  }} catch (e) {{
    return {{ dest: dest.city, code: dest.code, date, price: null, count: 0, error: e.message.slice(0, 120) }};
  }} finally {{
    await page.close();
  }}
}}

(async () => {{
  const browser = await chromium.launch({{ headless: true }});
  const allResults = [];

  for (let i = 0; i < destinations.length; i++) {{
    const dest = destinations[i];
    console.error(`\\n[${{i+1}}/${{destinations.length}}] ${{dest.city}}`);

    for (const date of dates) {{
      const r = await scrapeRoute(browser, dest, date);
      console.error(`  ${{date}}: ${{r.price != null ? 'CNY ' + r.price : (r.error || 'null')}} (${{r.count}} cards)`);
      allResults.push(r);
    }}
  }}

  await browser.close();
  console.log(JSON.stringify({{ results: allResults }}));
}})();
"""


async def scrape_trip_dates(dates: list[str], destinations: list[dict] | None = None):
    """Run the Playwright scraper and insert results into the database."""
    if not destinations:
        destinations = TRIP_DESTINATIONS

    await init_db()
    db = await get_db()

    total = len(destinations) * len(dates)
    job_id = await create_scrape_job(db, total)
    logger.info(f"trip.com scrape job {job_id}: {len(destinations)} destinations x {len(dates)} dates = {total} searches")

    try:
        # Generate and write the JS script
        script = _generate_js_script(destinations, dates)
        script_path = os.path.join(tempfile.gettempdir(), "pw_trip_scrape.js")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script)

        # Run the Node.js script
        logger.info(f"Running Playwright script: {script_path}")
        process = await asyncio.create_subprocess_exec(
            NODE_EXE, script_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Read stderr in background for progress logging
        stderr_lines = []
        async def read_stderr():
            while True:
                line = await process.stderr.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                stderr_lines.append(text)
                logger.info(text)

        stderr_task = asyncio.create_task(read_stderr())

        # Read all stdout
        stdout_chunks = []
        while True:
            chunk = await process.stdout.read(4096)
            if not chunk:
                break
            stdout_chunks.append(chunk)

        await process.wait()
        await stderr_task
        stdout_data = b"".join(stdout_chunks)

        if process.returncode != 0:
            logger.error(f"Playwright script exited with code {process.returncode}")
            await complete_scrape_job(db, job_id, "failed", f"Exit code {process.returncode}")
            return

        # Parse JSON output
        stdout_text = stdout_data.decode("utf-8", errors="replace").strip()
        try:
            data = json.loads(stdout_text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse script output: {e}")
            logger.error(f"Raw output (first 500 chars): {stdout_text[:500]}")
            await complete_scrape_job(db, job_id, "failed", f"JSON parse error: {e}")
            return

        results = data.get("results", [])
        logger.info(f"Received {len(results)} results from Playwright script")

        # Convert results to FlightOffer objects and insert into DB
        offers = []
        processed = 0
        for r in results:
            processed += 1
            if r.get("price") is not None:
                # departure_time stored as "HH:MM" (Beijing time, UTC+8)
                dep_time = r.get("depTime", "")
                arr_time = r.get("arrTime", "")
                offer = FlightOffer(
                    origin="TFU",
                    destination=r["code"],
                    departure_date=r["date"],
                    price_original=float(r["price"]),
                    currency_original="CNY",
                    price_cny=float(r["price"]),
                    airline=r.get("airline", "Unknown"),
                    departure_time=dep_time,
                    arrival_time=arr_time,
                    duration=r.get("duration", ""),
                    stops=r.get("stops", 0),
                    source="trip",
                    fetched_at=datetime.utcnow().isoformat(),
                )
                offers.append(offer)

            if processed % 10 == 0:
                await update_scrape_job_progress(db, job_id, processed, len(offers))

        if offers:
            await bulk_upsert_offers(db, offers)
            logger.info(f"Inserted {len(offers)} offers into database (source='trip')")

        await update_scrape_job_progress(db, job_id, processed, len(offers))
        await complete_scrape_job(db, job_id, "completed")
        logger.info(f"Scrape job {job_id} completed: {len(offers)} offers from {len(results)} searches")

        # Print summary
        successes = [r for r in results if r.get("price") is not None]
        failures = [r for r in results if r.get("price") is None]
        logger.info(f"Summary: {len(successes)} prices found, {len(failures)} no data")
        if failures:
            no_data_items = [r["dest"] + " (" + r["date"] + ")" for r in failures[:10]]
            logger.info("No data for: " + ", ".join(no_data_items))

    except Exception as e:
        logger.error(f"Scrape failed: {e}")
        await complete_scrape_job(db, job_id, "failed", str(e))
    finally:
        await db.close()
        # Clean up temp script
        try:
            os.remove(script_path)
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scrape_dates_trip.py DATE1 [DATE2 ...]")
        print("Example: python scrape_dates_trip.py 2026-04-30 2026-05-01")
        sys.exit(1)

    dates = sys.argv[1:]
    # Validate date format
    for d in dates:
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            print(f"Invalid date format: {d} (expected YYYY-MM-DD)")
            sys.exit(1)

    asyncio.run(scrape_trip_dates(dates))
