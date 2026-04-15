"""
Hirist API routes - Unified single endpoint
POST body controls all scraping parameters
"""

import json
import logging
import time
from typing import Optional
from pathlib import Path

import requests as http
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.hirist.scraper import scrape_jobs_bulk
from app.models.schemas import IngestJob, IngestPayload
from app.core.config import settings

log = logging.getLogger("hirist-api")
router = APIRouter()

# Load config for category mapping
CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "services" / "hirist" / "config.json"
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)

# Ingest API URL from global settings
INGEST_URL = settings.INGEST_API_URL




class PipelineRequest(BaseModel):
    """
    Pipeline request - scrape and auto-ingest to database

    Example:
    {
        "urls": [
            "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=1&size=20",
            "https://gladiator.hirist.tech/job/search/?keyword=python&page=0&size=20"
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


class PipelineResponse(BaseModel):
    """Response from pipeline (scrape + ingest)"""

    categories_scraped: int
    total_jobs_found: int
    details_fetched: int
    errors: int
    payload: IngestPayload
    ingest_response: dict = {}


def post_to_ingest(payload: IngestPayload) -> dict:
    """POST payload to ingest API, returns response"""
    try:
        resp = http.post(
            INGEST_URL,
            json=payload.model_dump(),
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        # Always try to parse JSON response for error details
        try:
            body = resp.json()
        except:
            body = resp.text

        # Log error details for 4xx/5xx responses
        if resp.status_code >= 400:
            log.error(f"[INGEST ERROR] Status {resp.status_code}: {body}")

        return {"status": resp.status_code, "body": body}
    except Exception as e:
        log.error(f"[INGEST EXCEPTION] {e}")
        return {"status": 0, "body": str(e)}


@router.get("/health")
def health():
    """Health check endpoint"""
    return {"status": "ok", "service": "hirist-scraper-api-v2"}




@router.post("/pipeline", response_model=PipelineResponse)
def run_pipeline(req: PipelineRequest):
    """
    Full pipeline: scrape jobs → auto-POST to ingest API

    Flexible URL-based scraping supporting multiple Hirist API endpoints.

    POST Body:
    {
        "urls": [
            "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=1&size=20",
            "https://gladiator.hirist.tech/job/search/?keyword=python&page=0&size=20",
            "https://gladiator.hirist.tech/job/cluster/?clusterId=10&page=0&size=20",
            "https://gladiator.hirist.tech/job/location/?locationId=1&page=0&size=20"
        ],
        "max_pages": 10,
        "posting": 3,
        "fetch_details": false
    }

    Supported URL Types:
      - Category: /job/category/?categoryId={1-17}
      - Search: /job/search/?keyword={keyword}
      - Cluster: /job/cluster/?clusterId={id}
      - Location: /job/location/?locationId={id}

    Posting Filter:
      0  - All postings
      3  - Last 3 days
      7  - Last week
      15 - Last 2 weeks
      30 - Last month

    Returns:
      - Jobs scraped and auto-ingested to database
      - Ingest API response with status
    """

    pipeline_start = time.time()

    log.info("=" * 60)
    log.info(f"[HIRIST PIPELINE] Starting")
    log.info(f"  URLs: {len(req.urls)}")
    log.info(f"  Max pages: {req.max_pages}")
    log.info(f"  Posting filter: {req.posting} days")
    log.info(f"  Fetch details: {req.fetch_details}")
    log.info("=" * 60)

    # Extract category IDs from URLs
    category_ids = []
    for url in req.urls:
        if 'categoryId=' in url:
            try:
                cat_id = int(url.split('categoryId=')[1].split('&')[0])
                category_ids.append(cat_id)
            except Exception as e:
                log.warning(f"Could not parse categoryId from {url}: {e}")

    if not category_ids:
        log.warning("[HIRIST] No valid category URLs found")
        return PipelineResponse(
            categories_scraped=0,
            total_jobs_found=0,
            details_fetched=0,
            errors=0,
            payload=IngestPayload(source="hirist", jobs=[]),
            ingest_response={"status": 0, "body": "No valid URLs provided"},
        )

    # Scrape jobs
    scrape_start = time.time()
    jobs_data, stats = scrape_jobs_bulk(
        category_ids=category_ids,
        max_pages=req.max_pages,
        posting_days=req.posting,
        fetch_details=req.fetch_details,
    )
    scrape_time = time.time() - scrape_start

    # Convert to IngestJob models
    jobs = [IngestJob(**job) for job in jobs_data]
    payload = IngestPayload(source="hirist", jobs=jobs)

    log.info("-" * 60)
    log.info(f"[SCRAPE DONE] {len(jobs)} jobs in {scrape_time:.1f}s")
    log.info("-" * 60)

    # Post to ingest API
    ingest_start = time.time()
    ingest_result = post_to_ingest(payload)
    ingest_time = time.time() - ingest_start

    total_time = time.time() - pipeline_start

    log.info(f"[INGEST] Posted {len(jobs)} jobs → {ingest_result['status']} ({ingest_time:.1f}s)")
    log.info("=" * 60)
    log.info(f"[PIPELINE COMPLETE]")
    log.info(f"  Categories: {stats['categories_scraped']}")
    log.info(f"  Jobs found: {stats['total_jobs_found']}")
    log.info(f"  Details fetched: {stats['details_fetched']}")
    log.info(f"  Errors: {stats['errors']}")
    log.info(f"  Scrape time: {scrape_time:.1f}s")
    log.info(f"  Ingest time: {ingest_time:.1f}s")
    log.info(f"  Total time: {total_time:.1f}s")
    log.info("=" * 60)

    return PipelineResponse(
        categories_scraped=stats["categories_scraped"],
        total_jobs_found=stats["total_jobs_found"],
        details_fetched=stats["details_fetched"],
        errors=stats["errors"],
        payload=payload,
        ingest_response=ingest_result,
    )
