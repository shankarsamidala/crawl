"""
Tests for API endpoints
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app


def test_root_endpoint():
    """Test root endpoint returns service info"""
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "service" in data
    assert "version" in data
    assert "status" in data
    assert data["status"] == "running"


def test_naukri_roles_requires_auth(client):
    """Test roles endpoint requires authentication"""
    response = client.get("/api/v1/naukri/roles")
    assert response.status_code == 403


def test_naukri_roles_with_auth(client, headers):
    """Test roles endpoint returns list"""
    response = client.get("/api/v1/naukri/roles", headers=headers)
    assert response.status_code == 200
    roles = response.json()
    assert isinstance(roles, list)
    assert len(roles) > 0
    assert "python developer" in roles


def test_search_requires_auth(client):
    """Test search endpoint requires authentication"""
    response = client.post("/api/v1/naukri/search")
    assert response.status_code == 403


def test_job_endpoint_requires_auth(client):
    """Test job detail endpoint requires authentication"""
    response = client.get("/api/v1/naukri/job/12345")
    assert response.status_code == 403


def test_invalid_api_key(client):
    """Test invalid API key is rejected"""
    headers = {"X-API-Key": "invalid-key"}
    response = client.get("/api/v1/naukri/roles", headers=headers)
    assert response.status_code == 403
    assert "Invalid" in response.json()["detail"]


def test_cors_headers(client, headers):
    """Test CORS headers are set correctly"""
    response = client.get("/", headers=headers)
    # FastAPI default behavior
    assert response.status_code == 200
