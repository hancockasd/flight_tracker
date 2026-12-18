"""Application configuration via pydantic-settings + .env file."""

from pathlib import Path
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # Amadeus API
    amadeus_client_id: str = ""
    amadeus_client_secret: str = ""
    amadeus_hostname: str = "test"  # "test" or "production"

    # Skyscanner via RapidAPI (optional)
    rapidapi_key: str = ""
    skyscanner_enabled: bool = False

    # Database
    db_path: str = str(BASE_DIR / "data" / "flight_tracker.db")

    # Origin airports (comma-separated for multiple, e.g. "CTU,TFU")
    origin_iata: str = "TFU"

    # Scraping
    max_concurrent_requests: int = 5
    request_delay_seconds: float = 0.5
    search_months_ahead: int = 6

    # Currency
    eur_to_cny_rate: float = 7.85  # fallback hardcoded rate

    # Node.js / Playwright paths (for scrape_dates_trip.py)
    node_exe: str = r"C:\Program Files\nodejs\node.exe"
    playwright_path: str = r"C:/Users/I572226/AppData/Roaming/npm/node_modules/playwright"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def origin_iata_list(self) -> list[str]:
        return [code.strip().upper() for code in self.origin_iata.split(",") if code.strip()]

    model_config = {"env_file": str(BASE_DIR / ".env"), "env_file_encoding": "utf-8"}


settings = Settings()
