from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Get the backend root directory
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    DATABASE_URL: str

    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_MAPS_API_KEY: str | None = None
    GOOGLE_PLACES_API_KEY: str | None = None

    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # OpenStreetMap Overpass API
    OVERPASS_URL: str = "https://overpass-api.de/api/interpreter"
    PLACE_SEARCH_RADIUS_METERS: int = 25000
    PLACE_SEARCH_TIMEOUT_SECONDS: int = 45
    MAX_PLACES_PER_SEARCH: int = 100

    # Geoapify Places API (fallback provider)
    GEOAPIFY_API_KEY: str | None = None
    GEOAPIFY_PLACES_LIMIT: int = 100

    SECRET_KEY: str

    # Browser origins that are explicitly permitted to call the API.
    # Native Android clients do not use browser CORS.
    CORS_ORIGINS: list[str] = Field(default_factory=list)

    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
