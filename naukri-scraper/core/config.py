"""
Naukri API configuration
"""

RSA_PUB_KEY = "MFwwDQYJKoZIhvcNAQEBBQADSwAwSAJBALrlQ+djR0RjJwBF1xuisHmdFv334MImK6LgzJhmLhN7B5yuEyaKoasgXQk3+OQglsOaBxEJ0j5PcTL3nbOvt80CAwEAAQ=="

BASE_HEADERS = {
    "appid": "135",
    "systemid": "135",
    "clientid": "m0b5",
    "gid": "LOCATION,INDUSTRY,EDUCATION,FAREA_ROLE",
    "content-type": "application/json",
    "accept": "application/json",
    "user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15",
    "referer": "https://www.naukri.com/",
}

CITY_TYPE_GIDS = [17, 97, 139, 183, 9508, 9509]
WFH_MAP = {"0": "Office", "2": "Remote", "3": "Hybrid"}

RESULTS_PER_PAGE = 20
REQUEST_DELAY = 1.0  # seconds between requests (lower = faster but more 406 risk)
SEARCH_WORKERS = 3   # concurrent keyword searches
DETAIL_WORKERS = 5   # concurrent job detail fetches

INGEST_URL = "https://reach.beta.reinit.in/api/v1/jobs/ingest"

ALL_ROLES = [
    "react js developer", "node js developer", "full stack developer",
    "python developer", "java developer", "angular developer",
    "dotnet developer", "devops engineer",
    "data scientist", "data engineer", "machine learning engineer",
    "data analyst", "ai engineer",
    "cloud engineer", "aws developer", "site reliability engineer",
    "qa engineer", "automation tester", "sdet",
    "android developer", "ios developer", "flutter developer",
    "react native developer",
    "product manager", "business analyst", "ui ux designer",
    "cybersecurity analyst", "salesforce developer", "sap consultant",
    "blockchain developer",
]
