"""FastAPI route handlers for the flight price monitor."""

import asyncio
import logging
import re

from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from config import BASE_DIR
from db.database import get_db
from db import queries
from scrapers import orchestrator

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _format_duration(value: str) -> str:
    """Convert ISO 8601 duration (PT22H35M) to human-readable (22h 35m).
    Passes through strings that are already human-readable."""
    if not value:
        return ""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", value, re.IGNORECASE)
    if not m:
        return value  # already human-readable (e.g. "4h 40m")
    hours = int(m.group(1) or 0)
    mins  = int(m.group(2) or 0)
    if hours and mins:
        return f"{hours}h {mins}m"
    if hours:
        return f"{hours}h"
    return f"{mins}m"


templates.env.filters["format_duration"] = _format_duration


@router.get("/", response_class=RedirectResponse)
async def root():
    return RedirectResponse(url="/flights")


@router.get("/flights", response_class=HTMLResponse)
async def flights_overview(
    request: Request,
    region: str | None = None,
    max_stops: int | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    sort_by: str = "price_cny",
    sort_order: str = "asc",
    source: str | None = None,
):
    db = await get_db()
    try:
        flights = await queries.get_cheapest_per_destination(
            db,
            region=region,
            max_stops=max_stops,
            min_price=min_price,
            max_price=max_price,
            sort_by=sort_by,
            sort_order=sort_order,
            source=source,
        )
        regions = await queries.get_regions(db)
        last_updated = await queries.get_last_scrape_time(db)
        is_running = orchestrator.is_scrape_running()

        return templates.TemplateResponse("index.html", {
            "request": request,
            "flights": flights,
            "regions": regions,
            "selected_region": region,
            "max_stops": max_stops,
            "min_price": min_price,
            "max_price": max_price,
            "sort_by": sort_by,
            "sort_order": sort_order,
            "last_updated": last_updated,
            "is_running": is_running,
            "source": source,
        })
    finally:
        await db.close()


@router.get("/flights/date-search", response_class=HTMLResponse)
async def date_search(
    request: Request,
    date_from: str | None = None,
    date_to: str | None = None,
    region: str | None = None,
    max_stops: str | None = None,
    min_price: str | None = None,
    max_price: str | None = None,
    sort_by: str = "price_cny",
    sort_order: str = "asc",
    source: str | None = None,
    dests: list[str] | None = Query(default=None),
):
    db = await get_db()
    try:
        regions = await queries.get_regions(db)
        flights = []

        # Parse optional numeric params — empty strings from the form become None
        max_stops_int = int(max_stops) if max_stops and max_stops.strip() else None
        min_price_f = float(min_price) if min_price and min_price.strip() else None
        max_price_f = float(max_price) if max_price and max_price.strip() else None

        # Normalise: if only one date given, search that single day
        effective_from = date_from or ""
        effective_to = date_to if date_to else effective_from

        if effective_from:
            flights = await queries.get_cheapest_per_destination_by_dates(
                db,
                date_from=effective_from,
                date_to=effective_to,
                region=region,
                max_stops=max_stops_int,
                min_price=min_price_f,
                max_price=max_price_f,
                sort_by=sort_by,
                sort_order=sort_order,
                source=source,
                destinations=dests,
            )

        return templates.TemplateResponse("date_search.html", {
            "request": request,
            "flights": flights,
            "regions": regions,
            "date_from": date_from or "",
            "date_to": date_to or "",
            "selected_region": region,
            "max_stops": max_stops_int,
            "min_price": min_price_f,
            "max_price": max_price_f,
            "sort_by": sort_by,
            "sort_order": sort_order,
            "searched": effective_from != "",
            "source": source,
            "dests": dests or [],
        })
    finally:
        await db.close()


@router.get("/flights/{iata_code}", response_class=HTMLResponse)
async def destination_detail(request: Request, iata_code: str):
    db = await get_db()
    try:
        destination = await queries.get_destination(db, iata_code.upper())
        if not destination:
            return HTMLResponse("<h1>Destination not found</h1>", status_code=404)

        offers = await queries.get_offers_for_destination(db, iata_code.upper())

        # Group offers by month for the price summary bar
        monthly_summary: dict[str, dict] = {}
        for offer in offers:
            month_key = offer["departure_date"][:7]  # "YYYY-MM"
            if month_key not in monthly_summary:
                monthly_summary[month_key] = {
                    "month": month_key,
                    "min_price": offer["price_cny"],
                    "max_price": offer["price_cny"],
                    "count": 0,
                }
            entry = monthly_summary[month_key]
            entry["min_price"] = min(entry["min_price"], offer["price_cny"])
            entry["max_price"] = max(entry["max_price"], offer["price_cny"])
            entry["count"] += 1
        monthly = sorted(monthly_summary.values(), key=lambda x: x["month"])

        # Compute global price range for color coding
        all_prices = [m["min_price"] for m in monthly] if monthly else [0]
        global_min = min(all_prices)
        global_max = max(all_prices) if max(all_prices) != global_min else global_min + 1

        return templates.TemplateResponse("destination_detail.html", {
            "request": request,
            "destination": destination,
            "offers": offers,
            "monthly": monthly,
            "global_min": global_min,
            "global_max": global_max,
        })
    finally:
        await db.close()


@router.post("/scrape/start")
async def start_scrape():
    if orchestrator.is_scrape_running():
        return RedirectResponse(url="/scrape/status", status_code=303)

    # Launch scrape in background
    asyncio.create_task(orchestrator.run_scrape())
    return RedirectResponse(url="/scrape/status", status_code=303)


@router.get("/scrape/status", response_class=HTMLResponse)
async def scrape_status(request: Request):
    db = await get_db()
    try:
        job = await queries.get_latest_scrape_job(db)
        is_running = orchestrator.is_scrape_running()
        return templates.TemplateResponse("scrape_status.html", {
            "request": request,
            "job": job,
            "is_running": is_running,
        })
    finally:
        await db.close()


@router.get("/api/scrape/status")
async def scrape_status_api():
    db = await get_db()
    try:
        job = await queries.get_latest_scrape_job(db)
        return JSONResponse({
            "is_running": orchestrator.is_scrape_running(),
            "job": job,
        })
    finally:
        await db.close()
