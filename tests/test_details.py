"""Загрузка деталей матча: bronze + состояния очереди. Без сети и БД."""

from typing import Any

from collector.client import OpenDotaError
from collector.config import CollectorSettings
from collector.details import FetchResult, MatchDetailsFetcher


class FakeClient:
    def __init__(self, responses: dict[int, Any]) -> None:
        self._responses = responses
        self.calls: list[str] = []

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self.calls.append(path)
        match_id = int(path.rstrip("/").split("/")[-1])
        response = self._responses[match_id]
        if isinstance(response, Exception):
            raise response
        return response


class FakeState:
    def __init__(self, pending: list[int]) -> None:
        self._pending = pending
        self.claimed_limits: list[int] = []
        self.loaded: list[int] = []
        self.retries: list[dict[str, Any]] = []

    def claim_pending(self, limit: int) -> list[int]:
        self.claimed_limits.append(limit)
        return self._pending[:limit]

    def mark_loaded(self, match_id: int) -> None:
        self.loaded.append(match_id)

    def mark_retry(
        self,
        match_id: int,
        error: str,
        delay_seconds: int = 300,
        max_attempts: int = 5,
    ) -> None:
        if not isinstance(error, str):
            raise TypeError(
                f"mark_retry ожидает ошибку строкой, получено {type(error).__name__}: "
                "psycopg не умеет адаптировать исключения в text-параметр"
            )
        self.retries.append(
            {
                "match_id": match_id,
                "error": error,
                "delay_seconds": delay_seconds,
                "max_attempts": max_attempts,
            }
        )


class FakeStorage:
    def __init__(self) -> None:
        self.written: list[dict[str, Any]] = []

    def build_key(self, prefix: str, ingested_at, name: str) -> str:
        return f"opendota/{prefix}/dt=2026-12-14/hour=12/{name}.json.gz"

    def put_json_gzip(self, key: str, payload: Any) -> str:
        self.written.append({"key": key, "payload": payload})
        return key


def settings() -> CollectorSettings:
    return CollectorSettings(
        _env_file=None,
        match_retry_delay_seconds=120,
        match_max_attempts=4,
    )


def match_payload(match_id: int, duration: int = 1800, players: int = 10) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "duration": duration,
        "radiant_win": True,
        "players": [{"player_slot": slot} for slot in range(players)],
    }


def make_fetcher(
    responses: dict[int, Any],
    pending: list[int],
) -> tuple[MatchDetailsFetcher, FakeClient, FakeState, FakeStorage]:
    client = FakeClient(responses)
    state = FakeState(pending)
    storage = FakeStorage()
    fetcher = MatchDetailsFetcher(client, state, storage, settings())
    return fetcher, client, state, storage


def test_ready_match_is_saved_and_marked_loaded() -> None:
    fetcher, _, state, storage = make_fetcher({101: match_payload(101)}, [101])

    result = fetcher.fetch_pending(limit=5)

    assert isinstance(result, FetchResult)
    assert result.loaded == 1
    assert result.deferred == 0
    assert state.loaded == [101]
    assert state.retries == []
    assert len(storage.written) == 1
    assert storage.written[0]["key"].endswith("/101.json.gz")
    assert storage.written[0]["payload"]["match_id"] == 101


def test_unparsed_match_is_saved_but_deferred() -> None:
    payload = match_payload(102, duration=0)
    fetcher, _, state, storage = make_fetcher({102: payload}, [102])

    result = fetcher.fetch_pending(limit=5)

    assert result.deferred == 1
    assert result.loaded == 0
    assert state.loaded == []
    assert len(storage.written) == 1, "сырьё сохраняем всегда — это улика"
    assert state.retries[0]["match_id"] == 102
    assert state.retries[0]["delay_seconds"] == 120
    assert state.retries[0]["max_attempts"] == 4


def test_incomplete_lineup_is_deferred() -> None:
    payload = match_payload(103, players=4)
    fetcher, _, state, _ = make_fetcher({103: payload}, [103])

    result = fetcher.fetch_pending(limit=5)

    assert result.deferred == 1
    assert state.loaded == []
    assert "player" in state.retries[0]["error"].lower()


def test_payload_without_players_is_deferred_not_crash() -> None:
    payload: dict[str, Any] = {
        "match_id": 107,
        "duration": 1800,
        "radiant_win": True,
        "players": None,
    }
    fetcher, _, state, storage = make_fetcher({107: payload}, [107])

    result = fetcher.fetch_pending(limit=5)

    assert result.deferred == 1
    assert result.failed == 0
    assert len(storage.written) == 1
    assert state.loaded == []


def test_not_found_is_deferred_without_failure() -> None:
    from collector.client import OpenDotaNotFound

    fetcher, _, state, storage = make_fetcher({104: OpenDotaNotFound("Not Found")}, [104])

    result = fetcher.fetch_pending(limit=5)

    assert result.deferred == 1
    assert result.failed == 0
    assert storage.written == []
    assert state.retries[0]["match_id"] == 104


def test_api_error_is_counted_as_failed() -> None:
    fetcher, _, state, storage = make_fetcher({105: OpenDotaError("HTTP 502")}, [105])

    result = fetcher.fetch_pending(limit=5)

    assert result.failed == 1
    assert result.deferred == 0
    assert storage.written == []
    assert state.retries[0]["match_id"] == 105


def test_empty_queue_does_not_call_api() -> None:
    fetcher, client, state, _ = make_fetcher({}, [])

    result = fetcher.fetch_pending(limit=5)

    assert result == FetchResult(processed=0, loaded=0, deferred=0, failed=0)
    assert client.calls == []
    assert state.claimed_limits == [5]


def test_limit_is_passed_to_queue() -> None:
    fetcher, client, state, _ = make_fetcher({106: match_payload(106)}, [106])

    fetcher.fetch_pending(limit=3)

    assert state.claimed_limits == [3]
    assert client.calls == ["matches/106"]
