"""Интеграционные тесты состояния коллектора: нужен живой Postgres из docker-compose."""

import uuid

import pytest

from collector.config import CollectorSettings
from collector.state import CollectorState


@pytest.fixture
def state() -> CollectorState:
    settings = CollectorSettings()
    collector = CollectorState(settings)
    collector.migrate()
    yield collector
    collector.close()


def unique_cursor_name() -> str:
    return f"test_cursor_{uuid.uuid4().hex}"


def test_migrate_can_be_called_repeatedly(state: CollectorState) -> None:
    state.migrate()
    state.migrate()


def test_missing_cursor_returns_none(state: CollectorState) -> None:
    assert state.get_cursor(unique_cursor_name()) is None


def test_cursor_roundtrip(state: CollectorState) -> None:
    name = unique_cursor_name()

    state.set_cursor(name, 9138209959)

    assert state.get_cursor(name) == 9138209959


def test_set_cursor_overwrites_previous_value(state: CollectorState) -> None:
    name = unique_cursor_name()

    state.set_cursor(name, 9138209959)
    state.set_cursor(name, 9138000000)

    assert state.get_cursor(name) == 9138000000
