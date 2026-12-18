/**
 * Persistent browser server for flight scraping.
 * Reads JSON requests from stdin, one per line.
 * Writes JSON results to stdout, one per line.
 *
 * Request format:  {"id": "1", "origin": "TFU", "destination": "BKK", "date": "2026-05-01"}
 * Response format: {"id": "1", "flights": [...], "source": "ctrip"}
 *                  {"id": "1", "error": "...", "flights": []}
 * Special:         {"cmd": "shutdown"} → gracefully closes browser and exits
 */

const { chromium } = require('C:/Users/I572226/AppData/Roaming/npm/node_modules/playwright');
const readline = require('readline');

const DELAY_MS = 3000; // polite delay between searches

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

function parseDuration(raw) {
  if (!raw) return '';
  const hMatch = raw.match(/(\d+)\s*小时/);
  const mMatch = raw.match(/(\d+)\s*分/);
  const h = hMatch ? parseInt(hMatch[1]) : 0;
  const m = mMatch ? parseInt(mMatch[1]) : 0;
  if (!h && !m) return '';
  return `PT${h > 0 ? h + 'H' : ''}${m > 0 ? m + 'M' : ''}`;
}

async function scrapeFlights(page, origin, destination, date) {
  const url = `https://flights.ctrip.com/online/list/oneway-${origin.toLowerCase()}-${destination.toLowerCase()}?depdate=${date}&cabin=y&adult=1&child=0&infant=0`;

  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });

  // Wait for flight items or a "no results" indicator to be attached to DOM
  // (items start hidden and become visible as JS renders them — use 'attached' not default 'visible')
  try {
    await page.waitForSelector('.flight-item, .search-no-data, .no-result', { state: 'attached', timeout: 25000 });
  } catch (e) {
    process.stderr.write(`waitForSelector timeout for ${origin}->${destination} ${date}\n`);
    return [];
  }

  // Wait for prices and additional flights to fully render
  await page.waitForTimeout(6000);

  const itemCount = await page.locator('.flight-item').count();
  process.stderr.write(`${origin}->${destination} ${date}: ${itemCount} flight items found\n`);

  const flights = await page.evaluate((depDate) => {
    const items = document.querySelectorAll('.flight-item');
    const results = [];

    items.forEach(item => {
      try {
        const airlineEl = item.querySelector('.airline-name span');
        const airline = airlineEl ? airlineEl.textContent.trim() : '';

        const flightNoEl = item.querySelector('.plane-No');
        let flightNo = '';
        if (flightNoEl) {
          const raw = flightNoEl.childNodes[0] ? flightNoEl.childNodes[0].textContent.trim() : flightNoEl.textContent.trim();
          const fnMatch = raw.match(/^([A-Z0-9]{2}\d{3,4})/i);
          flightNo = fnMatch ? fnMatch[1].toUpperCase() : raw.replace(/\s+/g, '').substring(0, 8);
        }

        const depTimeEl = item.querySelector('.depart-box .time');
        const depTime = depTimeEl ? depTimeEl.textContent.trim() : '';

        const arrTimeEl = item.querySelector('.arrive-box .time');
        const arrTimeRaw = arrTimeEl ? arrTimeEl.textContent.trim() : '';
        const arrTime = arrTimeRaw.replace(/\s*\+\d+天?/, '').trim();

        const durationEl = item.querySelector('.flight-consume');
        const durationRaw = durationEl ? durationEl.textContent.trim() : '';

        const priceEl = item.querySelector('.flight-price .price');
        let price = 0;
        if (priceEl) {
          const priceText = priceEl.textContent.replace(/[^\d]/g, '').trim();
          price = priceText ? parseInt(priceText) : 0;
        }

        const transferEl = item.querySelector('[id^="transfer-text-"]');
        const transferText = transferEl ? transferEl.textContent.trim() : '';
        const stops = (transferText && transferText.length > 0) ? 1 : 0;
        const transitCities = stops > 0 ? [transferText] : [];

        if (airline && price > 0) {
          results.push({
            airline,
            flight_number: flightNo,
            departure_time: depDate + 'T' + depTime + ':00',
            arrival_time: depDate + 'T' + arrTime + ':00',
            duration_raw: durationRaw,
            price_cny: price,
            stops,
            transit_cities: JSON.stringify(transitCities),
          });
        }
      } catch (e) {
        // skip malformed item
      }
    });
    return results;
  }, date);

  // Parse durations in JS context outside evaluate
  return flights.map(f => ({
    ...f,
    duration: parseDuration(f.duration_raw),
    duration_raw: undefined,
  }));
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    locale: 'zh-CN',
  });
  const page = await context.newPage();

  // Signal ready
  process.stdout.write(JSON.stringify({ status: 'ready' }) + '\n');

  const rl = readline.createInterface({ input: process.stdin, terminal: false });

  for await (const line of rl) {
    const trimmed = line.trim();
    if (!trimmed) continue;

    let req;
    try {
      req = JSON.parse(trimmed);
    } catch (e) {
      process.stdout.write(JSON.stringify({ error: 'invalid JSON' }) + '\n');
      continue;
    }

    if (req.cmd === 'shutdown') {
      await browser.close();
      process.exit(0);
    }

    const { id, origin, destination, date } = req;
    try {
      const flights = await scrapeFlights(page, origin, destination, date);
      process.stdout.write(JSON.stringify({ id, flights, source: 'ctrip' }) + '\n');
    } catch (e) {
      process.stdout.write(JSON.stringify({ id, error: e.message, flights: [] }) + '\n');
    }

    await sleep(DELAY_MS);
  }

  await browser.close();
})();
