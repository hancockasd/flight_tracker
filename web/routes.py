"""FastAPI route handlers for the flight price monitor."""

import asyncio
import logging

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
