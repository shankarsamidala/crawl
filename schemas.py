"""
Pydantic models — matches ingest API format
POST /api/v1/jobs/ingest
"""

from pydantic import BaseModel, Field


# ── Request models ──

class SearchRequest(BaseModel):
    keyword: str
    max_pages: int = Field(default=50, ge=1, le=100)
    job_age: int = Field(default=1, ge=1, le=30)


class DetailRequest(BaseModel):
    job_ids: list[str] = Field(..., min_length=1, max_length=500)


class PipelineRequest(BaseModel):
    keywords: list[str] = Field(default=[], description="Keywords to search. Empty = all 30 roles")
    max_pages: int = Field(default=50, ge=1, le=100)
    job_age: int = Field(default=1, ge=1, le=30)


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


class SearchResponse(BaseModel):
    total_available: int
    jobs_found: int
    keyword: str
    stubs: list[JobStub]


class IngestPayload(BaseModel):
    source: str = "naukri"
    jobs: list[IngestJob]


class DetailResponse(BaseModel):
    total_requested: int
    total_fetched: int
    errors: int
    payload: IngestPayload
    ingest_response: dict = {}


class PipelineResponse(BaseModel):
    keywords_searched: int
    urls_found: int
    total_fetched: int
    errors: int
    payload: IngestPayload
    ingest_responses: list[dict] = []


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "naukri-scraper-api"
