"""
Hirist API client - fetches jobs from gladiator.hirist.tech API
Returns jobs in IngestJob format (without posting to ingest API yet)
"""

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests

from hirist.detail_parser import get_enhanced_job_details

log = logging.getLogger("hirist-scraper")

# Load config
CONFIG_PATH = Path(__file__).parent / "config.json"
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)

BASE_URL = "https://gladiator.hirist.tech"
HIRIST_WEB_BASE = CONFIG["base_url"]

HEADERS = {
    "User-Agent": CONFIG["scraping"]["user_agent"],
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": HIRIST_WEB_BASE,
    "Origin": HIRIST_WEB_BASE,
}


def strip_html(text: str) -> str:
    """Basic HTML tag removal"""
    if not text:
        return ""
    import re
    return re.sub(r"<[^>]+>", "", text).strip()


def get_category_jobs(
    category_id: int, page: int = 0, size: int = 20, posting_days: int = 0
) -> Optional[dict]:
    """
    Fetch jobs by category from Hirist API
    URL: https://gladiator.hirist.tech/job/category/?page=0&industry=&categoryId=1&size=20&postedWithin=3

    Args:
        category_id: Category ID (1-17)
        page: Page number (0-indexed)
        size: Jobs per page (default 20)
        posting_days: Filter by posting age (0=all, 3, 7, 15, 30 days)
    """
    url = f"{BASE_URL}/job/category/"
    params = {
        "page": page,
        "industry": "",
        "categoryId": category_id,
        "size": size,
    }

    # Add posting filter if specified
    if posting_days > 0:
        params["postedWithin"] = posting_days

    try:
        resp = requests.get(
            url,
            params=params,
            headers=HEADERS,
            timeout=CONFIG["scraping"]["timeout"],
        )
        if resp.status_code == 200:
            return resp.json()
        log.warning(f"[HIRIST] {resp.status_code} for category {category_id} page {page}")
        return None
    except Exception as e:
        log.error(f"[HIRIST] Error fetching category {category_id} page {page}: {e}")
        return None


def get_job_detail(job_id: int) -> Optional[dict]:
    """
    Fetch single job detail from Hirist API
    URL: https://gladiator.hirist.tech/job/{job_id}
    """
    url = f"{BASE_URL}/job/{job_id}"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=CONFIG["scraping"]["timeout"])
        if resp.status_code == 200:
            return resp.json()
        log.warning(f"[HIRIST] {resp.status_code} for job {job_id}")
        return None
    except Exception as e:
        log.error(f"[HIRIST] Error fetching job {job_id}: {e}")
        return None


def parse_hirist_job(job_data: dict, scraped_at: str = "", detail_data: Optional[dict] = None, enhanced_details: Optional[dict] = None) -> dict:
    """
    Parse Hirist job data into IngestJob format
    Matches the same structure as Naukri's IngestJob model

    Args:
        job_data: Raw job data from gladiator API
        scraped_at: Timestamp
        detail_data: API detail response (from /job/{id})
        enhanced_details: Parsed HTML detail page data (responsibilities, skills breakdown, etc.)
    """

    # Extract company data
    company_data = job_data.get("companyData", {})
    ambition_box = company_data.get("ambitionBoxInfo", {})

    # Extract location
    locations = job_data.get("locations", [])
    location_str = ", ".join([loc.get("name", "") for loc in locations if loc.get("name")])

    # Extract tags/skills
    tags = job_data.get("tags", [])
    mandatory_skills = [tag.get("name", "") for tag in tags if tag.get("isMandatory") and tag.get("name")]
    other_skills = [tag.get("name", "") for tag in tags if not tag.get("isMandatory") and tag.get("name")]
    all_skills = [tag.get("name", "") for tag in tags if tag.get("name")]

    # Experience text
    min_exp = job_data.get("min", 0)
    max_exp = job_data.get("max", 0)
    exp_text = f"{min_exp}-{max_exp} Yrs" if min_exp or max_exp else ""

    # Salary
    min_sal = job_data.get("minSal", 0)
    max_sal = job_data.get("maxSal", 0)
    hide_sal = job_data.get("hideSal", 1)

    if hide_sal or (not min_sal and not max_sal):
        salary_text = "Not Disclosed"
    else:
        salary_text = f"{min_sal}-{max_sal} Lakhs"

    # Company rating
    rating = ambition_box.get("aggregateRating") or ambition_box.get("aggregateRatingOneDecimal")
    if rating:
        try:
            rating = float(rating)
        except (ValueError, TypeError):
            rating = None

    # Reviews count
    reviews = ambition_box.get("reviewsCount", 0)
    if isinstance(reviews, str):
        reviews = int(reviews.replace(",", "")) if reviews else 0

    # Job posted time
    created_time_ms = job_data.get("createdTimeMs", 0)
    if created_time_ms:
        # Convert milliseconds to days ago
        now_ms = int(time.time() * 1000)
        days_ago = (now_ms - created_time_ms) / (1000 * 60 * 60 * 24)
        posted_days_ago = f"{int(days_ago)} days ago"
    else:
        posted_days_ago = ""

    # Work mode
    work_from_home = job_data.get("workFromHome", 0)
    if work_from_home:
        location_str = f"Remote - {location_str}" if location_str else "Remote"

    # Company overview
    company_overview = strip_html(ambition_box.get("aboutCompany", ""))

    # Extract description from detail_data if available
    description = ""
    short_description = ""
    if detail_data:
        jd = detail_data.get("data", {}).get("jd", {})
        description = strip_html(jd.get("desc", ""))
        short_description = strip_html(jd.get("shortDesc", ""))

    # Enhanced details from HTML page parsing
    responsibilities = []
    required_skills_breakdown = {}
    preferred_skills_list = []
    work_environment = {}
    role_summary = ""

    if enhanced_details:
        responsibilities = enhanced_details.get("responsibilities", [])
        required_skills_breakdown = enhanced_details.get("required_skills", {})
        preferred_skills_list = enhanced_details.get("preferred_skills", [])
        work_environment = enhanced_details.get("work_environment", {})
        role_summary = enhanced_details.get("role_summary", "")

        # Override description with role summary if available
        if role_summary:
            description = role_summary

        # Enhance skills with breakdown
        prog_langs = required_skills_breakdown.get("programming_languages", [])
        core_tech = required_skills_breakdown.get("core_technologies", [])
        tools = required_skills_breakdown.get("tools_frameworks", [])

        # Update all_skills with enhanced breakdown
        if prog_langs or core_tech or tools:
            all_skills = prog_langs + core_tech + tools

        # Update preferred skills
        if preferred_skills_list:
            mandatory_skills = preferred_skills_list

    # Build the job dict
    job_dict = {
        "title": job_data.get("title", ""),
        "companyName": company_data.get("companyName", ""),
        "logoPathV3": company_data.get("logoPath") or company_data.get("logo"),
        "companyUrl": None,  # Hirist doesn't provide direct company URL in API
        "companyRating": rating,
        "companyReviews": reviews,
        "companyOverview": company_overview if company_overview else None,
        "jdURL": job_data.get("jobDetailUrl", ""),
        "jobId": str(job_data.get("id", "")),
        "location": location_str,
        "experienceText": exp_text,
        "salaryText": salary_text,
        "salary_text": salary_text,
        "short_description": short_description,
        "description": description,
        "role": job_data.get("jobdesignation"),
        "department": None,
        "employmentType": None,
        "roleCategory": None,
        "industryType": job_data.get("industry") if job_data.get("industry") else None,
        "detailSkills": ", ".join(all_skills),
        "keySkills": other_skills,
        "preferredSkills": mandatory_skills,
        "education_ug": "",
        "education_pg": "",
        "openings": None,
        "applicants": str(job_data.get("applyCount", "")),
        "diversity_preference": _get_diversity_preference(job_data),
        "postedDaysAgo": posted_days_ago,
        "scrapedAt": scraped_at,
    }

    # Add enhanced fields if available
    if enhanced_details:
        job_dict["responsibilities"] = responsibilities
        job_dict["required_skills"] = required_skills_breakdown
        job_dict["work_environment"] = work_environment

    return job_dict


def _get_diversity_preference(job_data: dict) -> Optional[str]:
    """Extract diversity preference flags"""
    prefs = []
    if job_data.get("femaleCandidate"):
        prefs.append("Female")
    if job_data.get("differentlyAbled"):
        prefs.append("Differently Abled")
    if job_data.get("exDefence"):
        prefs.append("Ex-Defence")
    if job_data.get("femaleBackWorkForce"):
        prefs.append("Female Back to Workforce")

    return ", ".join(prefs) if prefs else None


def scrape_category(category_key: str, max_pages: int = 50) -> tuple[list[dict], int]:
    """
    Scrape all jobs for a given category
    Returns (job_list, total_jobs_found)
    """
    category = CONFIG["categories"].get(category_key)
    if not category or not category.get("enabled"):
        log.warning(f"Category {category_key} not found or disabled")
        return [], 0

    category_id = category["category_id"]
    category_name = category["name"]

    log.info(f"[HIRIST] Scraping category: {category_name} (ID: {category_id})")

    jobs = []
    page = 0
    scraped_at = datetime.now(timezone.utc).isoformat()

    while page < max_pages:
        data = get_category_jobs(category_id, page=page)
        if not data:
            break

        job_list = data.get("data", [])
        if not job_list:
            break

        for job_raw in job_list:
            job = parse_hirist_job(job_raw, scraped_at)
            jobs.append(job)

        log.info(f"  Page {page}: {len(job_list)} jobs (total: {len(jobs)})")

        # Check if there are more pages
        # Hirist doesn't provide total count, so we stop when we get empty results
        if len(job_list) < 20:  # Less than page size means last page
            break

        page += 1
        time.sleep(CONFIG["scraping"]["request_delay"])

    log.info(f"[HIRIST] Category {category_name}: {len(jobs)} jobs scraped")
    return jobs, len(jobs)


def scrape_all_categories(max_pages_per_category: int = 50) -> list[dict]:
    """
    Scrape all enabled categories
    Returns list of all jobs
    """
    all_jobs = []

    for category_key, category in CONFIG["categories"].items():
        if not category.get("enabled"):
            continue

        jobs, _ = scrape_category(category_key, max_pages_per_category)
        all_jobs.extend(jobs)

        time.sleep(CONFIG["scraping"]["request_delay"])

    log.info(f"[HIRIST] Total jobs scraped: {len(all_jobs)}")
    return all_jobs


def scrape_jobs_bulk(
    category_ids: list[int],
    max_pages: int = 10,
    posting_days: int = 0,
    fetch_details: bool = False,
) -> tuple[list[dict], dict]:
    """
    Bulk scrape jobs from multiple categories with options

    Args:
        category_ids: List of category IDs to scrape (1-17)
        max_pages: Max pages per category
        posting_days: Filter by posting age (0=all, 3, 7, 15, 30)
        fetch_details: Whether to fetch full job details

    Returns:
        (jobs_list, stats_dict)
    """
    scraped_at = datetime.now(timezone.utc).isoformat()
    all_jobs = []
    stats = {
        "categories_scraped": len(category_ids),
        "total_jobs_found": 0,
        "details_fetched": 0,
        "errors": 0,
    }

    log.info(f"[HIRIST BULK] Starting scrape for {len(category_ids)} categories")
    log.info(f"  Max pages: {max_pages}, Posting filter: {posting_days} days, Fetch details: {fetch_details}")

    for cat_id in category_ids:
        log.info(f"\n[CATEGORY {cat_id}] Scraping...")

        page = 0
        category_jobs = []

        while page < max_pages:
            data = get_category_jobs(cat_id, page=page, posting_days=posting_days)
            if not data:
                break

            job_list = data.get("data", [])
            if not job_list:
                break

            for job_raw in job_list:
                # Parse basic job data
                detail_data = None
                enhanced_details = None

                # Fetch details if requested
                if fetch_details:
                    job_id = job_raw.get("id")
                    job_detail_url = job_raw.get("jobDetailUrl", "")

                    # Fetch API detail
                    if job_id:
                        detail_data = get_job_detail(job_id)
                        if detail_data:
                            stats["details_fetched"] += 1
                        else:
                            stats["errors"] += 1
                        time.sleep(0.5)  # Small delay for detail fetches

                    # Fetch HTML detail page (enhanced data)
                    if job_detail_url:
                        enhanced_details = get_enhanced_job_details(job_detail_url)
                        if enhanced_details:
                            log.info(f"    ✓ Enhanced details for job {job_id}")
                        else:
                            log.warning(f"    ✗ Failed to fetch enhanced details for job {job_id}")
                        time.sleep(1)  # Respectful delay for HTML scraping

                job = parse_hirist_job(job_raw, scraped_at, detail_data, enhanced_details)
                category_jobs.append(job)

            log.info(f"  Page {page}: {len(job_list)} jobs")

            # Check if last page
            if len(job_list) < 20:
                break

            page += 1
            time.sleep(CONFIG["scraping"]["request_delay"])

        log.info(f"[CATEGORY {cat_id}] Done: {len(category_jobs)} jobs")
        all_jobs.extend(category_jobs)
        stats["total_jobs_found"] = len(all_jobs)

    log.info(f"\n[HIRIST BULK] Complete: {stats['total_jobs_found']} total jobs")
    if fetch_details:
        log.info(f"  Details fetched: {stats['details_fetched']}, Errors: {stats['errors']}")

    return all_jobs, stats
