"""
Naukri API client — v3 search + v4 detail
Pure requests, RSA nkparam generation
Output matches ingest API format: POST /api/v1/jobs/ingest
"""

import base64
import logging
import random
import re
import time

import truststore
truststore.inject_into_ssl()

import certifi
import requests
from Crypto.Cipher import PKCS1_v1_5
from Crypto.PublicKey import RSA

log = logging.getLogger("naukri-api")

from app.services.naukri.config import (
    RSA_PUB_KEY, BASE_HEADERS, CITY_TYPE_GIDS,
    WFH_MAP, RESULTS_PER_PAGE, REQUEST_DELAY,
)

MAX_RETRIES = 3
RETRY_DELAYS = [5, 15, 30]  # seconds — escalating backoff


def generate_nkparam(identifier: str) -> str:
    key = RSA.import_key(base64.b64decode(RSA_PUB_KEY))
    cipher = PKCS1_v1_5.new(key)
    plaintext = f"v0|{int(time.time() * 1000)}|121_{identifier}"
    encrypted = cipher.encrypt(plaintext.encode())
    return base64.b64encode(encrypted).decode()


def strip_html(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _request_with_retry(url: str, headers: dict, label: str) -> requests.Response | None:
    """GET with retry on 406 (recaptcha). Fresh nkparam on each retry."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=30)
            if resp.status_code == 200:
                return resp
            if resp.status_code == 406 and attempt < MAX_RETRIES:
                delay = RETRY_DELAYS[attempt]
                log.warning(f"[RETRY] 406 for {label} — waiting {delay}s (attempt {attempt + 1}/{MAX_RETRIES})")
                time.sleep(delay)
                # Regenerate nkparam with fresh timestamp
                identifier = headers.get("_id", "")
                if identifier:
                    headers["nkparam"] = generate_nkparam(identifier)
                continue
            log.warning(f"[{label}] {resp.status_code}: {resp.text[:200]}")
            return None
        except Exception as e:
            log.error(f"[{label}] Exception: {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAYS[attempt])
                continue
            return None
    return None


# ==================== v3 SEARCH ====================

def search_page(keyword: str, page: int = 1, job_age: int = 1) -> dict | None:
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
    headers = {**BASE_HEADERS, "nkparam": generate_nkparam(keyword), "_id": keyword}
    resp = _request_with_retry(url, headers, f"v3 '{keyword}' p{page}")
    if resp:
        return resp.json()
    return None


def parse_job_stub(raw: dict) -> dict:
    jd_url = raw.get("jdURL", "")
    if jd_url and not jd_url.startswith("http"):
        jd_url = f"https://www.naukri.com{jd_url}"
    return {
        "job_id": raw.get("jobId", ""),
        "title": raw.get("title", ""),
        "company_name": raw.get("companyName", ""),
        "job_url": jd_url,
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
