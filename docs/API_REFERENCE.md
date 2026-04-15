# API Quick Reference

## Authentication

All endpoints require `X-API-Key` header:

```
X-API-Key: your-api-key-here
```

Default dev key: `dev-api-key-change-in-production` (change in production!)

---

## Endpoints

### Status

**GET** `/`
- Returns service info and status
- No authentication required

```bash
curl http://localhost:8004/
```

**Response:**
```json
{
  "service": "Job Scraper API",
  "version": "3.0.0",
  "status": "running",
  "docs": "/docs"
}
```

---

### Get Available Roles

**GET** `/api/v1/naukri/roles`
- Returns list of available job roles for searching

```bash
curl -H "X-API-Key: your-key" \
  http://localhost:8004/api/v1/naukri/roles
```

**Response:**
```json
[
  "react js developer",
  "python developer",
  "java developer",
  ...
]
```

---

### Search Jobs

**POST** `/api/v1/naukri/search`
- Search jobs by keyword with pagination

```bash
curl -X POST http://localhost:8004/api/v1/naukri/search \
  -H "X-API-Key: your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "keyword": "python developer",
    "max_pages": 5,
    "job_age": 7,
    "page": 1,
    "page_size": 50
  }'
```

**Query Parameters** (GET variant):
```
GET /api/v1/naukri/search/{keyword}?max_pages=5&job_age=7&page=1&page_size=50
```

**Request Body:**
```json
{
  "keyword": "python developer",      // Required
  "max_pages": 5,                    // Optional (default: 50, max: 100)
  "job_age": 7,                      // Optional (default: 1, max: 30)
  "page": 1,                         // Optional (default: 1)
  "page_size": 50                    // Optional (default: 50, max: 500)
}
```

**Response:**
```json
{
  "total_items": 1000,
  "total_pages": 20,
  "page": 1,
  "page_size": 50,
  "has_more": true,
  "keyword": "python developer",
  "stubs": [
    {
      "job_id": "123456",
      "title": "Senior Python Developer",
      "company_name": "Tech Corp",
      "job_url": "https://naukri.com/job/123456"
    }
  ]
}
```

---

### Get Job Details

**GET** `/api/v1/naukri/job/{job_id}`
- Get detailed information for a specific job

```bash
curl -H "X-API-Key: your-key" \
  http://localhost:8004/api/v1/naukri/job/123456
```

**Response:**
```json
{
  "source": "naukri",
  "jobs": [
    {
      "title": "Senior Python Developer",
      "companyName": "Tech Corp",
      "location": "Hybrid - Bangalore",
      "salaryText": "8-12 LPA",
      "description": "...",
      "jdURL": "https://naukri.com/job/123456",
      "scrapedAt": "2026-04-15T10:30:00Z"
      // ... 30+ more fields
    }
  ]
}
```

---

### Fetch Multiple Job Details

**POST** `/api/v1/naukri/details`
- Fetch details for multiple jobs and auto-post to ingest API

```bash
curl -X POST http://localhost:8004/api/v1/naukri/details \
  -H "X-API-Key: your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "job_ids": ["123456", "789012", "345678"]
  }'
```

**Request Body:**
```json
{
  "job_ids": [
    "123456",
    "789012",
    "345678"
  ]
}
```

**Response:**
```json
{
  "total_requested": 3,
  "total_fetched": 3,
  "errors": 0,
  "payload": {
    "source": "naukri",
    "jobs": [/* job details */]
  },
  "ingest_response": {
    "status": 200,
    "created_count": 3,
    "duplicate_count": 0,
    "error_count": 0,
    "errors": []
  }
}
```

---

### Full Pipeline

**POST** `/api/v1/naukri/pipeline`
- Complete pipeline: search → fetch details → post to ingest API

```bash
curl -X POST http://localhost:8004/api/v1/naukri/pipeline \
  -H "X-API-Key: your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["python developer", "react developer"],
    "max_pages": 5,
    "job_age": 7
  }'
```

**Request Body:**
```json
{
  "keywords": [
    "python developer",
    "react developer"
  ],
  "max_pages": 5,           // Optional (default: 50)
  "job_age": 7              // Optional (default: 1)
}
```

**Response:**
```json
{
  "keywords_searched": 2,
  "urls_found": 1500,
  "total_fetched": 1480,
  "errors": 20,
  "payload": {
    "source": "naukri",
    "jobs": [/* all fetched jobs */]
  },
  "ingest_responses": [
    {
      "status": 200,
      "created_count": 50,
      "duplicate_count": 0,
      "error_count": 0
    },
    // ... more batch responses
  ],
  "duration_seconds": 245.3
}
```

---

## Error Handling

### Common Errors

#### 403 Forbidden - Missing or Invalid API Key
```json
{
  "detail": "Invalid or missing API key"
}
```

**Fix**: Add `X-API-Key` header with valid API key

#### 404 Not Found - Job Not Found
```json
{
  "detail": "Job 999999 not found"
}
```

**Fix**: Verify job ID exists

#### 429 Too Many Requests - Rate Limited
```json
{
  "detail": "Rate limited by Naukri API, please retry later"
}
```

**Fix**: Wait a moment and retry; app will automatically retry internally with backoff

#### 500 Internal Server Error
```json
{
  "detail": "Failed to fetch job: Connection timeout"
}
```

**Fix**: Check logs and verify network connectivity

---

## Response Headers

All responses include request tracking:

```
X-Request-ID: 550e8400-e29b-41d4-a716-446655440000
Content-Type: application/json
```

Use `X-Request-ID` to correlate logs and track requests.

---

## Rate Limiting

Default limits (configurable):
- **100 requests per 60 seconds** per IP (when enabled)
- Naukri API auto-retries on 406/429 rate limit with exponential backoff

---

## Pagination Examples

### First Page
```bash
curl -H "X-API-Key: your-key" \
  "http://localhost:8004/api/v1/naukri/search/python%20developer?page=1&page_size=50"
```

### Next Page
```bash
curl -H "X-API-Key: your-key" \
  "http://localhost:8004/api/v1/naukri/search/python%20developer?page=2&page_size=50"
```

### Load All Pages
```python
import httpx
import asyncio

async def get_all_jobs(keyword: str):
    async with httpx.AsyncClient() as client:
        headers = {"X-API-Key": "your-key"}
        page = 1
        all_jobs = []
        
        while True:
            response = await client.get(
                f"http://localhost:8004/api/v1/naukri/search/{keyword}",
                params={"page": page, "page_size": 50},
                headers=headers
            )
            data = response.json()
            all_jobs.extend(data["stubs"])
            
            if not data["has_more"]:
                break
            page += 1
        
        return all_jobs

# Run
jobs = asyncio.run(get_all_jobs("python developer"))
print(f"Found {len(jobs)} jobs")
```

---

## Interactive Documentation

Visit `http://localhost:8004/docs` for interactive Swagger UI with:
- Try it out buttons
- Example requests and responses
- Parameter documentation
- Schema definitions

---

## Configuration

Change behavior via environment variables in `.env`:

```env
# API Key
API_KEY=your-secret-key

# Ingest API target
INGEST_API_URL=http://your-api:8000/api/v1/jobs/ingest

# Search settings
SEARCH_WORKERS=3          # Concurrent keyword searches
DETAIL_WORKERS=5          # Concurrent job detail fetches
BATCH_SIZE=50             # Jobs per ingest batch

# Retry settings
MAX_RETRIES=3             # Retry attempts
RETRY_DELAY_BASE=2        # Initial delay (seconds)

# Timeouts
REQUEST_TIMEOUT=30        # HTTP request timeout
INGEST_TIMEOUT=30         # Ingest API timeout
REQUEST_DELAY=1.0         # Delay between requests

# Logging
LOG_LEVEL=INFO            # DEBUG, INFO, WARNING, ERROR
```

---

## Testing Your Setup

```bash
# 1. Get API key from .env
API_KEY=$(grep API_KEY .env | cut -d'=' -f2)

# 2. Test authentication
curl -H "X-API-Key: $API_KEY" http://localhost:8004/api/v1/naukri/roles

# 3. Test search
curl -X POST http://localhost:8004/api/v1/naukri/search \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"keyword": "python developer", "max_pages": 1, "page_size": 10}'

# 4. Run tests
pytest -v
```

---

## Support

- Check logs: `docker-compose logs -f job-scraper-api`
- Interactive docs: http://localhost:8004/docs
- See errors with unique request ID in logs
- Configuration in `.env` file
