import time

import pytest
import requests
import responses

from collector.client import OpenDotaClient, OpenDotaError
from collector.config import CollectorSettings

BASE_URL = "https://api.opendota.com/api"
HEROES_URL = f"{BASE_URL}/heroes"
MATCH_URL = f"{BASE_URL}/matches/9138209959"


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Подменяет time.sleep и записывает, сколько клиент просил подождать."""
    recorded: list[float] = []
    monkeypatch.setattr(time, "sleep", recorded.append)
    return recorded


def make_client(**overrides) -> OpenDotaClient:
    defaults = {
        "_env_file": None,
        "opendota_base_url": BASE_URL,
        "opendota_api_key": "",
        "min_request_interval_seconds": 0.0,
    }
    defaults.update(overrides)
    return OpenDotaClient(CollectorSettings(**defaults))


@responses.activate
def test_retry_on_429_then_200(sleeps: list[float]) -> None:
    payload = [{"id": 1, "localized_name": "Anti-Mage"}]
    responses.add(responses.GET, HEROES_URL, status=429, headers={"Retry-After": "2"})
    responses.add(responses.GET, HEROES_URL, json=payload, status=200)

    result = make_client().get("/heroes")

    assert result == payload
    assert len(responses.calls) == 2
    assert sleeps == [2.0], "клиент обязан уважать Retry-After"


@responses.activate
def test_raises_error_after_four_500_responses(sleeps: list[float]) -> None:
    for _ in range(4):
        responses.add(responses.GET, HEROES_URL, status=500)

    with pytest.raises(OpenDotaError):
        make_client().get("/heroes")

    assert len(responses.calls) == 4


@responses.activate
def test_client_error_is_not_retried(sleeps: list[float]) -> None:
    responses.add(responses.GET, HEROES_URL, status=404, json={"error": "Not Found"})

    with pytest.raises(OpenDotaError):
        make_client().get("/heroes")

    assert len(responses.calls) == 1, "404 не лечится повтором"
    assert sleeps == []


@responses.activate
def test_not_found_has_dedicated_exception(sleeps: list[float]) -> None:
    from collector.client import OpenDotaNotFound

    responses.add(responses.GET, MATCH_URL, status=404, json={"error": "Not Found"})

    with pytest.raises(OpenDotaNotFound):
        make_client().get("/matches/9138209959")

    assert len(responses.calls) == 1


@responses.activate
def test_network_error_is_retried_then_succeeds(sleeps: list[float]) -> None:
    payload = [{"id": 2}]
    responses.add(responses.GET, HEROES_URL, body=requests.ConnectionError("boom"))
    responses.add(responses.GET, HEROES_URL, json=payload, status=200)

    result = make_client().get("/heroes")

    assert result == payload
    assert len(responses.calls) == 2
    assert len(sleeps) == 1


@responses.activate
def test_api_key_is_sent_as_query_parameter(sleeps: list[float]) -> None:
    responses.add(responses.GET, HEROES_URL, json=[], status=200)

    make_client(opendota_api_key="secret-key").get("/heroes")

    assert "api_key=secret-key" in responses.calls[0].request.url


@responses.activate
def test_api_key_is_omitted_when_empty(sleeps: list[float]) -> None:
    responses.add(responses.GET, HEROES_URL, json=[], status=200)

    make_client().get("/heroes")

    assert "api_key" not in responses.calls[0].request.url


@responses.activate
def test_min_interval_sleeps_between_requests(sleeps: list[float]) -> None:
    responses.add(responses.GET, HEROES_URL, json=[], status=200)
    responses.add(responses.GET, HEROES_URL, json=[], status=200)
    client = make_client(min_request_interval_seconds=1.1)

    client.get("/heroes")
    client.get("/heroes")

    assert len(sleeps) == 1, "первый запрос не ждёт, второй обязан"
    assert sleeps[0] == pytest.approx(1.1, abs=0.3)


@responses.activate
def test_params_are_passed_through(sleeps: list[float]) -> None:
    responses.add(responses.GET, f"{BASE_URL}/publicMatches", json=[], status=200)

    make_client().get("/publicMatches", {"limit": 100})

    assert "limit=100" in responses.calls[0].request.url
