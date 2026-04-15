"""
Centralized configuration management with environment variable support
"""

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support"""

    # API settings
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "Job Scraper API"
    VERSION: str = "3.0.0"

    # Security
    API_KEY: str = Field(
        default="test-api-key-local-dev",
        description="API key for authentication"
    )
    ALLOWED_ORIGINS: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:8000"],
        description="Allowed CORS origins"
    )

    # Ingest API
    INGEST_API_URL: str = Field(
        default="http://localhost:8000/api/v1/jobs/ingest",
        description="Target ingest API URL"
    )
    INGEST_TIMEOUT: int = Field(
        default=30,
        ge=5,
        le=120,
        description="Timeout for ingest API requests (seconds)"
    )

    # Server
    HOST: str = Field(default="0.0.0.0", description="Server host")
    PORT: int = Field(default=8004, ge=1, le=65535, description="Server port")
    LOG_LEVEL: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    )

    # Scraping configuration
    BATCH_SIZE: int = Field(
        default=50,
        ge=10,
        le=500,
        description="Jobs per ingest batch"
    )
    MAX_RETRIES: int = Field(
        default=3,
        ge=0,
        le=10,
        description="Max retry attempts on transient errors"
    )
    RETRY_DELAY_BASE: int = Field(
        default=2,
        ge=1,
        le=30,
        description="Base delay for exponential backoff (seconds)"
    )
    SEARCH_WORKERS: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Concurrent keyword searches (CPU-bound)"
    )
    DETAIL_WORKERS: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Concurrent job detail fetches (I/O-bound)"
    )
    REQUEST_TIMEOUT: int = Field(
        default=30,
        ge=5,
        le=120,
        description="Timeout for HTTP requests (seconds)"
    )
    REQUEST_DELAY: float = Field(
        default=1.0,
        ge=0.1,
        le=10.0,
        description="Delay between requests (seconds)"
    )

    # Rate limiting
    RATE_LIMIT_ENABLED: bool = Field(
        default=True,
        description="Enable rate limiting"
    )
    RATE_LIMIT_REQUESTS: int = Field(
        default=100,
        ge=1,
        description="Max requests per window"
    )
    RATE_LIMIT_WINDOW: int = Field(
        default=60,
        ge=1,
        description="Rate limit window (seconds)"
    )

    class Config:
        case_sensitive = True
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
