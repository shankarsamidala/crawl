"""
Middleware for request tracking and correlation
"""

import uuid
import logging
from contextvars import ContextVar
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

# Context variable for request ID
request_id_var: ContextVar[str] = ContextVar("request_id", default="")
logger = logging.getLogger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Add request ID to each request for correlation tracking across logs.
    """
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """
        Add request ID to context and response headers.
        """
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request_id_var.set(request_id)
        
        # Store in request state for access in handlers
        request.state.request_id = request_id
        
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        
        return response


def get_request_id() -> str:
    """Get current request ID from context."""
    return request_id_var.get()
