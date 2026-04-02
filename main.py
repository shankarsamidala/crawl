"""
Job Scraper API - Naukri + Hirist
"""

import logging
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.jobs import router as jobs_router
from hirist.routes_v2 import router as hirist_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-5s | %(message)s",
    datefmt="%H:%M:%S",
)

app = FastAPI(
    title="Job Scraper API",
    description="Naukri (v3 search + v4 detail) & Hirist scraper API",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Naukri routes
app.include_router(jobs_router, prefix="/api/naukri", tags=["Naukri"])

# Hirist routes
app.include_router(hirist_router, prefix="/api/hirist", tags=["Hirist"])


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8004, reload=True)
