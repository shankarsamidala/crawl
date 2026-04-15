"""
Hirist job detail page parser
Fetches and parses job detail pages from www.hirist.tech
Extracts: responsibilities, skills breakdown, role summary, work environment
"""

import json
import logging
import re
from typing import Optional

import requests
from bs4 import BeautifulSoup

log = logging.getLogger("hirist-detail-parser")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def extract_json_ld(soup: BeautifulSoup) -> Optional[dict]:
    """Extract JSON-LD structured data from page"""
    scripts = soup.find_all("script", {"type": "application/ld+json"})
    for script in scripts:
        try:
            data = json.loads(script.string)
            if data.get("@type") == "JobPosting":
                return data
        except:
            continue
    return None


def parse_responsibilities(description_html: str) -> list[str]:
    """
    Extract responsibilities from job description HTML

    Args:
        description_html: HTML content from JSON-LD description field
    """
    responsibilities = []

    # Parse the description HTML
    soup = BeautifulSoup(description_html, "html.parser")

    # Look for sections with responsibilities keywords
    keywords = [
        "responsibilities", "what you'll do", "what youll do", "you will",
        "key responsibilities", "your role", "essential skills", "desired skill"
    ]

    # Get all text content
    all_text = soup.get_text()

    # Find bullet points (lines starting with -)
    lines = all_text.split('\n')
    for line in lines:
        line = line.strip()
        if line.startswith('-') and len(line) > 20:
            # Remove leading dash and clean up
            resp = line[1:].strip()
            if resp and not resp.startswith('Experience'):
                responsibilities.append(resp)

    # If no bullet points found, look for paragraphs
    if not responsibilities:
        paragraphs = soup.find_all("p")
        for p in paragraphs:
            p_text = p.get_text(strip=True)
            # Skip short paragraphs and headers
            if p_text and len(p_text) > 30 and not p_text.startswith("Job Description"):
                # Check if contains responsibility indicators
                if any(keyword in p_text.lower() for keyword in keywords):
                    continue  # Skip headers
                if p_text.endswith(':'):
                    continue  # Skip headers
                responsibilities.append(p_text)

    # Deduplicate and limit
    return list(dict.fromkeys(responsibilities))[:10]


def parse_skills_breakdown(soup: BeautifulSoup, json_ld: Optional[dict] = None) -> dict:
    """
    Extract skills breakdown into categories
    Returns: {
        "programming_languages": [...],
        "core_technologies": [...],
        "tools_frameworks": [...]
    }
    """
    skills = {
        "programming_languages": [],
        "core_technologies": [],
        "tools_frameworks": []
    }

    # Extract from JSON-LD if available
    if json_ld:
        jd_skills = json_ld.get("skills", [])

        # Handle both list and string formats
        if isinstance(jd_skills, str):
            all_skills = [s.strip() for s in jd_skills.split(",")]
        elif isinstance(jd_skills, list):
            all_skills = jd_skills
        else:
            all_skills = []

        # Categorize skills
        prog_langs = ["c", "c++", "python", "java", "javascript", "go", "rust", "scala", "kotlin", ".net", "c#"]
        tools_frameworks = ["docker", "kubernetes", "jenkins", "git", "ci/cd", "ci-cd", "ansible", "terraform", "spring", "django"]

        for skill in all_skills:
            if not skill:
                continue
            skill_lower = skill.lower()
            if any(lang in skill_lower for lang in prog_langs):
                skills["programming_languages"].append(skill)
            elif any(tool in skill_lower for tool in tools_frameworks):
                skills["tools_frameworks"].append(skill)
            else:
                skills["core_technologies"].append(skill)

    # Also look for skill sections in HTML
    skill_sections = soup.find_all(["div", "section"], class_=re.compile("skill|tech|requirement", re.I))
    for section in skill_sections:
        list_items = section.find_all("li")
        for li in list_items:
            skill_text = li.get_text(strip=True)
            if skill_text and len(skill_text) < 50:  # Skills are usually short
                # Add to core_technologies if not already categorized
                if skill_text not in skills["programming_languages"] and skill_text not in skills["tools_frameworks"]:
                    skills["core_technologies"].append(skill_text)

    return skills


def parse_preferred_skills(soup: BeautifulSoup) -> list[str]:
    """Extract preferred/good-to-have skills"""
    preferred = []

    keywords = ["preferred", "good to have", "nice to have", "desirable", "plus"]
    sections = soup.find_all(["div", "section", "ul"])

    for section in sections:
        text = section.get_text().lower()
        if any(keyword in text for keyword in keywords):
            list_items = section.find_all("li")
            for li in list_items:
                item_text = li.get_text(strip=True)
                if item_text and len(item_text) > 5:
                    preferred.append(item_text)

    return list(dict.fromkeys(preferred))


def parse_work_environment(soup: BeautifulSoup) -> dict:
    """Extract work environment details"""
    env = {
        "work_mode": None,
        "team_size": None,
        "location": None
    }

    # Look for work mode indicators
    text_content = soup.get_text().lower()
    if "remote" in text_content or "work from home" in text_content:
        env["work_mode"] = "Remote"
    elif "hybrid" in text_content:
        env["work_mode"] = "Hybrid"
    elif "on-site" in text_content or "onsite" in text_content or "office" in text_content:
        env["work_mode"] = "On-site"

    return env


def fetch_job_detail_page(job_detail_url: str) -> Optional[str]:
    """Fetch HTML content of job detail page"""
    try:
        resp = requests.get(job_detail_url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            return resp.text
        log.warning(f"[DETAIL] {resp.status_code} for {job_detail_url}")
        return None
    except Exception as e:
        log.error(f"[DETAIL] Error fetching {job_detail_url}: {e}")
        return None


def parse_job_detail_page(html: str) -> dict:
    """
    Parse job detail HTML and extract structured information

    Returns:
        {
            "responsibilities": [...],
            "required_skills": {
                "programming_languages": [...],
                "core_technologies": [...],
                "tools_frameworks": [...]
            },
            "preferred_skills": [...],
            "work_environment": {...},
            "role_summary": "...",
            "json_ld": {...}
        }
    """
    soup = BeautifulSoup(html, "html.parser")

    # Extract JSON-LD structured data
    json_ld = extract_json_ld(soup)

    # Extract description HTML from JSON-LD
    description_html = ""
    if json_ld:
        description_html = json_ld.get("description", "")

    # Extract various sections
    responsibilities = parse_responsibilities(description_html) if description_html else []
    required_skills = parse_skills_breakdown(soup, json_ld)
    preferred_skills = parse_preferred_skills(soup)
    work_environment = parse_work_environment(soup)

    # Role summary from JSON-LD (clean text version)
    role_summary = ""
    if description_html:
        summary_soup = BeautifulSoup(description_html, "html.parser")
        role_summary = summary_soup.get_text(strip=True)

    return {
        "responsibilities": responsibilities[:10],  # Limit to top 10
        "required_skills": required_skills,
        "preferred_skills": preferred_skills[:5],  # Limit to top 5
        "work_environment": work_environment,
        "role_summary": role_summary[:1000] if role_summary else "",  # Limit to 1000 chars
        "json_ld": json_ld,
    }


def get_enhanced_job_details(job_detail_url: str) -> Optional[dict]:
    """
    Main function: Fetch and parse job detail page

    Args:
        job_detail_url: Full URL like https://www.hirist.tech/j/...

    Returns:
        Parsed detail dict or None if failed
    """
    if not job_detail_url or not job_detail_url.startswith("https://www.hirist.tech/"):
        log.warning(f"[DETAIL] Invalid URL: {job_detail_url}")
        return None

    html = fetch_job_detail_page(job_detail_url)
    if not html:
        return None

    try:
        details = parse_job_detail_page(html)
        log.info(f"[DETAIL] Parsed {job_detail_url}: {len(details.get('responsibilities', []))} responsibilities")
        return details
    except Exception as e:
        log.error(f"[DETAIL] Parse error for {job_detail_url}: {e}")
        return None
