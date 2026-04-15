"""
Naukri API client — async version with proper error handling
v3 search + v4 detail with RSA nkparam generation
"""

import asyncio
import base64
import logging
import random
import re
import time
from typing import Optional, Dict, Any

import truststore
truststore.inject_into_ssl()

import httpx
from Crypto.Cipher import PKCS1_v1_5
from Crypto.PublicKey import RSA

from app.core.config import settings
from app.models.exceptions import (
    RateLimitError,
    NotFoundError,
    JobNotFoundError,
    ScraperNetworkError,
    ScraperException,
)
from app.services.naukri.config import (
    RSA_PUB_KEY,
    BASE_HEADERS,
    CITY_TYPE_GIDS,
    WFH_MAP,
    RESULTS_PER_PAGE,
    REQUEST_DELAY,
)
from app.utils.retry import async_retry

log = logging.getLogger(__name__)


def generate_nkparam(identifier: str) -> str:
    """Generate RSA-encrypted nkparam for Naukri API."""
    key = RSA.import_key(base64.b64decode(RSA_PUB_KEY))
    cipher = PKCS1_v1_5.new(key)
    plaintext = f"v0|{int(time.time() * 1000)}|121_{identifier}"
    encrypted = cipher.encrypt(plaintext.encode())
    return base64.b64encode(encrypted).decode()


def strip_html(html: str) -> str:
    """Remove HTML tags and normalize whitespace."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


class NaukriHTTPClient:
    """Async HTTP client for Naukri API with retry logic."""

    def __init__(self):
        self.client: Optional[httpx.AsyncClient] = None
        self.timeout = settings.REQUEST_TIMEOUT
        self.max_retries = settings.MAX_RETRIES

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create async client."""
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=self.timeout)
        return self.client

    async def close(self) -> None:
        """Close client."""
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    async def get_with_retry(
        self,
        url: str,
        headers: Dict[str, str],
        label: str,
    ) -> Dict[str, Any] | None:
        """
        GET request with retry on rate limit (406).
        Fresh nkparam on each retry.
        """
        client = await self._get_client()

        for attempt in range(self.max_retries + 1):
            try:
                response = await client.get(url, headers=headers)

                if response.status_code == 200:
                    return response.json()

                if response.status_code == 406:
                    if attempt < self.max_retries:
                        delay = settings.RETRY_DELAY_BASE * (2 ** attempt)
                        delay = min(delay, 120.0)  # max 2 minutes
                        log.warning(
                            f"[RETRY] 406 Rate limit for {label} — "
                            f"waiting {delay:.1f}s (attempt {attempt + 1}/{self.max_retries + 1})"
                        )
                        await asyncio.sleep(delay)
                        # Regenerate nkparam with fresh timestamp
                        identifier = headers.get("_id", "")
                        if identifier:
                            headers["nkparam"] = generate_nkparam(identifier)
                        continue
                    else:
                        raise RateLimitError("Rate limited after all retries")

                log.warning(f"[{label}] HTTP {response.status_code}: {response.text[:200]}")
                return None

            except httpx.TimeoutException as e:
                log.error(f"[{label}] Timeout: {str(e)}")
                raise ScraperNetworkError(f"Request timeout: {str(e)}")
            except httpx.ConnectError as e:
                log.error(f"[{label}] Connection error: {str(e)}")
                raise ScraperNetworkError(f"Connection error: {str(e)}")
            except Exception as e:
                log.error(f"[{label}] Exception: {str(e)}")
                if attempt < self.max_retries:
                    await asyncio.sleep(1)
                    continue
                raise ScraperException(f"Failed to fetch {label}: {str(e)}")

        return None


# Global client instance
_naukri_client: Optional[NaukriHTTPClient] = None


async def get_naukri_client() -> NaukriHTTPClient:
    """Get global Naukri client instance."""
    global _naukri_client
    if _naukri_client is None:
        _naukri_client = NaukriHTTPClient()
    return _naukri_client


async def close_naukri_client() -> None:
    """Close global Naukri client."""
    global _naukri_client
    if _naukri_client is not None:
        await _naukri_client.close()
        _naukri_client = None


# ==================== v3 SEARCH ====================


async def search_page(
    keyword: str,
    page: int = 1,
    job_age: int = 1,
) -> Dict[str, Any] | None:
    """
    Async Naukri v3 search for single page.

    Args:
        keyword: Search keyword
        page: Page number
        job_age: Job age in days

    Returns:
        Search response dict or None on error
    """
    seo_key = keyword.lower().replace(" ", "-") + "-jobs"
    city_params = "&".join(f"cityTypeGid={gid}" for gid in CITY_TYPE_GIDS)
    url = (
        f"https://www.naukri.com/jobapi/v3/search?"
        f"noOfResults={RESULTS_PER_PAGE}"
        f"&keyword={keyword}"
        f"&searchType=adv_1&urlType=search_by_keyword"
        f"&k={keyword}&sort=r&seoKey={seo_key}&src=qsbUsage"
        f"&pageNo={page}&jobAge={job_age}&{city_params}"
    )

    headers = {
        **BASE_HEADERS,
        "nkparam": generate_nkparam(keyword),
        "_id": keyword,
    }

    client = await get_naukri_client()
    return await client.get_with_retry(url, headers, f"v3 '{keyword}' p{page}")


def parse_job_stub(raw: Dict[str, Any]) -> Dict[str, str]:
    """Parse job stub from search results."""
    jd_url = raw.get("jdURL", "")
    if jd_url and not jd_url.startswith("http"):
        jd_url = f"https://www.naukri.com{jd_url}"

    return {
        "job_id": raw.get("jobId", ""),
        "title": raw.get("title", ""),
        "company_name": raw.get("companyName", ""),
        "job_url": jd_url,
    }


async def search_role(
    keyword: str,
    max_pages: int = 50,
    job_age: int = 1,
) -> tuple[list[Dict[str, str]], int]:
    """
    Async search for keyword across multiple pages.

    Args:
        keyword: Search keyword
        max_pages: Max pages to search
        job_age: Job age in days

    Returns:
        Tuple of (job_stubs, total_available)
    """
    try:
        data = await search_page(keyword, 1, job_age)
        if not data:
            log.warning(f"No search results for '{keyword}'")
            return [], 0

        total = data.get("noOfJobs", 0)
        pages = min((total + RESULTS_PER_PAGE - 1) // RESULTS_PER_PAGE, max_pages)

        stubs = [parse_job_stub(j) for j in data.get("jobDetails", [])]

        # Fetch remaining pages concurrently with delay
        if pages > 1:
            tasks = []
            for page in range(2, pages + 1):
                await asyncio.sleep(random.uniform(REQUEST_DELAY * 0.8, REQUEST_DELAY * 1.2))
                tasks.append(search_page(keyword, page, job_age))

            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, dict):
                    stubs.extend(parse_job_stub(j) for j in result.get("jobDetails", []))
                elif isinstance(result, Exception):
                    log.warning(f"Error fetching page for {keyword}: {result}")

        log.info(f"[SEARCH] '{keyword}' → {len(stubs)} stubs / {total} total")
        return stubs, total

    except ScraperNetworkError as e:
        log.error(f"Network error searching '{keyword}': {e.message}")
        return [], 0
    except Exception as e:
        log.error(f"Error searching '{keyword}': {str(e)}")
        return [], 0


# ==================== v4 DETAIL ====================


async def fetch_detail(job_id: str) -> Dict[str, Any] | None:
    """
    Async fetch job detail from v4 API.

    Args:
        job_id: Naukri job ID

    Returns:
        Job detail dict or None if not found

    Raises:
        JobNotFoundError: If job not found
        RateLimitError: If rate limited
        ScraperNetworkError: If network error
    """
    headers = {
        **BASE_HEADERS,
        "nkparam": generate_nkparam(job_id),
        "_id": job_id,
    }
    url = f"https://www.naukri.com/jobapi/v4/job/{job_id}?src=qsbUsage&xp=1&px=1"

    client = await get_naukri_client()

    try:
        data = await client.get_with_retry(url, headers, f"v4 {job_id}")

        if not data:
            raise JobNotFoundError(job_id)

        if "jobDetails" in data:
            return data

        raise JobNotFoundError(job_id)

    except RateLimitError as e:
        log.warning(f"Rate limited for job {job_id}: {e.message}")
        raise
    except JobNotFoundError:
        raise
    except ScraperNetworkError as e:
        log.error(f"Network error fetching {job_id}: {e.message}")
        raise
    except Exception as e:
        log.error(f"Error fetching job {job_id}: {str(e)}")
        raise JobNotFoundError(job_id)


def parse_job(raw: Dict[str, Any], scraped_at: str = "") -> Dict[str, Any]:
    """Parse v4 response into ingest API format."""
    jd = raw.get("jobDetails", {})
    cd = jd.get("companyDetail", {})
    ab = raw.get("ambitionBoxDetails", {})
    comp_info = ab.get("companyInfo", {})
    sal = jd.get("salaryDetail", {})
    edu = jd.get("education", {})
    skills_data = jd.get("keySkills", {})

    preferred = [s.get("label", "") for s in skills_data.get("preferred", [])]
    other = [s.get("label", "") for s in skills_data.get("other", [])]
    all_skills = list(dict.fromkeys(preferred + other))
    locations = [loc.get("label", "") for loc in jd.get("locations", [])]
    wfh_type = str(jd.get("wfhType", ""))
    work_mode = WFH_MAP.get(wfh_type, "")

    # Build location string: "Hybrid - Bengaluru, Pune"
    loc_str = ", ".join(locations)
    if work_mode and work_mode != "Office":
        loc_str = f"{work_mode} - {loc_str}" if loc_str else work_mode

    # Experience text: "2-5 Yrs"
    exp_min = jd.get("minimumExperience")
    exp_max = jd.get("maximumExperience")
    exp_text = ""
    if exp_min is not None and exp_max is not None:
        exp_text = f"{exp_min}-{exp_max} Yrs"
    elif exp_min is not None:
        exp_text = f"{exp_min}+ Yrs"

    # Salary text
    sal_text = sal.get("label", "Not Disclosed")

    # Rating
    rating = comp_info.get("AggregateRating")
    if rating:
        try:
            rating = float(rating)
        except (ValueError, TypeError):
            rating = None

    reviews = comp_info.get("ReviewsCount", 0)
    if isinstance(reviews, str):
        reviews = int(reviews.replace(",", "")) if reviews else 0

    # Job URL
    jd_url = jd.get("staticUrl", "")
    if jd_url and not jd_url.startswith("http"):
        jd_url = f"https://www.naukri.com{jd_url}"

    return {
        "title": jd.get("title", ""),
        "companyName": cd.get("name", ""),
        "logoPathV3": jd.get("clientLogo"),
        "companyUrl": jd.get("companyPageUrl"),
        "companyRating": rating,
        "companyReviews": reviews,
        "companyOverview": None,
        "jdURL": jd_url,
        "jobId": jd.get("jobId", ""),
        "location": loc_str,
        "experienceText": exp_text,
        "salaryText": sal_text,
        "salary_text": sal_text,
        "short_description": jd.get("shortDescription", ""),
        "description": strip_html(jd.get("description", "")),
        "role": jd.get("jobRole"),
        "department": jd.get("functionalArea"),
        "employmentType": jd.get("employmentType"),
        "roleCategory": jd.get("roleCategory"),
        "industryType": jd.get("industry"),
        "detailSkills": ", ".join(all_skills),
        "keySkills": other,
        "preferredSkills": preferred,
        "education_ug": ", ".join(edu.get("ug", [])),
        "education_pg": ", ".join(edu.get("pg", [])),
        "openings": jd.get("vacancy"),
        "applicants": str(jd.get("applyCount", "")),
        "diversity_preference": None,
        "postedDaysAgo": jd.get("createdDate", ""),
        "scrapedAt": scraped_at,
    }



def search_role(keyword: str, max_pages: int = 50, job_age: int = 1) -> tuple[list[dict], int]:
    """Returns (job_stubs, total_available)"""
    data = search_page(keyword, 1, job_age)
    if not data:
        return [], 0

    total = data.get("noOfJobs", 0)
    pages = min((total + RESULTS_PER_PAGE - 1) // RESULTS_PER_PAGE, max_pages)

    stubs = [parse_job_stub(j) for j in data.get("jobDetails", [])]

    for page in range(2, pages + 1):
        time.sleep(random.uniform(REQUEST_DELAY, REQUEST_DELAY + 1.0))
        data = search_page(keyword, page, job_age)
        if data:
            stubs.extend(parse_job_stub(j) for j in data.get("jobDetails", []))

    return stubs, total


# ==================== v4 DETAIL ====================

def fetch_detail(job_id: str) -> dict | None:
    headers = {**BASE_HEADERS, "nkparam": generate_nkparam(job_id), "_id": job_id}
    url = f"https://www.naukri.com/jobapi/v4/job/{job_id}?src=qsbUsage&xp=1&px=1"
    resp = _request_with_retry(url, headers, f"v4 {job_id}")
    if resp:
        data = resp.json()
        if "jobDetails" in data:
            return data
    return None


def parse_job(raw: dict, scraped_at: str = "") -> dict:
    """Parse v4 response into ingest API format"""
    jd = raw.get("jobDetails", {})
    cd = jd.get("companyDetail", {})
    ab = raw.get("ambitionBoxDetails", {})
    comp_info = ab.get("companyInfo", {})
    sal = jd.get("salaryDetail", {})
    edu = jd.get("education", {})
    skills_data = jd.get("keySkills", {})

    preferred = [s.get("label", "") for s in skills_data.get("preferred", [])]
    other = [s.get("label", "") for s in skills_data.get("other", [])]
    all_skills = list(dict.fromkeys(preferred + other))
    locations = [loc.get("label", "") for loc in jd.get("locations", [])]
    wfh_type = str(jd.get("wfhType", ""))
    work_mode = WFH_MAP.get(wfh_type, "")

    # Build location string: "Hybrid - Bengaluru, Pune"
    loc_str = ", ".join(locations)
    if work_mode and work_mode != "Office":
        loc_str = f"{work_mode} - {loc_str}" if loc_str else work_mode

    # Experience text: "2-5 Yrs"
    exp_min = jd.get("minimumExperience")
    exp_max = jd.get("maximumExperience")
    exp_text = ""
    if exp_min is not None and exp_max is not None:
        exp_text = f"{exp_min}-{exp_max} Yrs"
    elif exp_min is not None:
        exp_text = f"{exp_min}+ Yrs"

    # Salary text
    sal_text = sal.get("label", "Not Disclosed")

    # Rating
    rating = comp_info.get("AggregateRating")
    if rating:
        try:
            rating = float(rating)
        except (ValueError, TypeError):
            rating = None

    reviews = comp_info.get("ReviewsCount", 0)
    if isinstance(reviews, str):
        reviews = int(reviews.replace(",", "")) if reviews else 0

    # Job URL
    jd_url = jd.get("staticUrl", "")
    if jd_url and not jd_url.startswith("http"):
        jd_url = f"https://www.naukri.com{jd_url}"

    return {
        "title": jd.get("title", ""),
        "companyName": cd.get("name", ""),
        "logoPathV3": jd.get("clientLogo"),
        "companyUrl": jd.get("companyPageUrl"),
        "companyRating": rating,
        "companyReviews": reviews,
        "companyOverview": None,
        "jdURL": jd_url,
        "jobId": jd.get("jobId", ""),
        "location": loc_str,
        "experienceText": exp_text,
        "salaryText": sal_text,
        "salary_text": sal_text,
        "short_description": jd.get("shortDescription", ""),
        "description": strip_html(jd.get("description", "")),
        "role": jd.get("jobRole"),
        "department": jd.get("functionalArea"),
        "employmentType": jd.get("employmentType"),
        "roleCategory": jd.get("roleCategory"),
        "industryType": jd.get("industry"),
        "detailSkills": ", ".join(all_skills),
        "keySkills": other,
        "preferredSkills": preferred,
        "education_ug": ", ".join(edu.get("ug", [])),
        "education_pg": ", ".join(edu.get("pg", [])),
        "openings": jd.get("vacancy"),
        "applicants": str(jd.get("applyCount", "")),
        "diversity_preference": None,
        "postedDaysAgo": jd.get("createdDate", ""),
        "scrapedAt": scraped_at,
    }
