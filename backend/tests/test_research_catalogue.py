"""Tests for isolated research-pilot catalogue seeding, idempotency, search/detail API, and research_mode."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.cli.research_catalogue import seed_research_catalogue
from app.core.config import Settings, get_settings
from app.db.session import create_engine_for_url, get_db_session
from app.main import create_app


def test_research_catalogue_seed_idempotency_and_api(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "surakshasetu_researched.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.attributes["database_url"] = db_url
    command.upgrade(alembic_cfg, "head")

    research_dir = Path(__file__).resolve().parents[2] / "knowledge-base" / "research-pilot"
    first = seed_research_catalogue(db_url, research_dir)
    assert first["inserted"] == 10  # 6 sources + 4 schemes
    assert first["skipped"] == 0
    assert first["rejected"] == 0

    second = seed_research_catalogue(db_url, research_dir)
    assert second["inserted"] == 0
    assert second["skipped"] == 10
    assert second["rejected"] == 0

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        research_mode=True,
        eligibility_api_enabled=False,
        scheme_search_cursor_secret="research-test-secret-at-least-32-bytes-long",
    )
    app = create_app(settings)
    engine = create_engine_for_url(db_url)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app) as client:
            health = client.get("/api/v1/health/mode")
            assert health.status_code == 200
            assert health.json()["research_mode"] is True

            search = client.post("/api/v1/schemes/search", json={"query": "", "limit": 10})
            assert search.status_code == 200
            items = search.json()["items"]
            assert len(items) == 4
            assert all(item["verification_status"] == "unverified" for item in items)

            ka_search = client.post(
                "/api/v1/schemes/search",
                json={"query": "", "jurisdiction": {"level": "state", "name": "Karnataka"}, "limit": 10},
            )
            assert ka_search.status_code == 200
            assert {i["scheme_id"] for i in ka_search.json()["items"]} == {
                "SCH-KA-ANNA-BHAGYA-0001",
                "SCH-KA-SHAKTI-0001",
            }

            detail = client.get("/api/v1/schemes/SCH-IN-PMUY-0001")
            assert detail.status_code == 200
            assert detail.json()["verification_status"] == "unverified"

            elig = client.post("/api/v1/schemes/SCH-IN-PMUY-0001/eligibility/evaluate", json={"vertical": "blc", "facts": {}})
            assert elig.status_code == 503
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        get_settings.cache_clear()
