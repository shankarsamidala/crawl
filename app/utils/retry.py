"""
Retry logic with exponential backoff
"""

import asyncio
import logging
from typing import Callable, TypeVar, Any, Optional
from functools import wraps
from app.models.exceptions import RateLimitError, ScraperNetworkError
from app.core.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T")


class RetryConfig:
    """Configuration for retry behavior"""
    
    def __init__(
        self,
        max_retries: int = settings.MAX_RETRIES,
        base_delay: float = settings.RETRY_DELAY_BASE,
        max_delay: float = 120.0,
        exponential_base: float = 2.0,
        jitter: bool = True,
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
    
    def get_delay(self, attempt: int) -> float:
        """
        Calculate delay for the given attempt number.
        
        Args:
            attempt: Retry attempt number (0-indexed)
        
        Returns:
            Delay in seconds
        """
        delay = self.base_delay * (self.exponential_base ** attempt)
        delay = min(delay, self.max_delay)
        
        if self.jitter:
            import random
            delay = delay * (0.5 + random.random())
        
        return delay


def async_retry(
    max_retries: int = settings.MAX_RETRIES,
    base_delay: float = settings.RETRY_DELAY_BASE,
    retryable_exceptions: tuple = (RateLimitError, ScraperNetworkError),
):
    """
    Decorator for async functions with exponential backoff retry.
    
    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay between retries
        retryable_exceptions: Tuple of exception types to retry on
    
    Example:
        @async_retry(max_retries=3)
        async def fetch_data(url):
            return await client.get(url)
    """
    config = RetryConfig(max_retries=max_retries, base_delay=base_delay)
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            last_exception: Optional[Exception] = None
            
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except retryable_exceptions as e:
                    last_exception = e
                    
                    if attempt < max_retries:
                        delay = config.get_delay(attempt)
                        logger.warning(
                            f"Attempt {attempt + 1}/{max_retries + 1} failed: {e.message}. "
                            f"Retrying in {delay:.1f}s..."
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(
                            f"All {max_retries + 1} attempts failed: {e.message}"
                        )
                        raise
            
            # This should never be reached, but just in case
            if last_exception:
                raise last_exception
        
        return wrapper
    
    return decorator
