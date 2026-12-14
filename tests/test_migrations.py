"""Раннер миграций: файлы sql/NNN_*.sql применяются по одному разу."""

from pathlib import Path

import psycopg
import pytest

from collector.config import CollectorSettings
from collector.state import CollectorState


@pytest.fixture
def settings() -> CollectorSettings:
    return CollectorSettings()


def migration_files(settings: CollectorSettings) -> list[str]:
    return sorted(p.name for p in Path(settings.sql_dir).glob("*.sql"))


@pytest.fixture
def empty_db(settings: CollectorSettings) -> None:
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_collector_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
        autocommit=True,
    ) as conn:
        conn.execute(
            "DROP TABLE IF EXISTS collected_matches, collector_state, schema_migrations CASCADE"
        )


def table_exists(settings: CollectorSettings, name: str) -> bool:
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_collector_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
    ) as conn:
        row = conn.execute("SELECT to_regclass(%s)", (name,)).fetchone()
    return row[0] is not None


def test_migration_files_are_numbered(settings: CollectorSettings) -> None:
    files = migration_files(settings)

    assert len(files) >= 2
    assert "001_collector_state.sql" in files
    assert "002_collected_matches.sql" in files
    for name in files:
        assert name[:3].isdigit(), f"{name}: имя должно начинаться с трёх цифр"
        assert name.endswith(".sql")


def test_migrate_applies_all_pending_files(settings: CollectorSettings, empty_db) -> None:
    state = CollectorState(settings)
    try:
        applied = state.migrate()
    finally:
        state.close()

    assert applied == migration_files(settings)
    assert table_exists(settings, "collector_state")
    assert table_exists(settings, "collected_matches")
    assert table_exists(settings, "schema_migrations")


def test_migrate_is_idempotent(settings: CollectorSettings, empty_db) -> None:
    state = CollectorState(settings)
    try:
        state.migrate()
        second_run = state.migrate()
    finally:
        state.close()

    assert second_run == []


def test_migrate_records_versions(settings: CollectorSettings, empty_db) -> None:
    state = CollectorState(settings)
    try:
        state.migrate()
    finally:
        state.close()

    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_collector_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
    ) as conn:
        rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()

    assert [row[0] for row in rows] == migration_files(settings)
