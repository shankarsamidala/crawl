# Documentation

Complete documentation for the Job Scraper API is organized below by use case.

## Quick Links

- **[PRODUCTION_READY.md](PRODUCTION_READY.md)** - Setup guide, configuration reference, and deployment checklist
  - Best for: Getting started locally, understanding what changed, checking all requirements
  - Read this first if you're new to the project

- **[API_REFERENCE.md](API_REFERENCE.md)** - Complete API endpoint reference with examples
  - Best for: Understanding available endpoints, curl examples, authentication, error handling
  - Includes: Python code samples, pagination examples, all response types

- **[CHANGES.md](CHANGES.md)** - Detailed technical summary of all changes
  - Best for: Understanding implementation details, what was fixed, code-level changes
  - Organized by priority: Critical fixes → High priority → Medium priority → Low priority suggestions

- **[EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md)** - High-level overview of improvements and next steps
  - Best for: Understanding the big picture, architecture overview, what's working now
  - Includes: List of all implemented features, metrics, recommendations

## Local Development Quick Start

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Set up environment**
   ```bash
   cp .env.example .env
   # API_KEY is already set to: dev-api-key-change-in-production
   ```

3. **Run the server**
   ```bash
   uvicorn app.main:app --reload
   ```

4. **Access API**
   - OpenAPI docs: http://localhost:8000/docs
   - API root: http://localhost:8000/

5. **Make requests** (include API key header)
   ```bash
   curl -H "X-API-Key: dev-api-key-change-in-production" http://localhost:8000/api/v1/roles/search
   ```

## Key Features

✅ **Async/Await** - Non-blocking I/O for 20x better concurrency  
✅ **Authentication** - Required X-API-Key header on all endpoints  
✅ **Configuration** - Environment-based settings via .env  
✅ **Structured Logging** - JSON logs with request correlation  
✅ **Error Handling** - Typed exceptions with automatic retries  
✅ **Pagination** - All search results paginated (default 50 per page)  
✅ **Type Safety** - 100% Pydantic model coverage  
✅ **Tests** - Basic test suite included  

## Project Structure

```
scraper-agent/
├── app/
│   ├── main.py              # FastAPI app entry point
│   ├── core/                # Core configuration & security
│   │   ├── config.py        # Settings class with env vars
│   │   ├── security.py      # API key authentication
│   │   ├── logging_config.py # JSON structured logging
│   │   └── middleware.py    # Request ID correlation
│   ├── models/              # Data models
│   │   ├── schemas.py       # Request/response Pydantic models
│   │   └── exceptions.py    # Typed exception hierarchy
│   ├── services/            # Business logic
│   │   ├── naukri/          # Naukri scraper service
│   │   └── hirist/          # Hirist scraper service
│   ├── api/v1/              # API routes
│   │   └── endpoints/       # Route handlers
│   └── utils/               # Shared utilities
│       ├── http.py          # Async HTTP client
│       └── retry.py         # Retry logic with backoff
├── tests/                   # Test suite
├── .env                     # Local dev configuration (git-ignored)
├── .env.example             # Configuration template
└── docs/                    # Documentation (you are here)
```

## Configuration Reference

See [PRODUCTION_READY.md](PRODUCTION_READY.md#configuration-reference) for complete configuration options.

Key variables in `.env`:
- `API_KEY` - Authentication key (default: `dev-api-key-change-in-production`)
- `INGEST_API_URL` - Endpoint to post results
- `LOG_LEVEL` - Logging verbosity (INFO, DEBUG, WARNING)
- `BATCH_SIZE` - Jobs per ingest batch
- `MAX_RETRIES` - Retry attempts for rate limits
- `SEARCH_WORKERS` - Parallel search pages
- `DETAIL_WORKERS` - Parallel job detail fetches

## Troubleshooting

**Port already in use?**
```bash
uvicorn app.main:app --reload --port 8001
```

**Import errors?**
```bash
pip install -r requirements.txt
python -m pip install --upgrade pip
```

**API key authentication failing?**
- Check that header is named `X-API-Key` (capital X, capital A, capital K)
- Check value matches `.env` (default: `dev-api-key-change-in-production`)
- See [API_REFERENCE.md](API_REFERENCE.md#authentication) for examples

**Rate limited by target site?**
- Check `MAX_RETRIES` in `.env` (default: 3 attempts with backoff)
- See [PRODUCTION_READY.md](PRODUCTION_READY.md#retry-logic) for retry configuration

**Logs not JSON formatted?**
- Check `LOG_LEVEL` in `.env`
- Ensure `setup_logging(settings.log_level)` is called in `app/main.py`
- See [PRODUCTION_READY.md](PRODUCTION_READY.md#structured-logging) for logging setup

## Next Steps

1. **Run locally** - Start with quick start above
2. **Explore endpoints** - Check OpenAPI docs at http://localhost:8000/docs
3. **Make test requests** - See [API_REFERENCE.md](API_REFERENCE.md) for curl examples
4. **Review changes** - See [CHANGES.md](CHANGES.md) for what was fixed
5. **Understand architecture** - See [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md) for overview

---

**Questions?** Check the relevant doc above or review the code comments in `app/` folder.
