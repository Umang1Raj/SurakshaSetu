"""Tests for the PMAY-U 2.0 geographic dataset administration CLI."""

from __future__ import annotations

from hashlib import sha256
import json
import pathlib

from alembic import command
from alembic.config import Config
import pytest

from app.cli.geography_admin import MAX_IMPORT_FILE_BYTES, main as cli_main, validate_safe_file_path
from tests.test_geography_pipeline import _write_minimal_xlsx


BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]


def _setup_db(tmp_path: pathlib.Path) -> str:
    db_url = f"sqlite:///{tmp_path / 'cli_geo.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")
    return db_url


def test_cli_validate_import_reimport_compare_rejected_and_lookup(tmp_path: pathlib.Path, capsys) -> None:
    db_url = _setup_db(tmp_path)
    xlsx_path = tmp_path / "stat.xlsx"
    _write_minimal_xlsx(
        xlsx_path,
        ["State", "State Code", "District Code", "District Name", "Town Code", "Town  Name"],
        [
            ["A & N Islands", "35", "640", "South Andaman", "804041", "Port Blair"],
            ["A & N Islands", "35", "", "South Andaman", "", "MissingCodeTown"],
        ],
    )

    # Dry-run validate
    rc = cli_main([
        "--database-url", db_url,
        "--allowed-root", str(tmp_path),
        "validate",
        "--file", str(xlsx_path),
        "--kind", "statutory_towns",
        "--source-id", "SRC-CLI",
        "--source-url", "https://pmay-urban.gov.in/uploads/planning-developments/stat.xlsx",
    ])
    assert rc == 0
    val_out = json.loads(capsys.readouterr().out)
    assert val_out["mode"] == "dry_run"
    assert val_out["would_create_version"] == 1
    assert val_out["summary"]["unresolved_records"] == 1

    # Explicit import
    rc = cli_main([
        "--database-url", db_url,
        "import",
        "--file", str(xlsx_path),
        "--kind", "statutory_towns",
        "--source-id", "SRC-CLI",
        "--source-url", "https://pmay-urban.gov.in/uploads/planning-developments/stat.xlsx",
        "--apply",
    ])
    assert rc == 0
    imp_out = json.loads(capsys.readouterr().out)
    assert imp_out["summary"]["data_version"] == 1

    # Identical re-import is idempotent
    rc = cli_main([
        "--database-url", db_url,
        "import",
        "--file", str(xlsx_path),
        "--kind", "statutory_towns",
        "--source-id", "SRC-CLI",
        "--source-url", "https://pmay-urban.gov.in/uploads/planning-developments/stat.xlsx",
        "--apply",
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["summary"]["skipped_as_idempotent"] is True

    # Changed file creates v2
    _write_minimal_xlsx(
        xlsx_path,
        ["State", "State Code", "District Code", "District Name", "Town Code", "Town  Name"],
        [
            ["A & N Islands", "35", "640", "South Andaman", "804041", "Port Blair"],
            ["Karnataka", "29", "572", "Bengaluru Urban", "803162", "Bengaluru"],
        ],
    )
    rc = cli_main([
        "--database-url", db_url,
        "import",
        "--file", str(xlsx_path),
        "--kind", "statutory_towns",
        "--source-id", "SRC-CLI",
        "--source-url", "https://pmay-urban.gov.in/uploads/planning-developments/stat.xlsx",
        "--apply",
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["summary"]["data_version"] == 2

    # List, inspect, compare, rejected-rows, and lookup
    assert cli_main(["--database-url", db_url, "list-versions"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 1

    assert cli_main(["--database-url", db_url, "inspect-version", "--source-id", "SRC-CLI", "--version", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["data_version"] == 1

    assert cli_main(["--database-url", db_url, "compare-versions", "--source-id", "SRC-CLI", "--v1", "1", "--v2", "2"]) == 0
    cmp_out = json.loads(capsys.readouterr().out)
    assert len(cmp_out["added_keys"]) == 1

    assert cli_main(["--database-url", db_url, "rejected-rows", "--source-id", "SRC-CLI", "--version", "1"]) == 0
    rej_out = json.loads(capsys.readouterr().out)
    assert len(rej_out["unresolved_or_conflicting_records"]) == 1

    assert cli_main(["--database-url", db_url, "lookup", "--source-id", "SRC-CLI", "--version", "2", "--census-code", "803162"]) == 0
    lkp_out = json.loads(capsys.readouterr().out)
    assert lkp_out["outcome"] == "matched"
    assert lkp_out["authoritative_eligibility_decision"] is False


def test_cli_security_sha_mismatch_missing_columns_oversized_and_path_traversal(tmp_path: pathlib.Path) -> None:
    db_url = _setup_db(tmp_path)
    xlsx_path = tmp_path / "bad_cols.xlsx"
    _write_minimal_xlsx(xlsx_path, ["WrongCol"], [["Val"]])

    # Missing columns
    assert cli_main([
        "--database-url", db_url,
        "validate",
        "--file", str(xlsx_path),
        "--kind", "statutory_towns",
        "--source-id", "SRC-BAD",
        "--source-url", "https://example.com/bad.xlsx",
    ]) == 1

    # SHA-256 mismatch
    assert cli_main([
        "--database-url", db_url,
        "validate",
        "--file", str(xlsx_path),
        "--kind", "statutory_towns",
        "--source-id", "SRC-BAD",
        "--source-url", "https://example.com/bad.xlsx",
        "--expected-sha256", "0" * 64,
    ]) == 1

    # Path outside allowed root
    with pytest.raises(ValueError, match="outside allowed root"):
        validate_safe_file_path(str(xlsx_path), allowed_root=tmp_path / "subdir")

    # Oversized file
    with pytest.raises(ValueError, match="maximum allowed size"):
        validate_safe_file_path(str(xlsx_path), max_bytes=10)
    assert MAX_IMPORT_FILE_BYTES == 50 * 1024 * 1024
