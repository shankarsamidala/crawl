# Hirist Scraper API

## Overview
Enhanced Hirist job scraper that extracts detailed job information including responsibilities, skills breakdown, and work environment from job detail pages.

## Running the API

```bash
# Install dependencies
source myenv/bin/activate
pip install -r requirements.txt

# Run the server
python main.py
```

Server runs on: `http://localhost:8004`

## API Endpoints

### Health Check
```
GET /api/hirist/health
```

Response:
```json
{
  "status": "ok",
  "service": "hirist-scraper-api-v2"
}
```

### Scrape Jobs (Unified Endpoint)
```
POST /api/hirist/scrape
```

Request Body:
```json
{
  "urls": [
    "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=1&size=20",
    "https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=7&size=20"
  ],
  "max_pages": 10,
  "posting": 3,
  "fetch_details": true
}
```

**Parameters:**
- `urls` (required): List of gladiator API URLs to scrape
- `max_pages` (default: 10): Maximum pages to scrape per URL (1-100)
- `posting` (default: 0): Filter by posting age in days
  - `0`: All postings
  - `3`: Last 3 days
  - `7`: Last week
  - `15`: Last 2 weeks
  - `30`: Last month
- `fetch_details` (default: false): Enable enhanced detail fetching
  - When `true`: Fetches and parses job detail pages for:
    - Responsibilities list
    - Skills breakdown (programming languages, core technologies, tools/frameworks)
    - Work environment details
    - Full role summary
  - **Warning**: Slower due to HTML page fetching

**Working Category URLs:**
```
Category 1:  https://gladiator.hirist.tech/job/category/?page=0&categoryId=1&size=20
Category 2:  https://gladiator.hirist.tech/job/category/?page=0&categoryId=2&size=20
...
Category 17: https://gladiator.hirist.tech/job/category/?page=0&categoryId=17&size=20
```

## Response Format

### Basic Response (fetch_details=false)
```json
{
  "categories_scraped": 2,
  "total_jobs_found": 45,
  "details_fetched": 0,
  "errors": 0,
  "payload": {
    "source": "hirist",
    "jobs": [
      {
        "title": "Senior Backend Developer",
        "companyName": "TechCorp",
        "location": "Bangalore",
        "experienceText": "5-8 Yrs",
        "salaryText": "Not Disclosed",
        "description": "...",
        "keySkills": ["Python", "Django"],
        "preferredSkills": ["AWS", "Docker"],
        ...
      }
    ]
  }
}
```

### Enhanced Response (fetch_details=true)
Includes additional fields in each job:
```json
{
  "responsibilities": [
    "Lead complex technical projects from conception to delivery",
    "Mentor junior developers and conduct code reviews",
    "Drive innovation in technology stack"
  ],
  "required_skills": {
    "programming_languages": ["Python", "C++", "Java"],
    "core_technologies": ["Microservices", "MySQL", "API"],
    "tools_frameworks": ["Docker", "Kubernetes", "Jenkins"]
  },
  "work_environment": {
    "work_mode": "Hybrid",
    "team_size": null,
    "location": null
  }
}
```

## Example Usage

### Basic Scraping (Fast)
```bash
curl -X POST http://localhost:8004/api/hirist/scrape \
  -H "Content-Type: application/json" \
  -d '{
    "urls": [
      "https://gladiator.hirist.tech/job/category/?page=0&categoryId=1&size=20"
    ],
    "max_pages": 5,
    "posting": 7,
    "fetch_details": false
  }'
```

### Enhanced Scraping (Detailed)
```bash
curl -X POST http://localhost:8004/api/hirist/scrape \
  -H "Content-Type: application/json" \
  -d '{
    "urls": [
      "https://gladiator.hirist.tech/job/category/?page=0&categoryId=1&size=20"
    ],
    "max_pages": 2,
    "posting": 3,
    "fetch_details": true
  }'
```

## Files Structure
```
hirist/
├── config.json          # Category configurations
├── scraper.py          # Core scraping logic
├── detail_parser.py    # HTML page parser for enhanced details
└── routes_v2.py        # FastAPI routes
```

## Notes
- Enhanced detail fetching adds ~1-2 seconds per job
- Respectful delays implemented (1s between HTML fetches)
- Only category endpoints (1-17) are working
- Location/cluster/keyword endpoints return 404
- Jobs returned in IngestJob format (matching Naukri structure)
