from dataclasses import dataclass
from datetime import UTC, datetime

from collector.client import OpenDotaClient, OpenDotaError, OpenDotaNotFound
from collector.config import CollectorSettings
from collector.state import CollectorState
from collector.storage import BronzeStorage


@dataclass
class FetchResult:
    processed: int
    loaded: int
    deferred: int
    failed: int

class MatchDetailsFetcher:
    def __init__(
            self,
            client: OpenDotaClient,
            state: CollectorState,
            storage: BronzeStorage,
            settings: CollectorSettings
        ):
        self._client = client
        self._state = state
        self._storage = storage
        self._settings = settings

    def _state_mark_retry(self, match_id, e) -> None:
        self._state.mark_retry(
            match_id,
            str(e),
            self._settings.match_retry_delay_seconds,
            self._settings.match_max_attempts
        )

    def fetch_pending(self, limit: int) -> FetchResult:
        processed = 0
        loaded = 0
        deferred = 0
        failed = 0

        pending = self._state.claim_pending(limit)
        if len(pending) == 0:
            return FetchResult(processed, loaded, deferred, failed)
        processed = len(pending)

        for match_id in pending:

            try:
                response = self._client.get(f"matches/{match_id}")
                key = self._storage.build_key("matches", datetime.now(UTC), str(match_id))
                self._storage.put_json_gzip(key, response)
                duration = response.get("duration")
                players = response.get("players") or []

                if duration > 0 and len(players) == 10:
                    self._state.mark_loaded(match_id)
                    loaded += 1
                else:
                    self._state_mark_retry(match_id, "Invalid match payload: duration or players")
                    deferred += 1

            except OpenDotaNotFound as e:
                self._state_mark_retry(match_id, e)
                deferred += 1
            except OpenDotaError as e:
                self._state_mark_retry(match_id, e)
                failed += 1

        return FetchResult(processed, loaded, deferred, failed)