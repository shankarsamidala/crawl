# Job Scraper API

A production-grade FastAPI application for scraping job boards (Naukri, Hirist) with unified ingest API integration.

## Architecture

```
app/
├── main.py                      # FastAPI app initialization
├── api/
│   └── v1/
│       ├── api.py              # API v1 router aggregation
│       └── endpoints/
│           ├── naukri.py        # Naukri endpoints
│           └── hirist.py        # Hirist endpoints
├── core/
│   └── config.py               # Global configuration
├── models/
│   └── schemas.py              # Pydantic models (IngestJob, etc.)
└── services/
    ├── naukri/
    │   ├── config.py           # Naukri configuration
    │   └── scraper.py          # Naukri scraping logic
    └── hirist/
        ├── config.json         # Hirist configuration
        ├── scraper.py          # Hirist scraping logic
        └── detail_parser.py    # HTML parser
```

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the Server

```bash
# Development mode (with auto-reload)
uvicorn app.main:app --host 0.0.0.0 --port 8004 --reload

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8004
```

Server starts on `http://localhost:8004`

### 3. View API Documentation

- **Swagger UI**: http://localhost:8004/docs
- **ReDoc**: http://localhost:8004/redoc

## API Endpoints

### Naukri

- `POST /api/v1/naukri/pipeline` - Full pipeline (search + scrape + ingest)
- `GET /api/v1/naukri/search/{keyword}` - Search only
- `GET /api/v1/naukri/job/{id}` - Single job detail

**Example**:
```bash
curl -X POST http://localhost:8004/api/v1/naukri/pipeline \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["Python Developer"],
    "max_pages": 10,
    "job_age": 1
  }'
```

### Hirist

- `POST /api/v1/hirist/pipeline` - Full pipeline (URL-based scrape + ingest)

**Example**:
```bash
curl -X POST http://localhost:8004/api/v1/hirist/pipeline \
  -H "Content-Type: application/json" \
  -d @hirist_pipeline_example.json
```

## Configuration

Edit `app/core/config.py` for global settings:

```python
class Settings(BaseSettings):
    INGEST_API_URL: str = "http://127.0.0.1:8000/api/v1/jobs/ingest"
    HOST: str = "0.0.0.0"
    PORT: int = 8004
```

## Development

### Project Structure

- **app/api/** - All API routes and endpoints
- **app/core/** - Configuration and shared utilities
- **app/models/** - Pydantic models and schemas
- **app/services/** - Business logic (scrapers)

### Adding a New Scraper

1. Create `app/services/{scraper}/` directory
2. Add scraper logic in `scraper.py`
3. Create endpoint in `app/api/v1/endpoints/{scraper}.py`
4. Register in `app/api/v1/api.py`

### Running Tests

```bash
# Start server
uvicorn app.main:app --reload

# Test endpoints
curl http://localhost:8004/health
```

## Docker

```bash
docker-compose up
```

## License

Internal use - REINIT Platform
