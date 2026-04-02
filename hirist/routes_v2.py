"""
Hirist API routes - Unified single endpoint
POST body controls all scraping parameters
"""

import logging
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from hirist.scraper import scrape_jobs_bulk
from schemas import IngestJob, IngestPayload

log = logging.getLogger("hirist-api")
router = APIRouter()


class BulkScrapeRequest(BaseModel):
    """
    Single unified request for bulk job scraping

    Example:
    {
        "urls": [
            "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=1&size=20",
            "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=7&size=20"
        ],
        "max_pages": 10,
        "posting": 3,
        "fetch_details": false
    }
    """

    urls: list[str] = Field(
        ...,
        description="List of gladiator API URLs to scrape",
        min_length=1,
    )
    max_pages: int = Field(
        default=10, ge=1, le=100, description="Max pages to scrape per URL"
    )
    posting: int = Field(
        default=0,
        ge=0,
        description="Filter jobs by posting age in days (0=all, 3, 7, 15, 30)",
    )
    fetch_details: bool = Field(
        default=False,
        description="Fetch full job details (description, etc.). Warning: slower!",
    )


class BulkScrapeResponse(BaseModel):
    """Response from bulk scraping"""

    categories_scraped: int
    total_jobs_found: int
    details_fetched: int
    errors: int
    payload: IngestPayload


@router.get("/health")
def health():
    """Health check endpoint"""
    return {"status": "ok", "service": "hirist-scraper-api-v2"}


@router.post("/scrape", response_model=BulkScrapeResponse)
def scrape_jobs(req: BulkScrapeRequest):
    """
    ✨ UNIFIED SCRAPING ENDPOINT ✨

    Single endpoint to scrape jobs using gladiator API URLs

    POST Body:
    {
        "urls": [
            "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=1&size=20",
            "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=7&size=20"
        ],
        "max_pages": 10,
        "posting": 3,
        "fetch_details": false
    }

    Working URLs:
      - Category: /job/category/?page=0&industry=&categoryId={1-17}&size=20

    Posting Filter:
      0  - All postings
      3  - Last 3 days
      7  - Last week
      15 - Last 2 weeks
      30 - Last month

    Returns:
      - Jobs in IngestPayload format (source: "hirist")
      - NOT posted to ingest API
      - Ready for manual ingestion or testing
    """

    log.info(f"[HIRIST] Bulk scrape request:")
    log.info(f"  URLs: {len(req.urls)}")
    log.info(f"  Max pages: {req.max_pages}")
    log.info(f"  Posting filter: {req.posting} days")
    log.info(f"  Fetch details: {req.fetch_details}")

    # Extract category IDs from URLs
    category_ids = []
    for url in req.urls:
        if 'categoryId=' in url:
            try:
                cat_id = int(url.split('categoryId=')[1].split('&')[0])
                category_ids.append(cat_id)
            except:
                log.warning(f"Could not parse categoryId from {url}")

    if not category_ids:
        return BulkScrapeResponse(
            categories_scraped=0,
            total_jobs_found=0,
            details_fetched=0,
            errors=0,
            payload=IngestPayload(source="hirist", jobs=[]),
        )

    # Call bulk scraper
    jobs_data, stats = scrape_jobs_bulk(
        category_ids=category_ids,
        max_pages=req.max_pages,
        posting_days=req.posting,
        fetch_details=req.fetch_details,
    )

    # Convert to IngestJob models
    jobs = [IngestJob(**job) for job in jobs_data]

    payload = IngestPayload(source="hirist", jobs=jobs)

    log.info(f"[HIRIST] Scrape complete: {len(jobs)} jobs returned")

    return BulkScrapeResponse(
        categories_scraped=stats["categories_scraped"],
        total_jobs_found=stats["total_jobs_found"],
        details_fetched=stats["details_fetched"],
        errors=stats["errors"],
        payload=payload,
    )
