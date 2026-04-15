"""
Custom exception hierarchy for the scraper application
"""


class ScraperException(Exception):
    """Base exception for all scraper errors"""
    
    def __init__(self, message: str, code: str = "SCRAPER_ERROR"):
        self.message = message
        self.code = code
        super().__init__(self.message)


class ScraperNetworkError(ScraperException):
    """Network-related errors (connection, timeout)"""
    
    def __init__(self, message: str, code: str = "NETWORK_ERROR"):
        super().__init__(message, code)


class RateLimitError(ScraperException):
    """API rate limit exceeded (406, 429)"""
    
    def __init__(self, message: str = "Rate limited by API", code: str = "RATE_LIMIT"):
        super().__init__(message, code)


class NotFoundError(ScraperException):
    """Resource not found (404)"""
    
    def __init__(self, message: str, code: str = "NOT_FOUND"):
        super().__init__(message, code)


class JobNotFoundError(NotFoundError):
    """Specific job not found"""
    
    def __init__(self, job_id: str):
        super().__init__(f"Job {job_id} not found", code="JOB_NOT_FOUND")
        self.job_id = job_id


class ValidationError(ScraperException):
    """Data validation error"""
    
    def __init__(self, message: str, code: str = "VALIDATION_ERROR"):
        super().__init__(message, code)


class IngestError(ScraperException):
    """Error posting to ingest API"""
    
    def __init__(self, message: str, status_code: int = 0, code: str = "INGEST_ERROR"):
        super().__init__(message, code)
        self.status_code = status_code


class ConfigError(ScraperException):
    """Configuration error"""
    
    def __init__(self, message: str, code: str = "CONFIG_ERROR"):
        super().__init__(message, code)
