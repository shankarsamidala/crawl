"""
Pytest configuration and fixtures
"""

import pytest
import asyncio
from httpx import AsyncClient
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def test_api_key():
    """Get test API key"""
    return settings.API_KEY


@pytest.fixture
def client():
    """Get test client"""
    return TestClient(app)


@pytest.fixture
async def async_client():
    """Get async test client"""
    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client


@pytest.fixture
def headers(test_api_key):
    """Get headers with API key for testing"""
    return {"X-API-Key": test_api_key}
