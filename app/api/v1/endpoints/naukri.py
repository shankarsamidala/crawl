"""
Naukri job search & detail endpoints (async)
Searches naukri.com → fetches details → POSTs to ingest API
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Depends, Path, Query, status

from app.core.security import verify_api_key
from app.core.config import settings
from app.core.logging_config import get_logger
from app.models.exceptions import JobNotFoundError, RateLimitError, ScraperNetworkError
from app.services.naukri.config import ALL_ROLES, REQUEST_DELAY
from app.services.naukri.scraper import (
    search_role,
    fetch_detail,
    parse_job,
    get_naukri_client,
    close_naukri_client,
)
from app.models.schemas import (
    SearchRequest,
    DetailRequest,
    PipelineRequest,
    SearchResponse,
    DetailResponse,
    PipelineResponse,
    JobStub,
    IngestJob,
    IngestPayload,
    IngestJobResponse,
)
from app.utils.http import get_http_client

log = get_logger(__name__)
router = APIRouter()


def fmt_time(seconds: float) -> str:
    """Format seconds to readable time string."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    return f"{int(seconds // 60)}m {int(seconds % 60)}s"


async def post_to_ingest(
    payload: IngestPayload,
    http_client: httpx.AsyncClient,
) -> IngestJobResponse | dict:
    """
    Async POST payload to ingest API.
    
    Args:
        payload: Jobs payload to ingest
        http_client: Async HTTP client
    
    Returns:
        Ingest response or error dict
    """
    try:
        response = await http_client.post(
            settings.INGEST_API_URL,
            json=payload.model_dump(),
            timeout=settings.INGEST_TIMEOUT,
        )

        if response.status_code >= 200 and response.status_code < 300:
            try:
                data = response.json()
                return IngestJobResponse(**data)
            except Exception:
                return IngestJobResponse(
                    status=response.status_code,
                    created_count=payload.jobs.__len__(),
                )

        log.error(f"Ingest API error {response.status_code}: {response.text[:200]}")
        return {
            "status": response.status_code,
            "error": response.text[:200],
        }

    except httpx.TimeoutException as e:
        log.error(f"Ingest API timeout: {str(e)}")
        return {"status": 0, "error": f"Ingest timeout: {str(e)}"}
    except Exception as e:
        log.error(f"Ingest API error: {str(e)}")
        return {"status": 0, "error": str(e)}


@router.get("/roles", response_model=list[str], tags=["Naukri"])
async def get_roles(api_key: str = Depends(verify_api_key)):
    """Get available job roles for searching."""
    return ALL_ROLES


@router.post("/search", response_model=SearchResponse, tags=["Naukri"])
async def search_jobs(
    req: SearchRequest,
    api_key: str = Depends(verify_api_key),
):
    """
    Search jobs by keyword with pagination.
    
    Args:
        req: Search request with keyword and filters
        api_key: API key for authentication
    
    Returns:
        SearchResponse with paginated results
    """
    try:
        start = time.time()
        stubs, total = await search_role(req.keyword, req.max_pages, req.job_age)

        # Apply pagination
        start_idx = (req.page - 1) * req.page_size
        end_idx = start_idx + req.page_size
        paginated_stubs = stubs[start_idx:end_idx]
        total_pages = (total + req.page_size - 1) // req.page_size

        duration = time.time() - start
        log.info(
            f"search_completed",
            extra={
                "keyword": req.keyword,
                "found": len(stubs),
                "total": total,
                "page": req.page,
                "duration_seconds": duration,
            },
        )

        return SearchResponse(
            total_items=total,
            total_pages=total_pages,
            page=req.page,
            page_size=req.page_size,
            has_more=end_idx < total,
            keyword=req.keyword,
            stubs=[JobStub(**s) for s in paginated_stubs],
        )

    except Exception as e:
        log.error(f"Search error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}",
        )


@router.get("/search/{keyword}", response_model=SearchResponse, tags=["Naukri"])
async def search_jobs_get(
    keyword: str = Path(..., min_length=1, max_length=100),
    max_pages: int = Query(50, ge=1, le=100),
    job_age: int = Query(1, ge=1, le=30),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=500),
    api_key: str = Depends(verify_api_key),
):
    """
    Search jobs by keyword (GET endpoint with pagination).
    
    Args:
        keyword: Job search keyword
        max_pages: Max pages to search from Naukri
        job_age: Job age filter in days
        page: Result page number
        page_size: Results per page
        api_key: API key for authentication
    
    Returns:
        SearchResponse with paginated results
    """
    req = SearchRequest(
        keyword=keyword,
        max_pages=max_pages,
        job_age=job_age,
        page=page,
        page_size=page_size,
    )
    return await search_jobs(req, api_key)


@router.get("/job/{job_id}", response_model=IngestPayload, tags=["Naukri"])
async def get_job(
    job_id: str = Path(..., min_length=1, max_length=50),
    api_key: str = Depends(verify_api_key),
):
    """
    Get single job detail — returns ingest-ready payload.
    
    Args:
        job_id: Naukri job ID
        api_key: API key for authentication
    
    Returns:
        Ingest payload with single job
    """
    try:
        start = time.time()
        raw = await fetch_detail(job_id)

        if not raw:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job {job_id} not found",
            )

        scraped_at = datetime.now(timezone.utc).isoformat()
        parsed_job = parse_job(raw, scraped_at)
        job = IngestJob(**parsed_job)

        duration = time.time() - start
        log.info(
            f"job_detail_fetched",
            extra={
                "job_id": job_id,
                "title": job.title,
                "company": job.companyName,
                "duration_seconds": duration,
            },
        )

        return IngestPayload(source="naukri", jobs=[job])

    except JobNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    except RateLimitError as e:
        log.warning(f"Rate limited fetching job {job_id}: {e.message}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limited by Naukri API, please retry later",
        )
    except ScraperNetworkError as e:
        log.error(f"Network error fetching {job_id}: {e.message}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Network error, please retry later",
        )
    except Exception as e:
        log.error(f"Error fetching job {job_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch job: {str(e)}",
        )


@router.post("/details", response_model=DetailResponse, tags=["Naukri"])
async def get_details(
    req: DetailRequest,
    api_key: str = Depends(verify_api_key),
):
    """
    Bulk fetch job details → auto-POST to ingest API.
    
    Args:
        req: Request with job IDs
        api_key: API key for authentication
    
    Returns:
        DetailResponse with fetched jobs and ingest result
    """
    try:
        start = time.time()
        log.info(
            f"details_fetch_started",
            extra={"job_count": len(req.job_ids)},
        )

        jobs = []
        errors = []
        scraped_at = datetime.now(timezone.utc).isoformat()

        # Fetch all jobs concurrently with delay between requests
        async def _fetch_job(job_id: str) -> Optional[IngestJob]:
            try:
                await asyncio.sleep(REQUEST_DELAY)
                raw = await fetch_detail(job_id)
                if raw:
                    parsed_job = parse_job(raw, scraped_at)
                    return IngestJob(**parsed_job)
                return None
            except JobNotFoundError:
                errors.append(f"Not found: {job_id}")
                return None
            except RateLimitError:
                errors.append(f"Rate limited for: {job_id}")
                return None
            except Exception as e:
                errors.append(f"Error {job_id}: {str(e)}")
                return None

        # Gather all fetch tasks
        tasks = [_fetch_job(jid) for jid in req.job_ids]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        # Filter out None results
        jobs = [j for j in results if j is not None]

        detail_time = time.time() - start

        # Post to ingest API
        payload = IngestPayload(source="naukri", jobs=jobs)
        ingest_result = await post_to_ingest(
            payload,
            (await get_http_client()).client or httpx.AsyncClient(),
        )

        log.info(
            f"details_fetch_completed",
            extra={
                "requested": len(req.job_ids),
                "fetched": len(jobs),
                "errors": len(errors),
                "duration_seconds": detail_time,
            },
        )

        return DetailResponse(
            total_requested=len(req.job_ids),
            total_fetched=len(jobs),
            errors=len(errors),
            payload=payload,
            ingest_response=ingest_result,
        )

    except Exception as e:
        log.error(f"Error in details fetch: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch details: {str(e)}",
        )


@router.post("/pipeline", response_model=PipelineResponse, tags=["Naukri"])
async def run_pipeline(
    req: PipelineRequest,
    api_key: str = Depends(verify_api_key),
):
    """
    Full pipeline: search → collect job IDs → fetch details → POST to ingest.
    If keywords empty, uses all 30 default roles.
    Posts in batches to avoid timeout.
    
    Args:
        req: Pipeline request with keywords and options
        api_key: API key for authentication
    
    Returns:
        PipelineResponse with stats and ingest results
    """
    keywords = req.keywords if req.keywords else ALL_ROLES
    scraped_at = datetime.now(timezone.utc).isoformat()
    pipeline_start = time.time()

    log.info(
        f"pipeline_started",
        extra={
            "keywords": len(keywords),
            "max_pages": req.max_pages,
            "job_age": req.job_age,
        },
    )

    try:
        # ── Step 1: Search ──
        search_start = time.time()
        seen_ids = set()
        job_ids = []

        # Concurrent keyword searches
        search_tasks = [
            search_role(kw, req.max_pages, req.job_age) for kw in keywords
        ]
        search_results = await asyncio.gather(*search_tasks, return_exceptions=True)

        for i, result in enumerate(search_results):
            kw = keywords[i]
            if isinstance(result, tuple):
                stubs, total = result
                new = 0
                for stub in stubs:
                    jid = stub.get("job_id", "")
                    if jid and jid not in seen_ids:
                        seen_ids.add(jid)
                        job_ids.append(jid)
                        new += 1
                log.info(
                    f"search_keyword",
                    extra={
                        "keyword": kw,
                        "found": len(stubs),
                        "new": new,
                        "total_available": total,
                    },
                )
            else:
                log.warning(f"Error searching {kw}: {result}")

        search_time = time.time() - search_start
        log.info(
            f"search_phase_complete",
            extra={
                "unique_urls": len(job_ids),
                "duration_seconds": search_time,
            },
        )

        # ── Step 2: Fetch details + ingest in rolling batches ──
        detail_start = time.time()
        all_jobs = []
        ingest_results = []
        failed_jobs = []
        batch_num = 0

        async def _fetch_job_for_pipeline(job_id: str) -> Optional[IngestJob]:
            try:
                await asyncio.sleep(REQUEST_DELAY)
                raw = await fetch_detail(job_id)
                if raw:
                    parsed_job = parse_job(raw, scraped_at)
                    return IngestJob(**parsed_job)
                failed_jobs.append(job_id)
                return None
            except (JobNotFoundError, RateLimitError, ScraperNetworkError):
                failed_jobs.append(job_id)
                return None
            except Exception:
                failed_jobs.append(job_id)
                return None

        # Fetch all jobs
        fetch_tasks = [_fetch_job_for_pipeline(jid) for jid in job_ids]
        fetch_results = await asyncio.gather(*fetch_tasks, return_exceptions=False)
        all_jobs = [j for j in fetch_results if j is not None]

        detail_time = time.time() - detail_start

        # Post to ingest in batches
        http_client = await get_http_client()
        for i in range(0, len(all_jobs), settings.BATCH_SIZE):
            batch_num += 1
            batch_jobs = all_jobs[i : i + settings.BATCH_SIZE]
            batch_payload = IngestPayload(source="naukri", jobs=batch_jobs)

            ingest_result = await post_to_ingest(batch_payload, http_client.client or httpx.AsyncClient())
            ingest_results.append(ingest_result)

            log.info(
                f"ingest_batch",
                extra={
                    "batch_num": batch_num,
                    "job_count": len(batch_jobs),
                    "status": ingest_result.get("status", 0) if isinstance(ingest_result, dict) else 200,
                },
            )

        total_time = time.time() - pipeline_start

        log.info(
            f"pipeline_completed",
            extra={
                "keywords_searched": len(keywords),
                "urls_found": len(job_ids),
                "jobs_fetched": len(all_jobs),
                "failed": len(failed_jobs),
                "batches_ingested": batch_num,
                "total_seconds": total_time,
            },
        )

        return PipelineResponse(
            keywords_searched=len(keywords),
            urls_found=len(job_ids),
            total_fetched=len(all_jobs),
            errors=len(failed_jobs),
            payload=IngestPayload(source="naukri", jobs=all_jobs),
            ingest_responses=ingest_results,
            duration_seconds=total_time,
        )

    except Exception as e:
        log.error(f"Pipeline error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline failed: {str(e)}",
        )
                num = batch_num
        if not chunk:
            return
        result = post_to_ingest(IngestPayload(source="naukri", jobs=chunk))
        ingest_results.append(result)
        log.info(f"  [INGEST] Batch {num}: {len(chunk)} jobs → {result['status']}")

    def _fetch_job(job_id):
        raw = fetch_detail(job_id)
        time.sleep(REQUEST_DELAY)
        if raw:
            return IngestJob(**parse_job(raw, scraped_at))
        return None

    with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as ex:
        futures = {ex.submit(_fetch_job, jid): jid for jid in job_ids}
        for i, fut in enumerate(as_completed(futures), 1):
            job = fut.result()
            with batch_lock:
                if job:
                    all_jobs.append(job)
                    batch.append(job)
                else:
                    errors += 1
            if i % 50 == 0 or i == len(job_ids):
                log.info(f"  [DETAIL] {i}/{len(job_ids)} fetched ({len(all_jobs)} ok, {errors} err)")
            # Ingest whenever a full batch is ready
            while len(batch) >= BATCH_SIZE:
                _flush_batch()

    # Flush remaining jobs
    _flush_batch(force=True)

    detail_time = time.time() - detail_start
    total_time = time.time() - pipeline_start

    # ── Final stats ──
    log.info("=" * 60)
    log.info(f"[PIPELINE COMPLETE]")
    log.info(f"  Keywords searched : {len(keywords)}")
    log.info(f"  URLs found        : {len(job_ids)}")
    log.info(f"  Jobs fetched      : {len(all_jobs)}")
    log.info(f"  Errors            : {errors}")
    log.info(f"  Ingest batches    : {batch_num}")
    log.info(f"  Search time       : {fmt_time(search_time)}")
    log.info(f"  Detail time       : {fmt_time(detail_time)}")
    log.info(f"  Total time        : {fmt_time(total_time)}")
    log.info("=" * 60)

    return PipelineResponse(
        keywords_searched=len(keywords),
        urls_found=len(job_ids),
        total_fetched=len(all_jobs),
        errors=errors,
        payload=IngestPayload(source="naukri", jobs=all_jobs),
        ingest_responses=ingest_results,
    )
