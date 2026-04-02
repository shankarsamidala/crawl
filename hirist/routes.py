"""
Hirist API routes
Endpoints for scraping Hirist jobs without ingest
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from hirist.scraper import scrape_category, scrape_all_categories, parse_hirist_job
from schemas import IngestJob, IngestPayload

log = logging.getLogger("hirist-api")
router = APIRouter()

# Load config
CONFIG_PATH = Path(__file__).parent / "config.json"
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)


# Request models
class CategoryRequest(BaseModel):
    category_key: str = Field(..., description="Category key from config (e.g., 'backend_development')")
    max_pages: int = Field(default=50, ge=1, le=100, description="Max pages to scrape")


class AllCategoriesRequest(BaseModel):
    max_pages_per_category: int = Field(default=50, ge=1, le=100)


# Response models
class CategoryResponse(BaseModel):
    category_key: str
    category_name: str
    jobs_found: int
    payload: IngestPayload


class AllCategoriesResponse(BaseModel):
    categories_scraped: int
    total_jobs: int
    payload: IngestPayload


@router.get("/health")
def health():
    """Health check endpoint"""
    return {"status": "ok", "service": "hirist-scraper-api"}


@router.get("/categories")
def get_categories():
    """Get all available categories"""
    enabled_cats = {
        key: {
            "name": cat["name"],
            "category_id": cat["category_id"],
            "enabled": cat["enabled"],
        }
        for key, cat in CONFIG["categories"].items()
        if cat.get("enabled")
    }
    return {"categories": enabled_cats, "total": len(enabled_cats)}


@router.get("/locations")
def get_locations():
    """Get all enabled locations"""
    enabled_locs = {
        key: {"name": loc["name"], "url": loc["url"], "enabled": loc["enabled"]}
        for key, loc in CONFIG["locations"].items()
        if loc.get("enabled")
    }
    return {"locations": enabled_locs, "total": len(enabled_locs)}


@router.post("/scrape/category", response_model=CategoryResponse)
def scrape_category_endpoint(req: CategoryRequest):
    """
    Scrape jobs for a specific category
    Returns jobs in IngestPayload format (NOT posted to ingest API)
    """
    category = CONFIG["categories"].get(req.category_key)
    if not category:
        raise HTTPException(
            status_code=404, detail=f"Category '{req.category_key}' not found"
        )

    if not category.get("enabled"):
        raise HTTPException(
            status_code=400,
            detail=f"Category '{req.category_key}' is disabled in config",
        )

    log.info(f"[HIRIST] Scraping category: {category['name']}")

    jobs_data, total = scrape_category(req.category_key, req.max_pages)

    # Convert to IngestJob models
    jobs = [IngestJob(**job) for job in jobs_data]

    payload = IngestPayload(source="hirist", jobs=jobs)

    log.info(f"[HIRIST] Category '{req.category_key}': {len(jobs)} jobs scraped")

    return CategoryResponse(
        category_key=req.category_key,
        category_name=category["name"],
        jobs_found=len(jobs),
        payload=payload,
    )


@router.get("/scrape/category/{category_key}", response_model=CategoryResponse)
def scrape_category_get(category_key: str, max_pages: int = 50):
    """
    Scrape jobs for a specific category (GET version)
    Returns jobs in IngestPayload format (NOT posted to ingest API)
    """
    req = CategoryRequest(category_key=category_key, max_pages=max_pages)
    return scrape_category_endpoint(req)


@router.post("/scrape/all", response_model=AllCategoriesResponse)
def scrape_all_categories_endpoint(req: AllCategoriesRequest):
    """
    Scrape jobs from all enabled categories
    Returns all jobs in IngestPayload format (NOT posted to ingest API)
    """
    log.info(f"[HIRIST] Starting scrape for all categories (max {req.max_pages_per_category} pages each)")

    jobs_data = scrape_all_categories(req.max_pages_per_category)

    # Convert to IngestJob models
    jobs = [IngestJob(**job) for job in jobs_data]

    payload = IngestPayload(source="hirist", jobs=jobs)

    enabled_categories = sum(
        1 for cat in CONFIG["categories"].values() if cat.get("enabled")
    )

    log.info(f"[HIRIST] All categories: {len(jobs)} total jobs scraped")

    return AllCategoriesResponse(
        categories_scraped=enabled_categories,
        total_jobs=len(jobs),
        payload=payload,
    )


@router.get("/scrape/all", response_model=AllCategoriesResponse)
def scrape_all_get(max_pages_per_category: int = 50):
    """
    Scrape jobs from all enabled categories (GET version)
    """
    req = AllCategoriesRequest(max_pages_per_category=max_pages_per_category)
    return scrape_all_categories_endpoint(req)
