"""
Shared dependencies for FastAPI endpoints
"""

import httpx
from typing import AsyncGenerator
from app.utils.http import get_http_client


async def get_http_client_dep() -> AsyncGenerator[httpx.AsyncClient, None]:
    """
    Dependency to get async HTTP client for endpoints.
    Ensures proper cleanup on request completion.
    """
    client = await get_http_client()
    try:
        yield client.client or httpx.AsyncClient()
    finally:
        # Client is managed globally, so we don't close it here
        pass
