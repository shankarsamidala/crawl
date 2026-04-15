"""
Pydantic models — matches ingest API format
POST /api/v1/jobs/ingest
"""

from pydantic import BaseModel, Field
from datetime import datetime


# ── Pagination models ──

class PaginationParams(BaseModel):
    """Pagination parameters"""
    page: int = Field(1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(50, ge=10, le=500, description="Items per page")


class PagedResponse(BaseModel):
    """Base model for paginated responses"""
    total_items: int = Field(description="Total items available")
    total_pages: int = Field(description="Total pages")
    page: int = Field(description="Current page (1-indexed)")
    page_size: int = Field(description="Items per page")
    has_more: bool = Field(description="Whether more pages exist")


# ── Request models ──

class SearchRequest(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=100)
    max_pages: int = Field(default=50, ge=1, le=100)
    job_age: int = Field(default=1, ge=1, le=30)
    page: int = Field(default=1, ge=1, description="Page for pagination")
    page_size: int = Field(default=50, ge=10, le=500)

    model_config = {
        "example": {
            "keyword": "Python Developer",
            "max_pages": 5,
            "job_age": 7,
            "page": 1,
            "page_size": 50
        }
    }


class DetailRequest(BaseModel):
    job_ids: list[str] = Field(..., min_length=1, max_length=500, description="List of job IDs to fetch")

    model_config = {
        "example": {
            "job_ids": ["123456", "789012", "345678"]
        }
    }


class PipelineRequest(BaseModel):
    keywords: list[str] = Field(
        default=[],
        description="Keywords to search. Empty = all 30 default roles"
    )
    max_pages: int = Field(default=50, ge=1, le=100)
    job_age: int = Field(default=1, ge=1, le=30)

    model_config = {
        "example": {
            "keywords": ["react developer", "python engineer"],
            "max_pages": 3,
            "job_age": 7
        }
    }


# ── Ingest-ready job model ──

class IngestJob(BaseModel):
    title: str
    companyName: str = ""
    logoPathV3: str | None = None
    companyUrl: str | None = None
    companyRating: float | None = None
    companyReviews: int = 0
    companyOverview: str | None = None
    jdURL: str = ""
    jobId: str = ""
    location: str = ""
    experienceText: str = ""
    salaryText: str = "Not Disclosed"
    salary_text: str = "Not Disclosed"
    short_description: str = ""
    description: str = ""
    role: str | None = None
    department: str | None = None
    employmentType: str | None = None
    roleCategory: str | None = None
    industryType: str | None = None
    detailSkills: str = ""
    keySkills: list[str] = []
    preferredSkills: list[str] = []
    education_ug: str = ""
    education_pg: str = ""
    openings: int | None = None
    applicants: str = ""
    diversity_preference: str | None = None
    postedDaysAgo: str = ""
    scrapedAt: str = ""


# ── Response models ──

class JobStub(BaseModel):
    job_id: str
    title: str
    company_name: str
    job_url: str


class SearchResponse(PagedResponse):
    keyword: str
    stubs: list[JobStub]

    model_config = {
        "example": {
            "total_items": 1000,
            "total_pages": 20,
            "page": 1,
            "page_size": 50,
            "has_more": True,
            "keyword": "Python Developer",
            "stubs": [
                {
                    "job_id": "123456",
                    "title": "Senior Python Developer",
                    "company_name": "Tech Corp",
                    "job_url": "https://example.com/job/123456"
                }
            ]
        }
    }


class IngestPayload(BaseModel):
    source: str = "naukri"
    jobs: list[IngestJob]

    model_config = {
        "example": {
            "source": "naukri",
            "jobs": []
        }
    }


class IngestJobResponse(BaseModel):
    """Response from ingest API"""
    status: int = Field(description="HTTP status code")
    created_count: int = Field(default=0, description="Jobs created")
    duplicate_count: int = Field(default=0, description="Duplicate jobs")
    error_count: int = Field(default=0, description="Failed jobs")
    errors: list[str] = Field(default=[], description="Error messages")


class DetailResponse(BaseModel):
    total_requested: int
    total_fetched: int
    errors: int
    payload: IngestPayload
    ingest_response: IngestJobResponse | dict = Field(default={})

    model_config = {
        "example": {
            "total_requested": 10,
            "total_fetched": 9,
            "errors": 1,
            "payload": {
                "source": "naukri",
                "jobs": []
            },
            "ingest_response": {
                "status": 200,
                "created_count": 9,
                "duplicate_count": 0,
                "error_count": 1,
                "errors": []
            }
        }
    }


class PipelineResponse(BaseModel):
    keywords_searched: int
    urls_found: int
    total_fetched: int
    errors: int
    payload: IngestPayload
    ingest_responses: list[IngestJobResponse | dict] = Field(default=[])
    duration_seconds: float = Field(default=0, description="Total pipeline duration")

    model_config = {
        "example": {
            "keywords_searched": 2,
            "urls_found": 100,
            "total_fetched": 98,
            "errors": 2,
            "payload": {
                "source": "naukri",
                "jobs": []
            },
            "ingest_responses": [],
            "duration_seconds": 125.5
        }
    }


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "job-scraper-api"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
