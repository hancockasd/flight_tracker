const { chromium } = require('C:/Users/I572226/AppData/Roaming/npm/node_modules/playwright');

// Args: origin destination date
// e.g. node ctrip_search.js TFU BKK 2026-04-19
const [,, origin, destination, date] = process.argv;

if (!origin || !destination || !date) {
  console.log(JSON.stringify({ error: 'Usage: node ctrip_search.js ORIGIN DEST YYYY-MM-DD' }));
  process.exit(1);
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    locale: 'zh-CN',
  });
  const page = await context.newPage();

  try {
    const orig = origin.toLowerCase();
    const dest = destination.toLowerCase();
    const url = `https://flights.ctrip.com/online/list/oneway-${orig}-${dest}?depdate=${date}&cabin=y&adult=1&child=0&infant=0`;

    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });

    // Wait for flight items to appear (up to 20s)
    try {
      await page.waitForSelector('.flight-item', { timeout: 20000 });
    } catch (e) {
      // Page may have loaded but no flights found
      console.log(JSON.stringify({ flights: [], source: 'ctrip', note: 'no flight items found' }));
      return;
    }

    // Small extra wait for prices to render
    await page.waitForTimeout(2000);

    const flights = await page.evaluate((depDate) => {
      const items = document.querySelectorAll('.flight-item');
      const results = [];

      items.forEach(item => {
        try {
          // Airline name
          const airlineEl = item.querySelector('.airline-name span');
          const airline = airlineEl ? airlineEl.textContent.trim() : '';

          // Flight number — first text node inside .plane-No (strip aircraft type appended after)
          const flightNoEl = item.querySelector('.plane-No');
          let flightNo = '';
          if (flightNoEl) {
            // Take only the first text node to avoid aircraft type string (e.g. "9C7501空客320(中)")
            const rawText = flightNoEl.childNodes[0] ? flightNoEl.childNodes[0].textContent.trim() : flightNoEl.textContent.trim();
            // Flight numbers are 2-letter airline code + digits, e.g. VZ3681, 9C7501
            const fnMatch = rawText.match(/^([A-Z0-9]{2}\d{3,4})/i);
            flightNo = fnMatch ? fnMatch[1].toUpperCase() : rawText.replace(/\s+/g, '').substring(0, 8);
          }

          // Departure time
          const depTimeEl = item.querySelector('.depart-box .time');
          const depTime = depTimeEl ? depTimeEl.textContent.trim() : '';

          // Arrival time — strip "+1天" etc
          const arrTimeEl = item.querySelector('.arrive-box .time');
          const arrTimeRaw = arrTimeEl ? arrTimeEl.textContent.trim() : '';
          const arrTime = arrTimeRaw.replace(/\s*\+\d+天?/, '').trim();

          // Duration e.g. "3小时5分"
          const durationEl = item.querySelector('.flight-consume');
          const durationRaw = durationEl ? durationEl.textContent.trim() : '';

          // Parse duration to ISO 8601 — e.g. "3小时5分" -> "PT3H5M"
          let duration = '';
          if (durationRaw) {
            const hMatch = durationRaw.match(/(\d+)\s*小时/);
            const mMatch = durationRaw.match(/(\d+)\s*分/);
            const h = hMatch ? parseInt(hMatch[1]) : 0;
            const m = mMatch ? parseInt(mMatch[1]) : 0;
            if (h || m) duration = `PT${h > 0 ? h + 'H' : ''}${m > 0 ? m + 'M' : ''}`;
          }

          // Price — in .flight-price .price, extract number after ¥
          const priceEl = item.querySelector('.flight-price .price');
          let price = 0;
          if (priceEl) {
            const priceText = priceEl.textContent.replace(/[^\d]/g, '').trim();
            price = priceText ? parseInt(priceText) : 0;
          }

          // Stops — check transfer text
          const transferEl = item.querySelector('[id^="transfer-text-"]');
          const transferText = transferEl ? transferEl.textContent.trim() : '';
          let stops = 0;
          let transitCities = [];
          if (transferText && transferText.length > 0) {
            // e.g. "经广州" or "1经停"
            stops = 1;
            transitCities = [transferText];
          }

          // Build departure_time and arrival_time as full datetime strings
          const depDatetime = depDate + 'T' + depTime + ':00';
          const arrDatetime = depDate + 'T' + arrTime + ':00';

          if (airline && price > 0) {
            results.push({
              airline,
              flight_number: flightNo,
              departure_time: depDatetime,
              arrival_time: arrDatetime,
              duration,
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

    console.log(JSON.stringify({ flights, source: 'ctrip' }));

  } catch (e) {
    console.log(JSON.stringify({ error: e.message, flights: [], source: 'ctrip' }));
  } finally {
    await browser.close();
  }
})();
