"""Очередь матчей: дедупликация и отложенные повторы. Нужен живой Postgres."""

import uuid

import psycopg
import pytest

from collector.config import CollectorSettings
from collector.state import CollectorState


@pytest.fixture
def settings() -> CollectorSettings:
    return CollectorSettings()


@pytest.fixture
def state(settings: CollectorSettings) -> CollectorState:
    collector = CollectorState(settings)
    collector.migrate()

    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_collector_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
        autocommit=True,
    ) as conn:
        conn.execute("TRUNCATE collected_matches")

    yield collector
    collector.close()


def fresh_match_id(offset: int = 0) -> int:
    return 9_000_000_000 + (uuid.uuid4().int % 100_000_000) + offset


def test_enqueue_counts_only_new_matches(state: CollectorState) -> None:
    match_ids = [fresh_match_id(), fresh_match_id()]

    assert state.enqueue_matches(match_ids) == 2
    assert state.enqueue_matches(match_ids) == 0


def test_claim_pending_respects_limit(state: CollectorState) -> None:
    match_ids = [fresh_match_id(i) for i in range(3)]
    state.enqueue_matches(match_ids)

    claimed = state.claim_pending(limit=2)

    assert len(claimed) == 2
    assert set(claimed).issubset(set(match_ids))


def test_mark_loaded_removes_match_from_queue(state: CollectorState) -> None:
    match_id = fresh_match_id()
    state.enqueue_matches([match_id])

    state.mark_loaded(match_id)

    assert state.claim_pending(limit=10) == []
    assert state.get_match(match_id)["status"] == "loaded"


def test_mark_retry_postpones_match(state: CollectorState) -> None:
    match_id = fresh_match_id()
    state.enqueue_matches([match_id])

    state.mark_retry(match_id, error="match not parsed yet", delay_seconds=600)

    assert state.claim_pending(limit=10) == []
    row = state.get_match(match_id)
    assert row["status"] == "pending"
    assert row["attempts"] == 1
    assert row["last_error"] == "match not parsed yet"


def test_mark_retry_marks_failed_after_max_attempts(state: CollectorState) -> None:
    match_id = fresh_match_id()
    state.enqueue_matches([match_id])

    for _ in range(3):
        state.mark_retry(match_id, error="boom", delay_seconds=0, max_attempts=3)

    row = state.get_match(match_id)
    assert row["status"] == "failed"
    assert row["attempts"] == 3
    assert state.claim_pending(limit=10) == []


def test_count_by_status(state: CollectorState) -> None:
    pending_id = fresh_match_id(1)
    loaded_id = fresh_match_id(2)
    state.enqueue_matches([pending_id, loaded_id])
    state.mark_loaded(loaded_id)

    counts = state.count_by_status()

    assert counts == {"pending": 1, "loaded": 1}


def test_get_match_returns_none_for_unknown_id(state: CollectorState) -> None:
    assert state.get_match(fresh_match_id()) is None


def test_max_match_id_returns_none_for_empty_queue(state: CollectorState) -> None:
    assert state.max_match_id() is None


def test_max_match_id_returns_largest_known_match_id(state: CollectorState) -> None:
    base = fresh_match_id()
    state.enqueue_matches([base, base + 7, base + 3])

    assert state.max_match_id() == base + 7
