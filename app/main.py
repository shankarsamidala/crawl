"""
Job Scraper API - Naukri + Hirist
FastAPI application entry point
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.logging_config import setup_logging, get_logger
from app.core.middleware import RequestIDMiddleware
from app.utils.http import close_http_client

# Configure logging
setup_logging(settings.LOG_LEVEL)
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events.
    """
    # Startup
    log.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}")
    log.info(f"Ingest API: {settings.INGEST_API_URL}")
    log.info(f"API Key auth: enabled")
    
    yield
    
    # Shutdown
    log.info("Shutting down application...")
    await close_http_client()
    log.info("Shutdown complete")


# Create FastAPI application
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Unified job board scraper API for Naukri and Hirist",
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Add request ID middleware (must be first)
app.add_middleware(RequestIDMiddleware)

# Add CORS middleware with restricted origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=False,  # Security: don't allow credentials with dynamic origins
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
    max_age=3600,
)

# Include API v1 router
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["Status"])
async def root():
    """Root endpoint - service info"""
    return {
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "running",
        "docs": "/docs",
    }

