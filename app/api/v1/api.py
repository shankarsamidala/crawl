"""
API v1 Router
Aggregates all v1 endpoints
"""

from fastapi import APIRouter

from app.api.v1.endpoints import naukri, hirist, companies

api_router = APIRouter()

api_router.include_router(naukri.router, prefix="/naukri", tags=["Naukri Jobs"])
api_router.include_router(hirist.router, prefix="/hirist", tags=["Hirist Jobs"])
api_router.include_router(companies.router, prefix="/companies", tags=["Naukri Companies"])
