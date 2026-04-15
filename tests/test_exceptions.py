"""
Tests for custom exceptions
"""

import pytest
from app.models.exceptions import (
    ScraperException,
    RateLimitError,
    NotFoundError,
    JobNotFoundError,
    ScraperNetworkError,
    ValidationError,
    IngestError,
)


def test_scraper_exception_creation():
    """Test base exception creation"""
    exc = ScraperException("Test error", "TEST_CODE")
    assert exc.message == "Test error"
    assert exc.code == "TEST_CODE"
    assert str(exc) == "Test error"


def test_rate_limit_error():
    """Test rate limit error"""
    exc = RateLimitError("Too many requests")
    assert exc.code == "RATE_LIMIT"
    assert "rate" in exc.message.lower() or "too many" in exc.message.lower()


def test_job_not_found_error():
    """Test job not found error"""
    job_id = "12345"
    exc = JobNotFoundError(job_id)
    assert exc.job_id == job_id
    assert "12345" in exc.message


def test_network_error():
    """Test network error"""
    exc = ScraperNetworkError("Connection timeout")
    assert exc.code == "NETWORK_ERROR"
    assert "Connection" in exc.message


def test_validation_error():
    """Test validation error"""
    exc = ValidationError("Invalid data format")
    assert exc.code == "VALIDATION_ERROR"


def test_ingest_error():
    """Test ingest error"""
    exc = IngestError("Failed to ingest jobs", status_code=500)
    assert exc.status_code == 500
    assert exc.code == "INGEST_ERROR"
