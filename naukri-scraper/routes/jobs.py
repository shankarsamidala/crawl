"""
Job search & detail endpoints
Scrapes → auto-POSTs to ingest API
Server logs + stats on every step
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import requests as http
from fastapi import APIRouter, HTTPException

from core.config import ALL_ROLES, REQUEST_DELAY, INGEST_URL, SEARCH_WORKERS, DETAIL_WORKERS
from core.naukri import search_role, fetch_detail, parse_job
from schemas import (
    SearchRequest, DetailRequest, PipelineRequest,
    SearchResponse, DetailResponse, PipelineResponse,
    JobStub, IngestJob, IngestPayload, HealthResponse,
)

log = logging.getLogger("naukri-api")
router = APIRouter()

BATCH_SIZE = 50


def fmt_time(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    return f"{int(seconds // 60)}m {int(seconds % 60)}s"


def post_to_ingest(payload: IngestPayload) -> dict:
    """POST payload to ingest API, returns response"""
    try:
        resp = http.post(
            INGEST_URL,
            json=payload.model_dump(),
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        return {"status": resp.status_code, "body": resp.json() if resp.status_code < 500 else resp.text}
    except Exception as e:
        return {"status": 0, "body": str(e)}


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse()


@router.get("/roles", response_model=list[str])
def get_roles():
    return ALL_ROLES


@router.post("/search", response_model=SearchResponse)
def search_jobs(req: SearchRequest):
    stubs, total = search_role(req.keyword, req.max_pages, req.job_age)
    log.info(f"[SEARCH] '{req.keyword}' → {len(stubs)} stubs / {total} total")
    return SearchResponse(
        total_available=total,
        jobs_found=len(stubs),
        keyword=req.keyword,
        stubs=[JobStub(**s) for s in stubs],
    )


@router.get("/search/{keyword}", response_model=SearchResponse)
def search_jobs_get(keyword: str, max_pages: int = 50, job_age: int = 1):
    stubs, total = search_role(keyword, max_pages, job_age)
    log.info(f"[SEARCH] '{keyword}' → {len(stubs)} stubs / {total} total")
    return SearchResponse(
        total_available=total,
        jobs_found=len(stubs),
        keyword=keyword,
        stubs=[JobStub(**s) for s in stubs],
    )


@router.get("/job/{job_id}", response_model=IngestPayload)
def get_job(job_id: str):
    """Single job detail — returns ingest-ready payload"""
    raw = fetch_detail(job_id)
    if not raw:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    scraped_at = datetime.now(timezone.utc).isoformat()
    job = IngestJob(**parse_job(raw, scraped_at))
    log.info(f"[DETAIL] {job_id} → {job.title} @ {job.companyName}")
    return IngestPayload(source="naukri", jobs=[job])


@router.post("/details", response_model=DetailResponse)
def get_details(req: DetailRequest):
    """Bulk job details → auto-POST to ingest"""
    log.info(f"[DETAILS] Starting — {len(req.job_ids)} job IDs")
    start = time.time()
    jobs = []
    errors = 0
    scraped_at = datetime.now(timezone.utc).isoformat()

    def _fetch(job_id):
        raw = fetch_detail(job_id)
        time.sleep(REQUEST_DELAY)
        if raw:
            return IngestJob(**parse_job(raw, scraped_at))
        return None

    with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as ex:
        futures = {ex.submit(_fetch, jid): jid for jid in req.job_ids}
        for i, fut in enumerate(as_completed(futures), 1):
            result = fut.result()
            if result:
                jobs.append(result)
            else:
                errors += 1
                log.warning(f"  [{i}/{len(req.job_ids)}] FAILED {futures[fut]}")

    detail_time = time.time() - start
    log.info(f"[DETAILS] Scraped {len(jobs)}/{len(req.job_ids)} in {fmt_time(detail_time)} ({errors} errors)")

    payload = IngestPayload(source="naukri", jobs=jobs)
    ingest_result = post_to_ingest(payload)
    log.info(f"[INGEST] Posted {len(jobs)} jobs → {ingest_result['status']}")

    return DetailResponse(
        total_requested=len(req.job_ids),
        total_fetched=len(jobs),
        errors=errors,
        payload=payload,
        ingest_response=ingest_result,
    )


@router.post("/pipeline", response_model=PipelineResponse)
def run_pipeline(req: PipelineRequest):
    """
    Full pipeline: search → collect job IDs → fetch details → POST to ingest
    If keywords empty, uses all 30 roles.
    Posts in batches of 50 to avoid timeout.
    """
    keywords = req.keywords if req.keywords else ALL_ROLES
    scraped_at = datetime.now(timezone.utc).isoformat()
    pipeline_start = time.time()

    log.info("=" * 60)
    log.info(f"[PIPELINE] Starting — {len(keywords)} keywords, max_pages={req.max_pages}, job_age={req.job_age}")
    log.info("=" * 60)

    # ── Step 1: Search ──
    search_start = time.time()
    seen_ids = set()
    job_ids = []

    with ThreadPoolExecutor(max_workers=SEARCH_WORKERS) as ex:
        futures = {ex.submit(search_role, kw, req.max_pages, req.job_age): kw for kw in keywords}
        for i, fut in enumerate(as_completed(futures), 1):
            kw = futures[fut]
            stubs, total = fut.result()
            new = 0
            for stub in stubs:
                jid = stub["job_id"]
                if jid and jid not in seen_ids:
                    seen_ids.add(jid)
                    job_ids.append(jid)
                    new += 1
            log.info(f"  [{i}/{len(keywords)}] {kw:<30} → {len(stubs):>3} found, {new:>3} new  (total: {len(job_ids)})")

    search_time = time.time() - search_start
    log.info("-" * 60)
    log.info(f"[SEARCH DONE] {len(job_ids)} unique URLs in {fmt_time(search_time)}")
    log.info("-" * 60)

    # ── Step 2: Fetch details + ingest in rolling batches ──
    detail_start = time.time()
    all_jobs = []
    errors = 0
    ingest_results = []
    batch_num = 0
    batch = []
    batch_lock = threading.Lock()

    def _flush_batch(force=False):
        nonlocal batch, batch_num
        with batch_lock:
            if len(batch) >= BATCH_SIZE or (force and batch):
                chunk = batch[:BATCH_SIZE] if not force else batch[:]
                batch = batch[len(chunk):]
                batch_num += 1
                num = batch_num
        if 'chunk' not in dir() or not chunk:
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
