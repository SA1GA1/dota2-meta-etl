"""Скан /publicMatches: пагинация назад по курсору, фильтр, постановка в очередь."""

from typing import Any

from collector.scanner import PublicMatchScanner, ScanResult


class FakeClient:
    def __init__(self, pages: list[list[dict[str, Any]]]) -> None:
        self._pages = pages
        self.calls: list[dict[str, Any]] = []

    def get(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self.calls.append({"path": path, "params": params or {}})
        return self._pages.pop(0)


class FakeState:
    def __init__(self) -> None:
        self.cursors: dict[str, int] = {}
        self.enqueued: list[int] = []

    def get_cursor(self, name: str) -> int | None:
        return self.cursors.get(name)

    def set_cursor(self, name: str, value: int) -> None:
        self.cursors[name] = value

    def enqueue_matches(self, match_ids: list[int]) -> int:
        new_ids = [match_id for match_id in match_ids if match_id not in self.enqueued]
        self.enqueued.extend(new_ids)
        return len(new_ids)

    def max_match_id(self) -> int | None:
        return max(self.enqueued) if self.enqueued else None


def row(
    match_id: int,
    game_mode: int = 22,
    lobby_type: int = 7,
    duration: int = 1800,
) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "game_mode": game_mode,
        "lobby_type": lobby_type,
        "duration": duration,
        "avg_rank_tier": 52,
    }


def test_first_run_sets_cursor_to_oldest_match_id() -> None:
    client = FakeClient([[row(300), row(200), row(100)]])
    state = FakeState()

    result = PublicMatchScanner(client, state).scan(pages=1)

    assert isinstance(result, ScanResult)
    assert result.matches_seen == 3
    assert state.cursors["public_matches_cursor"] == 100
    assert "less_than_match_id" not in client.calls[0]["params"]


def test_next_run_continues_from_cursor() -> None:
    client = FakeClient([[row(300), row(200), row(100)], [row(90), row(80)]])
    state = FakeState()

    scanner = PublicMatchScanner(client, state)
    scanner.scan(pages=1)
    scanner.scan(pages=1)

    assert client.calls[1]["params"]["less_than_match_id"] == 100
    assert state.cursors["public_matches_cursor"] == 80


def test_only_all_draft_ranked_matches_are_enqueued() -> None:
    page = [
        row(500, game_mode=22, lobby_type=7),
        row(400, game_mode=19, lobby_type=12),
        row(300, game_mode=23, lobby_type=7),
        row(200, game_mode=22, lobby_type=5),
        row(100, game_mode=22, lobby_type=0),
    ]
    state = FakeState()

    result = PublicMatchScanner(FakeClient([page]), state).scan(pages=1)

    assert state.enqueued == [500, 200]
    assert result.matches_enqueued == 2
    assert result.matches_seen == 5


def test_cursor_advances_even_when_nothing_matched() -> None:
    page = [row(500, game_mode=19, lobby_type=12), row(400, game_mode=19, lobby_type=12)]
    state = FakeState()

    PublicMatchScanner(FakeClient([page]), state).scan(pages=1)

    assert state.enqueued == []
    assert state.cursors["public_matches_cursor"] == 400


def test_scan_stops_on_empty_page() -> None:
    client = FakeClient([[row(300), row(200)], []])
    state = FakeState()

    result = PublicMatchScanner(client, state).scan(pages=5)

    assert result.pages_scanned == 2
    assert len(client.calls) == 2


def test_scan_respects_page_budget() -> None:
    pages = [[row(1000 - i * 10), row(990 - i * 10)] for i in range(10)]
    client = FakeClient(pages)
    state = FakeState()

    result = PublicMatchScanner(client, state).scan(pages=3)

    assert len(client.calls) == 3
    assert result.pages_scanned == 3


def test_scan_stops_when_cursor_does_not_advance() -> None:
    client = FakeClient([[row(100), row(100)]])
    state = FakeState()
    state.set_cursor("public_matches_cursor", 100)

    result = PublicMatchScanner(client, state).scan(pages=5)

    assert result.pages_scanned == 1
    assert state.cursors["public_matches_cursor"] == 100


def test_page_size_is_sent_to_api() -> None:
    client = FakeClient([[row(300)]])
    state = FakeState()

    PublicMatchScanner(client, state, page_size=50).scan(pages=1)

    assert client.calls[0]["path"].lstrip("/") == "publicMatches"
    assert client.calls[0]["params"]["limit"] == 50


def test_duplicate_matches_are_counted_from_state() -> None:
    client = FakeClient([[row(300), row(200)], [row(200), row(100)]])
    state = FakeState()

    result = PublicMatchScanner(client, state).scan(pages=2)

    assert state.enqueued == [300, 200, 100]
    assert result.matches_enqueued == 3


def test_head_enqueues_new_matches_and_stops_at_known_frontier() -> None:
    state = FakeState()
    state.enqueue_matches([300, 200])
    client = FakeClient([[row(310), row(300)]])

    result = PublicMatchScanner(client, state).scan_head(pages=5)

    assert "less_than_match_id" not in client.calls[0]["params"]
    assert len(client.calls) == 1
    assert 310 in state.enqueued
    assert result.matches_enqueued == 1
    assert result.pages_scanned == 1


def test_head_pages_down_until_frontier() -> None:
    state = FakeState()
    state.enqueue_matches([200])
    client = FakeClient([[row(500), row(400)], [row(300), row(200)]])

    result = PublicMatchScanner(client, state).scan_head(pages=5)

    assert len(client.calls) == 2
    assert client.calls[1]["params"]["less_than_match_id"] == 400
    assert state.enqueued == [200, 500, 400, 300]
    assert result.matches_enqueued == 3


def test_head_respects_pages_budget() -> None:
    state = FakeState()
    state.enqueue_matches([100])
    pages = [[row(1000 - i * 100), row(950 - i * 100)] for i in range(1, 6)]
    client = FakeClient(pages)

    result = PublicMatchScanner(client, state).scan_head(pages=2)

    assert len(client.calls) == 2
    assert result.pages_scanned == 2


def test_head_first_run_takes_only_newest_page() -> None:
    state = FakeState()
    client = FakeClient([[row(300), row(200)], [row(100)]])

    result = PublicMatchScanner(client, state).scan_head(pages=5)

    assert len(client.calls) == 1, "без известной границы не уходим в историю — это дело хвоста"
    assert result.pages_scanned == 1
    assert state.cursors == {}, "голова не двигает курсор хвоста"


def test_head_does_not_move_tail_cursor() -> None:
    state = FakeState()
    state.enqueue_matches([200])
    state.set_cursor("public_matches_cursor", 200)
    client = FakeClient([[row(500), row(400)], [row(300), row(200)]])

    PublicMatchScanner(client, state).scan_head(pages=5)

    assert state.cursors["public_matches_cursor"] == 200


def test_head_applies_same_filter() -> None:
    state = FakeState()
    state.enqueue_matches([200])
    client = FakeClient(
        [[row(500, game_mode=19, lobby_type=12), row(300), row(200)]]
    )

    result = PublicMatchScanner(client, state).scan_head(pages=5)

    assert state.enqueued == [200, 300]
    assert result.matches_seen == 3
    assert result.matches_enqueued == 1


def test_head_stops_on_empty_page() -> None:
    state = FakeState()
    state.enqueue_matches([200])
    client = FakeClient([[], [row(300)]])

    result = PublicMatchScanner(client, state).scan_head(pages=5)

    assert result.pages_scanned == 1
    assert len(client.calls) == 1
