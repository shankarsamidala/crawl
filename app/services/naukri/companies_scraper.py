"""
Naukri Companies API Scraper
Scrapes company listings from Naukri company search API
Saves results to JSON files
"""

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests

log = logging.getLogger("naukri-companies")

SEARCH_URL = "https://www.naukri.com/companyapi/v1/search"
DETAILS_URL = "https://www.naukri.com/companyapi/v1/company-group-data"

BASE_HEADERS = {
    "accept": "application/json, text/javascript, */*; q=0.01",
    "accept-language": "en-GB,en-US;q=0.9,en;q=0.8",
    "appid": "135",
    "clientid": "m0b5",
    "content-type": "application/json",
    "systemid": "naukriIndia",
    "user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
}

# Company categories from Naukri
COMPANY_CATEGORIES = {
    "mnc": {
        "id": 101,
        "title": "MNCs actively hiring",
        "seoKey": "/mnc-companies-in-india-cat101",
    },
    "startups": {
        "id": 102,
        "title": "Startups actively hiring",
        "seoKey": "/startup-companies-in-india-cat102",
    },
    "fortune_500": {
        "id": 103,
        "title": "Fortune 500 companies",
        "seoKey": "/fortune-500-companies-in-india-cat103",
    },
    "unicorns": {
        "id": 104,
        "title": "Unicorn companies",
        "seoKey": "/unicorn-companies-in-india-cat104",
    },
    "product": {
        "id": 105,
        "title": "Product-based companies",
        "seoKey": "/product-based-companies-in-india-cat105",
    },
    "internet": {
        "id": 106,
        "title": "Internet companies",
        "seoKey": "/internet-companies-in-india-cat106",
    },
}


def scrape_companies_page(
    category_id: int,
    page_no: int = 1,
    title: str = "",
    seo_key: str = "",
    qcount: int = 20,
) -> Optional[dict]:
    """
    Scrape a single page of companies

    Args:
        category_id: Company category ID (101-106)
        page_no: Page number (1-indexed)
        title: Category title
        seo_key: SEO key for the category
        qcount: Results per page (default 20)

    Returns:
        API response dict or None on error
    """
    params = {
        "searchType": "companySearch",
        "qcount": qcount,
        "src": "gnbCompanies_homepage_srch",
        "title": title,
        "categoryId": category_id,
        "pageNo": page_no,
        "category_id": category_id,
        "seoKey": seo_key,
        "urltype": "search_by_category_id",
    }

    try:
        response = requests.get(
            SEARCH_URL,
            params=params,
            headers=BASE_HEADERS,
            timeout=30,
        )

        if response.status_code == 200:
            return response.json()
        else:
            log.warning(f"[COMPANIES] HTTP {response.status_code} for category {category_id} page {page_no}")
            return None

    except Exception as e:
        log.error(f"[COMPANIES] Error scraping category {category_id} page {page_no}: {e}")
        return None


def fetch_company_details(group_id: int) -> Optional[dict]:
    """
    Fetch detailed company information

    Args:
        group_id: Company group ID

    Returns:
        Company details dict or None on error
    """
    try:
        url = f"{DETAILS_URL}/{group_id}"
        response = requests.get(url, headers=BASE_HEADERS, timeout=30)

        if response.status_code == 200:
            return response.json()
        else:
            log.warning(f"[COMPANIES] HTTP {response.status_code} for company {group_id}")
            return None

    except Exception as e:
        log.error(f"[COMPANIES] Error fetching details for company {group_id}: {e}")
        return None


def clean_company_data(basic_info: dict, details: Optional[dict]) -> dict:
    """
    Extract only important/useful fields from company data

    Args:
        basic_info: Basic company info from search results
        details: Detailed company info from details API

    Returns:
        Cleaned company data dict
    """
    cleaned = {
        "groupId": basic_info.get("groupId"),
        "groupName": basic_info.get("groupName"),
        "logo": basic_info.get("groupLogo", {}).get("desktop"),
        "rating": basic_info.get("rating"),
        "reviewsCount": basic_info.get("reviewsCount"),
        "hasLiveJob": basic_info.get("hasLiveJob", False),
        "tags": basic_info.get("groupTags", {}),
        "jobsURL": f"https://www.naukri.com{basic_info.get('groupJobsURL', '')}",
    }

    # Add details if available
    if details:
        # Extract website URL from moreInfo section
        more_info = details.get("sections", {}).get("moreInfo", {}).get("data", {})
        website = more_info.get("Website", "")

        # Extract description from aboutUs section
        about_us = details.get("sections", {}).get("aboutUs", {}).get("data", {})
        description = about_us.get("description", "")

        cleaned.update({
            "website": website,
            "description": description,
            "commonCompanyName": details.get("commonCompanyName"),
            "companyType": more_info.get("Type"),
            "founded": more_info.get("Founded"),
            "companySize": more_info.get("Company Size"),
            "followCount": details.get("followCount"),
            "ambitionBoxURL": details.get("ambitionBoxURL"),
        })

    return cleaned


def scrape_category(
    category_key: str,
    max_pages: int = 999999,
    delay: float = 1.0,
    fetch_details: bool = True,
    output_file: Optional[Path] = None,
) -> tuple[list[dict], dict]:
    """
    Scrape all pages for a company category

    Args:
        category_key: Category key (mnc, startups, fortune_500, etc.)
        max_pages: Maximum pages to scrape (default: unlimited, scrapes all pages)
        delay: Delay between requests (seconds)
        fetch_details: Whether to fetch detailed company info (including website URL)
        output_file: Optional file path to save incrementally after each page

    Returns:
        (companies_list, metadata_dict)
    """
    if category_key not in COMPANY_CATEGORIES:
        log.error(f"[COMPANIES] Unknown category: {category_key}")
        return [], {}

    cat = COMPANY_CATEGORIES[category_key]
    category_id = cat["id"]
    title = cat["title"]
    seo_key = cat["seoKey"]

    log.info(f"[COMPANIES] Scraping category: {title} (ID: {category_id})")

    all_companies = []
    page = 1
    metadata = {}

    while page <= max_pages:
        log.info(f"  Page {page}...")

        data = scrape_companies_page(
            category_id=category_id,
            page_no=page,
            title=title,
            seo_key=seo_key,
        )

        if not data:
            log.warning(f"  No data returned for page {page}, stopping.")
            break

        # Extract companies from response
        companies = data.get("groupDetails", [])
        if not companies:
            log.info(f"  No companies found on page {page}, stopping.")
            break

        # Fetch details for each company if requested
        if fetch_details:
            log.info(f"  Fetching details for {len(companies)} companies...")
            cleaned_companies = []

            for idx, company in enumerate(companies, 1):
                group_id = company.get("groupId")
                company_name = company.get("groupName", "Unknown")

                log.info(f"    [{idx}/{len(companies)}] {company_name} (ID: {group_id})")

                # Fetch detailed company info
                details = fetch_company_details(group_id)

                # Clean and extract important data
                cleaned = clean_company_data(company, details)
                cleaned_companies.append(cleaned)

                # Small delay between detail requests
                time.sleep(0.5)

            all_companies.extend(cleaned_companies)
        else:
            all_companies.extend(companies)

        log.info(f"  Processed {len(companies)} companies (total: {len(all_companies)})")

        # Save metadata from first page
        if page == 1:
            metadata = {
                "category_id": category_id,
                "category_key": category_key,
                "category_title": title,
                "total_groups": data.get("noOfGroups", 0),
                "scraped_at": datetime.now(timezone.utc).isoformat(),
            }

        # Save incrementally after each page if output_file is provided
        if output_file:
            output_data = {
                "metadata": metadata,
                "companies": all_companies,
                "count": len(all_companies),
                "last_page_scraped": page,
            }
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(output_data, f, indent=2, ensure_ascii=False)
            log.info(f"  ✓ Saved {len(all_companies)} companies to {output_file.name}")

        # Check if there are more pages
        # If we got less than expected, it's the last page
        if len(companies) < 20:
            log.info(f"  Last page reached (got {len(companies)} companies)")
            break

        page += 1
        time.sleep(delay)

    log.info(f"[COMPANIES] Category '{category_key}': {len(all_companies)} companies scraped")

    return all_companies, metadata


def scrape_all_categories(
    max_pages_per_category: int = 999999,
    delay: float = 1.0,
    output_dir: str = "data/companies",
    fetch_details: bool = True,
) -> dict:
    """
    Scrape all company categories and save to JSON

    Args:
        max_pages_per_category: Max pages per category (default: unlimited, scrapes all pages)
        delay: Delay between requests
        output_dir: Output directory for JSON files
        fetch_details: Whether to fetch detailed company info (including website URL)

    Returns:
        Summary dict with stats
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    summary = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "categories": {},
        "total_companies": 0,
    }

    for category_key in COMPANY_CATEGORIES:
        log.info(f"\n{'='*60}")
        log.info(f"[CATEGORY] {category_key.upper()}")
        log.info(f"{'='*60}")

        # Define output file path
        output_file = output_path / f"{category_key}_companies.json"

        # Scrape category with incremental saving
        companies, metadata = scrape_category(
            category_key=category_key,
            max_pages=max_pages_per_category,
            delay=delay,
            fetch_details=fetch_details,
            output_file=output_file,  # Save after each page
        )

        log.info(f"[SAVED] {output_file} - Final count: {len(companies)} companies")

        # Update summary
        summary["categories"][category_key] = {
            "count": len(companies),
            "file": str(output_file),
        }
        summary["total_companies"] += len(companies)

        time.sleep(delay * 2)  # Extra delay between categories

    # Save summary
    summary_file = output_path / "summary.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    log.info(f"\n{'='*60}")
    log.info(f"[COMPLETE] Total companies: {summary['total_companies']}")
    log.info(f"[SUMMARY] {summary_file}")
    log.info(f"{'='*60}")

    return summary
