"""
Async HTTP client utilities
"""

import httpx
import logging
from typing import Optional, Any, Dict
from app.core.config import settings
from app.models.exceptions import (
    ScraperNetworkError,
    RateLimitError,
    NotFoundError,
    ScraperException,
)

logger = logging.getLogger(__name__)


class AsyncHTTPClient:
    """
    Async HTTP client with error handling and retry support.
    """
    
    def __init__(
        self,
        timeout: int = settings.REQUEST_TIMEOUT,
        max_retries: int = settings.MAX_RETRIES,
        base_url: Optional[str] = None,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.base_url = base_url
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create async client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                base_url=self.base_url
            )
        return self._client
    
    async def close(self) -> None:
        """Close the client connection."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def get(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Async GET request with error handling.
        
        Args:
            url: Request URL
            headers: Optional headers dict
            **kwargs: Additional arguments for httpx
        
        Returns:
            Response JSON or text
        
        Raises:
            RateLimitError: On 406/429 status codes
            NotFoundError: On 404 status code
            ScraperNetworkError: On connection/timeout errors
            ScraperException: On other HTTP errors
        """
        client = await self._get_client()
        
        try:
            response = await client.get(url, headers=headers, **kwargs)
            response.raise_for_status()
            
            # Try JSON first, fall back to text
            try:
                return response.json()
            except ValueError:
                return {"text": response.text, "status_code": response.status_code}
        
        except httpx.HTTPStatusError as e:
            self._handle_http_error(e, url)
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            raise ScraperNetworkError(f"Connection error: {str(e)}")
        except Exception as e:
            raise ScraperException(f"Unexpected error: {str(e)}")
    
    async def post(
        self,
        url: str,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Async POST request with error handling.
        
        Args:
            url: Request URL
            json: JSON payload
            headers: Optional headers dict
            **kwargs: Additional arguments for httpx
        
        Returns:
            Response JSON or text
        
        Raises:
            RateLimitError: On 406/429 status codes
            NotFoundError: On 404 status code
            ScraperNetworkError: On connection/timeout errors
            ScraperException: On other HTTP errors
        """
        client = await self._get_client()
        
        try:
            response = await client.post(url, json=json, headers=headers, **kwargs)
            response.raise_for_status()
            
            # Try JSON first, fall back to text
            try:
                return response.json()
            except ValueError:
                return {"text": response.text, "status_code": response.status_code}
        
        except httpx.HTTPStatusError as e:
            self._handle_http_error(e, url)
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            raise ScraperNetworkError(f"Connection error: {str(e)}")
        except Exception as e:
            raise ScraperException(f"Unexpected error: {str(e)}")
    
    @staticmethod
    def _handle_http_error(error: httpx.HTTPStatusError, url: str) -> None:
        """
        Handle HTTP errors with appropriate exceptions.
        
        Args:
            error: The HTTPStatusError
            url: Request URL
        
        Raises:
            Appropriate exception based on status code
        """
        status = error.response.status_code
        
        if status in (406, 429):
            raise RateLimitError(f"Rate limited: {status}")
        elif status == 404:
            raise NotFoundError(f"Not found: {url}")
        elif status >= 500:
            raise ScraperNetworkError(f"Server error {status}")
        elif status >= 400:
            raise ScraperException(f"HTTP error {status}: {error.response.text[:200]}")
        else:
            raise ScraperException(f"HTTP error {status}")


# Global client instance
_client: Optional[AsyncHTTPClient] = None


async def get_http_client() -> AsyncHTTPClient:
    """Get global HTTP client instance."""
    global _client
    if _client is None:
        _client = AsyncHTTPClient()
    return _client


async def close_http_client() -> None:
    """Close global HTTP client."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
