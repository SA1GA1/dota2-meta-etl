import logging
import random
import time
from dataclasses import dataclass
from json import JSONDecodeError
from typing import Any

import requests

from collector.config import CollectorSettings

logger = logging.getLogger(__name__)

class OpenDotaError(Exception):
    pass

class OpenDotaNotFound(OpenDotaError):
    pass

class OpenDotaClient:
    def __init__(self, settings: CollectorSettings):
        self._base_url = settings.opendota_base_url.rstrip("/")
        self._api_key = settings.opendota_api_key
        self._timeout = settings.http_timeout_seconds
        self._min_interval = settings.min_request_interval_seconds
        self._last_request_ts = 0.0

        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": settings.user_agent,
                "Accept": "application/json",
            }
        )

    def _wait_rate_limit(self) -> None:
        if self._min_interval <= 0:
            return

        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self._base_url}/{path.lstrip('/')}"
        query = dict(params) if params else {}
        if self._api_key:
            query["api_key"] = self._api_key

        for attempt in range(4):
            self._wait_rate_limit()
            self._last_request_ts = time.monotonic()

            try:
                resp = self._session.get(url, params=query, timeout=self._timeout)
            except requests.RequestException as e:
                if attempt == 3:
                    raise OpenDotaError(f"Request failed: {e}") from e
                time.sleep((2**attempt) + random.uniform(0, 0.5))
                continue

            if resp.ok:
                try:
                    logger.info(
                        "Rate limits — minute: %s, day: %s",
                        resp.headers.get("x-rate-limit-remaining-minute"),
                        resp.headers.get("x-rate-limit-remaining-day"),
                    )
                    return resp.json()
                except JSONDecodeError as e:
                    raise OpenDotaError(f"Request failed: {e}")

            if resp.status_code == 404:
                raise OpenDotaNotFound(f"Not found: {url}")

            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == 3:
                    raise OpenDotaError(f"HTTP {resp.status_code} for {url}")

                retry_after = resp.headers.get("Retry-After")
                try:
                    delay = float(retry_after) if retry_after is not None else None
                except ValueError:
                    delay = None

                if delay is None:
                    delay = (2**attempt) + random.uniform(0, 0.5)

                time.sleep(max(0.0, delay))
                continue

            raise OpenDotaError(f"HTTP {resp.status_code} for {url}")

        raise OpenDotaError(f"Retries exhausted for {url}")

