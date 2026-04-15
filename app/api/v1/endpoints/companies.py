"""
Naukri Companies API endpoints
Scrape and return company listings (no ingest, save to JSON)
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.naukri.companies_scraper import (
    scrape_category,
    scrape_all_categories,
    COMPANY_CATEGORIES,
)

log = logging.getLogger("companies-api")
router = APIRouter()


class CategoryScrapeRequest(BaseModel):
    """Request for scraping a single category"""

    category: str = Field(
        ...,
        description="Category key: mnc, startups, fortune_500, unicorns, product, internet",
    )
    max_pages: int = Field(default=999999, ge=1, description="Max pages to scrape (default: unlimited)")
    delay: float = Field(default=1.0, ge=0.5, le=5.0, description="Delay between requests (seconds)")
    fetch_details: bool = Field(default=True, description="Fetch detailed company info (including website URL)")


class AllCategoriesScrapeRequest(BaseModel):
    """Request for scraping all categories"""

    max_pages_per_category: int = Field(default=999999, ge=1, description="Max pages per category (default: unlimited)")
    delay: float = Field(default=1.0, ge=0.5, le=5.0)
    output_dir: str = Field(default="data/companies", description="Output directory for JSON files")
    fetch_details: bool = Field(default=True, description="Fetch detailed company info (including website URL)")


class CategoryScrapeResponse(BaseModel):
    """Response for category scrape"""

    category: str
    category_title: str
    companies_count: int
    metadata: dict
    companies: list[dict]


class AllCategoriesResponse(BaseModel):
    """Response for all categories scrape"""

    summary: dict
    message: str


@router.get("/categories")
def get_categories():
    """
    Get available company categories

    Returns list of available categories with their IDs and descriptions
    """
    return {
        "categories": COMPANY_CATEGORIES,
        "total": len(COMPANY_CATEGORIES),
    }


@router.post("/scrape/category", response_model=CategoryScrapeResponse)
def scrape_single_category(req: CategoryScrapeRequest):
    """
    Scrape a single company category

    Scrapes companies from Naukri company search API and returns the data.
    Does NOT post to ingest API - returns raw company data.

    Available categories:
    - mnc: MNCs actively hiring
    - startups: Startups actively hiring
    - fortune_500: Fortune 500 companies
    - unicorns: Unicorn companies
    - product: Product-based companies
    - internet: Internet companies

    Example:
    ```json
    {
      "category": "mnc",
      "max_pages": 999999,
      "delay": 1.0,
      "fetch_details": true
    }
    ```

    Note: By default, scrapes ALL pages until no more companies found
    """
    if req.category not in COMPANY_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid category. Available: {list(COMPANY_CATEGORIES.keys())}",
        )

    log.info(f"[COMPANIES API] Scraping category: {req.category}")

    # For single category API, don't use incremental saving (return data in response)
    companies, metadata = scrape_category(
        category_key=req.category,
        max_pages=req.max_pages,
        delay=req.delay,
        fetch_details=req.fetch_details,
        output_file=None,  # No incremental saving for API response
    )

    log.info(f"[COMPANIES API] Scraped {len(companies)} companies from {req.category}")

    return CategoryScrapeResponse(
        category=req.category,
        category_title=metadata.get("category_title", ""),
        companies_count=len(companies),
        metadata=metadata,
        companies=companies,
    )


@router.post("/scrape/all", response_model=AllCategoriesResponse)
def scrape_all(req: AllCategoriesScrapeRequest):
    """
    Scrape all company categories and save to JSON files

    This endpoint scrapes all 6 company categories and saves results to JSON files.
    Does NOT post to ingest API - saves raw data to disk.

    Example:
    ```json
    {
      "max_pages_per_category": 999999,
      "delay": 1.0,
      "output_dir": "data/companies",
      "fetch_details": true
    }
    ```

    Note: By default, scrapes ALL pages for each category until no more companies found

    Output:
    - Creates JSON files in output_dir:
      - mnc_companies.json
      - startups_companies.json
      - fortune_500_companies.json
      - unicorns_companies.json
      - product_companies.json
      - internet_companies.json
      - summary.json
    """
    log.info(f"[COMPANIES API] Scraping all categories (max {req.max_pages_per_category} pages each)")

    summary = scrape_all_categories(
        max_pages_per_category=req.max_pages_per_category,
        delay=req.delay,
        output_dir=req.output_dir,
        fetch_details=req.fetch_details,
    )

    message = f"Scraped {summary['total_companies']} companies from {len(summary['categories'])} categories. Files saved to {req.output_dir}/"

    log.info(f"[COMPANIES API] {message}")

    return AllCategoriesResponse(
        summary=summary,
        message=message,
    )


@router.get("/health")
def health():
    """Health check"""
    return {"status": "ok", "service": "naukri-companies-scraper"}
