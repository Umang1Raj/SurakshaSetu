from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_client() -> TestClient:
    return TestClient(
        create_app(
            Settings(
                app_name="Test Backend",
                service_name="surakshasetu-backend",
                app_version="0.1.0",
                environment="test",
            )
        )
    )


def test_application_starts_and_exposes_openapi() -> None:
    with make_client() as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Test Backend"


def test_health_endpoint_returns_expected_json() -> None:
    with make_client() as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "surakshasetu-backend",
        "version": "0.1.0",
    }
    assert response.headers["x-request-id"]


def test_invalid_route_returns_structured_not_found() -> None:
    with make_client() as client:
        response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["message"] == "The requested resource was not found."
    assert response.json()["error"]["request_id"]


def test_health_allows_configured_frontend_origin() -> None:
    with make_client() as client:
        response = client.get(
            "/api/v1/health",
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in response.headers


def test_health_preflight_allows_get_from_configured_frontend_origin() -> None:
    with make_client() as client:
        response = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "accept",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "GET" in response.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in response.headers


def test_unapproved_origin_is_not_granted_cors_access() -> None:
    with make_client() as client:
        response = client.get(
            "/api/v1/health",
            headers={"Origin": "https://unapproved.example"},
        )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
