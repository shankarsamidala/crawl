"""
Scrape Naukri education hierarchy (async):
  courseType (ug/pg/ppg)
    └── courses  →  GET /entity/course?courseType={type}
          └── specializations  →  GET /entity/course/{id}/spec?courseType={type}
"""

import asyncio
import json
import ssl
import aiohttp
import truststore

BASE = "https://www.naukri.com/servicegateway-central-services/central-entity-services/v0/entity"

HEADERS = {
    "appid": "105",
    "systemid": "ENTITY",
    "content-type": "application/json",
    "accept": "application/json, text/javascript, */*; q=0.01",
    "x-requested-with": "XMLHttpRequest",
    "user-agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Mobile Safari/537.36",
    "referer": "https://www.naukri.com/",
}

COURSE_TYPES = ["ug", "pg", "ppg"]
CONCURRENCY = 10  # parallel spec requests per course type
OUTPUT_FILE = "courses.json"


async def get(session: aiohttp.ClientSession, url: str) -> list | dict | None:
    try:
        async with session.get(url, headers=HEADERS, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 200:
                return await resp.json(content_type=None)
            print(f"  ✗ {resp.status} — {url}")
            return None
    except Exception as e:
        print(f"  ✗ Error: {e} — {url}")
        return None


async def fetch_specs(session: aiohttp.ClientSession, course: dict, course_type: str, sem: asyncio.Semaphore) -> dict:
    cid = course["id"]
    label = course["label"]
    async with sem:
        specs = await get(session, f"{BASE}/course/{cid}/spec?courseType={course_type}")
    specs = specs or []
    print(f"  [{cid}] {label} → {len(specs)} specializations")
    return {
        "id": cid,
        "label": label,
        "category": course.get("category"),
        "specializations": specs,
    }


async def fetch_course_type(session: aiohttp.ClientSession, course_type: str) -> list:
    print(f"\n{'='*50}")
    print(f"CourseType: {course_type.upper()}")
    print(f"{'='*50}")

    courses = await get(session, f"{BASE}/course?courseType={course_type}")
    if not courses:
        print(f"  No courses found for {course_type}")
        return []

    print(f"  Found {len(courses)} courses — fetching specs in parallel...")
    sem = asyncio.Semaphore(CONCURRENCY)
    tasks = [fetch_specs(session, c, course_type, sem) for c in courses]
    return await asyncio.gather(*tasks)


async def main():
    ssl_ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    connector = aiohttp.TCPConnector(ssl=ssl_ctx)
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [fetch_course_type(session, ct) for ct in COURSE_TYPES]
        results = await asyncio.gather(*tasks)

    result = dict(zip(COURSE_TYPES, results))

    with open(OUTPUT_FILE, "w") as f:
        json.dump(result, f, indent=2)

    total_courses = sum(len(v) for v in result.values())
    total_specs = sum(len(c["specializations"]) for v in result.values() for c in v)
    print(f"\nDone. {total_courses} courses, {total_specs} specializations → {OUTPUT_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
