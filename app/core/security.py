"""
Security and authentication utilities
"""

from fastapi import HTTPException, Header, status
from app.core.config import settings


async def verify_api_key(x_api_key: str = Header(...)) -> str:
    """
    Verify API key from request header.
    
    Raises:
        HTTPException: If API key is invalid or missing
    """
    if x_api_key != settings.API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing API key"
        )
    return x_api_key
