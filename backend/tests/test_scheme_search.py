"""Tests for multi-level scheme search, aliases, typo tolerance, relevance ranking, and cursors."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.cli.research_catalogue import seed_research_catalogue
from app.core.config import Settings
from app.db.session import create_engine_for_url, get_db_session
from app.main import create_app


def _make_research_client(tmp_path: Path):
    db_path = tmp_path / "search_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.attributes["database_url"] = db_url
    command.upgrade(alembic_cfg, "head")

    research_dir = Path(__file__).resolve().parents[2] / "knowledge-base" / "research-pilot"
    seed_research_catalogue(db_url, research_dir)

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        research_mode=True,
        eligibility_api_enabled=False,
        scheme_search_cursor_secret="search-test-secret-at-least-32-bytes-long",
    )
    app = create_app(settings)
    engine = create_engine_for_url(db_url)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    return app, engine


def test_multilevel_search_aliases_typos_and_ranking(tmp_path: Path) -> None:
    app, engine = _make_research_client(tmp_path)
    try:
        with TestClient(app) as client:
            # 1. Empty query returns all 4 unverified research schemes
            empty = client.post("/api/v1/schemes/search", json={"language": "en", "limit": 10})
            assert empty.status_code == 200
            assert len(empty.json()["items"]) == 4

            # 2. Exact scheme name / ID
            exact = client.post("/api/v1/schemes/search", json={"query": "SCH-IN-PMUY-0001"})
            assert exact.status_code == 200
            assert [i["scheme_id"] for i in exact.json()["items"]] == ["SCH-IN-PMUY-0001"]

            # 3. Reviewed alias queries (must not match unrelated "Corporation" for "ration")
            for q, expected_id in (
                ("gas connection", "SCH-IN-PMUY-0001"),
                ("free bus travel", "SCH-KA-SHAKTI-0001"),
                ("ration", "SCH-KA-ANNA-BHAGYA-0001"),
                ("health insurance", "SCH-IN-ABPMJAY-0001"),
            ):
                res = client.post("/api/v1/schemes/search", json={"query": q})
                assert res.status_code == 200
                ids = [i["scheme_id"] for i in res.json()["items"]]
                assert ids and ids[0] == expected_id, f"query={q!r} returned {ids}"
                if q == "ration":
                    assert "SCH-KA-SHAKTI-0001" not in ids

            # 4. Partial/multiword & typo tolerance
            multi = client.post("/api/v1/schemes/search", json={"query": "clean cooking fuel"})
            assert multi.status_code == 200
            assert multi.json()["items"][0]["scheme_id"] == "SCH-IN-PMUY-0001"

            typo = client.post("/api/v1/schemes/search", json={"query": "ujjwla"})
            assert typo.status_code == 200
            assert [i["scheme_id"] for i in typo.json()["items"]] == ["SCH-IN-PMUY-0001"]

            # 5. Category + jurisdiction filters + invalid cursor
            cat = client.post("/api/v1/schemes/search", json={"categories": ["health"]})
            assert cat.status_code == 200
            assert [i["scheme_id"] for i in cat.json()["items"]] == ["SCH-IN-ABPMJAY-0001"]

            bad_cursor = client.post("/api/v1/schemes/search", json={"cursor": "invalid-cursor"})
            assert bad_cursor.status_code == 400
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
