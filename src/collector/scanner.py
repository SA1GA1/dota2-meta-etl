from dataclasses import dataclass
from typing import Any

from collector.client import OpenDotaClient
from collector.state import CollectorState


@dataclass
class ScanResult:
    pages_scanned: int
    matches_seen: int
    matches_enqueued: int

class PublicMatchScanner:
    VALID_GAME_MODE = 22
    VALID_LOBBY_TYPE = 5,6,7

    def __init__(self, client: OpenDotaClient, state: CollectorState, page_size: int = 100,
                 cursor_name: str = "public_matches_cursor"):
        self._client = client
        self._state = state
        self._page_size = page_size
        self._cursor_name = cursor_name

    def scan(self, pages: int) -> ScanResult:
        pages_scanned = 0
        matches_seen = 0
        matches_enqueued = 0

        cursor = self._state.get_cursor(self._cursor_name)

        for _ in range(pages):
            params: dict[str, Any] = {"limit": self._page_size}
            if cursor is not None:
                params["less_than_match_id"] = cursor

            page = self._client.get("publicMatches", params)
            pages_scanned += 1
            if not page:
                break

            matches_seen += len(page)

            filtered_ids = [
                int(match["match_id"])
                for match in page
                if match.get("game_mode") == self.VALID_GAME_MODE
                   and match.get("lobby_type") in self.VALID_LOBBY_TYPE
            ]

            cnt = self._state.enqueue_matches(filtered_ids)
            matches_enqueued += cnt

            new_cursor = min(int(match["match_id"]) for match in page)
            self._state.set_cursor(self._cursor_name, new_cursor)

            if cursor is not None and new_cursor >= cursor:
                break

            cursor = new_cursor

        return ScanResult(pages_scanned, matches_seen, matches_enqueued)



