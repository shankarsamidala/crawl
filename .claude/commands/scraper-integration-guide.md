# Job Scraper Integration Guide

This guide explains how to integrate a new job board scraper into the unified scraper platform.

## Architecture Overview

The platform follows a **unified ingest schema** pattern:
- Each scraper maps its raw data to the **IngestJob** schema
- All scrapers implement a `/pipeline` endpoint that scrapes and posts to the ingest API
- The ingest API URL: `https://api.reinit.ai/api/v1/jobs/ingest`

## Standard URL Pattern

All scrapers follow this pattern:
```
POST /api/v1/{scraper_name}/pipeline
```

Examples:
- `POST /api/v1/naukri/pipeline` - Naukri scraper
- `POST /api/v1/hirist/pipeline` - Hirist scraper
- `POST /api/v1/{your_scraper}/pipeline` - Your new scraper

## IngestJob Schema (Target Format)

All scrapers must convert their data to this format before ingesting:

```python
class IngestJob(BaseModel):
    # Required fields
    title: str
    companyName: str = ""
    jdURL: str = ""
    jobId: str = ""

    # Company details
    logoPathV3: str | None = None
    companyUrl: str | None = None
    companyRating: float | None = None
    companyReviews: int = 0
    companyOverview: str | None = None

    # Location & work mode
    location: str = ""  # Format: "Hybrid - Bengaluru, Pune" or "Remote - Mumbai"

    # Experience & compensation
    experienceText: str = ""  # Format: "2-5 Yrs"
    salaryText: str = "Not Disclosed"
    salary_text: str = "Not Disclosed"

    # Job description
    short_description: str = ""
    description: str = ""  # Plain text, HTML stripped

    # Classification
    role: str | None = None
    department: str | None = None
    employmentType: str | None = None
    roleCategory: str | None = None
    industryType: str | None = None

    # Skills - IMPORTANT: detailSkills must be a comma-separated STRING
    detailSkills: str = ""  # "Python, Django, React, AWS"
    keySkills: list[str] = []  # ["Python", "Django"]
    preferredSkills: list[str] = []  # ["React", "AWS"]

    # Education
    education_ug: str = ""
    education_pg: str = ""

    # Metadata
    openings: int | None = None
    applicants: str = ""
    diversity_preference: str | None = None
    postedDaysAgo: str = ""
    scrapedAt: str = ""  # ISO 8601 format
```

## Step-by-Step Integration Guide

### 1. Create Your Scraper Module

Create a new directory for your scraper:
```
{scraper_name}/
├── __init__.py
├── scraper.py       # Core scraping logic
├── routes.py        # FastAPI routes
├── config.json      # Configuration (optional)
└── README.md        # Documentation
```

### 2. Implement the Parser Function

Create a function that maps raw job data to IngestJob format:

```python
def parse_{scraper}_job(raw_job: dict, scraped_at: str = "") -> dict:
    """
    Parse raw job data into IngestJob format

    Args:
        raw_job: Raw job data from the job board API
        scraped_at: ISO 8601 timestamp

    Returns:
        dict matching IngestJob schema
    """

    # Extract and transform data
    skills_list = raw_job.get("skills", [])

    return {
        "title": raw_job.get("title", ""),
        "companyName": raw_job.get("company", ""),
        "jobId": str(raw_job.get("id", "")),
        "jdURL": raw_job.get("url", ""),

        # IMPORTANT: Convert skills list to comma-separated string
        "detailSkills": ", ".join(skills_list),
        "keySkills": skills_list[:5],  # First 5 as key skills
        "preferredSkills": skills_list[5:],  # Rest as preferred

        "location": raw_job.get("location", ""),
        "experienceText": f"{raw_job.get('min_exp', 0)}-{raw_job.get('max_exp', 0)} Yrs",
        "salaryText": raw_job.get("salary", "Not Disclosed"),
        "salary_text": raw_job.get("salary", "Not Disclosed"),
        "description": strip_html(raw_job.get("description", "")),
        "scrapedAt": scraped_at,

        # ... map all other fields
    }
```

### 3. Create the Pipeline Endpoint

Implement the `/pipeline` endpoint in your routes file:

```python
from datetime import datetime, timezone
import requests as http
from fastapi import APIRouter
from pydantic import BaseModel, Field

from schemas import IngestJob, IngestPayload
from {scraper_name}.scraper import scrape_jobs

router = APIRouter()

# Ingest API URL
INGEST_URL = "https://api.reinit.ai/api/v1/jobs/ingest"


def post_to_ingest(payload: IngestPayload) -> dict:
    """POST payload to ingest API"""
    try:
        resp = http.post(
            INGEST_URL,
            json=payload.model_dump(),
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        return {
            "status": resp.status_code,
            "body": resp.json() if resp.status_code < 500 else resp.text
        }
    except Exception as e:
        return {"status": 0, "body": str(e)}


class PipelineRequest(BaseModel):
    # Define your scraper-specific parameters
    keywords: list[str] = Field(default=[], description="Search keywords")
    max_pages: int = Field(default=10, ge=1, le=100)
    # ... other params


class PipelineResponse(BaseModel):
    total_jobs_found: int
    errors: int
    payload: IngestPayload
    ingest_response: dict = {}


@router.post("/pipeline", response_model=PipelineResponse)
def run_pipeline(req: PipelineRequest):
    """
    Full pipeline: scrape → auto-POST to ingest API
    """
    scraped_at = datetime.now(timezone.utc).isoformat()

    # 1. Scrape jobs (your custom logic)
    jobs_data = scrape_jobs(req.keywords, req.max_pages)

    # 2. Convert to IngestJob models
    jobs = [IngestJob(**job) for job in jobs_data]

    # 3. Create payload with source identifier
    payload = IngestPayload(source="{scraper_name}", jobs=jobs)

    # 4. Post to ingest API
    ingest_result = post_to_ingest(payload)

    return PipelineResponse(
        total_jobs_found=len(jobs),
        errors=0,
        payload=payload,
        ingest_response=ingest_result,
    )
```

### 4. Register Your Router in main.py

Add your scraper to the main FastAPI app:

```python
from {scraper_name}.routes import router as {scraper}_router

# Add router with /api/v1/{scraper_name} prefix
app.include_router(
    {scraper}_router,
    prefix="/api/v1/{scraper_name}",
    tags=["{Scraper Name}"]
)
```

## Common Pitfalls & Solutions

### ❌ Pitfall 1: Skills as List Instead of String
```python
# WRONG - IngestJob expects string
"detailSkills": ["Python", "Django", "React"]

# CORRECT - Convert to comma-separated string
"detailSkills": ", ".join(["Python", "Django", "React"])
```

### ❌ Pitfall 2: Missing HTML Stripping
```python
# WRONG - HTML tags in description
"description": "<p>We are looking for <strong>Python developers</strong></p>"

# CORRECT - Strip HTML
"description": strip_html(raw_description)

def strip_html(text: str) -> str:
    import re
    return re.sub(r"<[^>]+>", "", text).strip()
```

### ❌ Pitfall 3: Incorrect Timestamp Format
```python
# WRONG - Not ISO 8601
"scrapedAt": "2024-01-15 10:30:00"

# CORRECT - Use ISO 8601 with timezone
from datetime import datetime, timezone
"scrapedAt": datetime.now(timezone.utc).isoformat()
# Output: "2024-01-15T10:30:00+00:00"
```

### ❌ Pitfall 4: Not Setting Source Field
```python
# WRONG - Missing source identifier
payload = IngestPayload(jobs=jobs)

# CORRECT - Always set source
payload = IngestPayload(source="your_scraper_name", jobs=jobs)
```

## Testing Your Integration

### 1. Test Schema Mapping
```python
# Test that your parser produces valid IngestJob
from schemas import IngestJob

raw_job = {...}  # Your raw job data
parsed = parse_your_job(raw_job)

# This should not raise validation errors
job = IngestJob(**parsed)
print(job.model_dump_json(indent=2))
```

### 2. Test Pipeline Endpoint
```bash
# Start your API
python main.py

# Test the pipeline endpoint
curl -X POST http://localhost:8004/api/v1/{scraper}/pipeline \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["python developer"],
    "max_pages": 1
  }'
```

### 3. Verify Ingest API Response
Check that the ingest API returns status 200:
```json
{
  "total_jobs_found": 50,
  "errors": 0,
  "ingest_response": {
    "status": 200,
    "body": {"message": "Jobs ingested successfully"}
  }
}
```

## Reference Implementations

### Naukri (Stable Reference)
- Location: `core/naukri.py` + `routes/jobs.py`
- Pipeline: `POST /api/v1/naukri/pipeline`
- Features: Search by keywords, multi-page scraping, retry logic
- **Use this as your primary reference**

### Hirist (Recent Implementation)
- Location: `hirist/scraper.py` + `hirist/routes_v2.py`
- Pipeline: `POST /api/v1/hirist/pipeline`
- Features: Category-based scraping, posting filters, detail fetching

## Checklist for New Scraper

- [ ] Created scraper module directory
- [ ] Implemented parser function that returns IngestJob-compatible dict
- [ ] Converted all skills fields to proper format (detailSkills = string)
- [ ] Stripped HTML from description fields
- [ ] Used ISO 8601 timestamps for scrapedAt
- [ ] Created `/pipeline` endpoint with PipelineRequest/Response models
- [ ] Implemented `post_to_ingest()` helper function
- [ ] Set correct `source` field in IngestPayload
- [ ] Registered router in main.py with `/api/v1/{scraper}` prefix
- [ ] Tested schema validation with IngestJob model
- [ ] Tested pipeline endpoint locally
- [ ] Verified ingest API integration (status 200 response)
- [ ] Added logging for debugging and monitoring
- [ ] Documented scraper-specific parameters

## Support & Questions

For questions or issues:
1. Review the Naukri implementation (`core/naukri.py` + `routes/jobs.py`)
2. Check the IngestJob schema in `schemas.py`
3. Test your data mapping with the IngestJob Pydantic model
4. Verify the ingest API endpoint is reachable

Happy scraping!
