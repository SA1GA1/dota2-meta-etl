import pytest
from pydantic import ValidationError

from collector.config import CollectorSettings

ENV_KEYS = (
    "OPENDOTA_API_KEY",
    "OPENDOTA_BASE_URL",
    "HTTP_TIMEOUT_SECONDS",
    "MIN_REQUEST_INTERVAL_SECONDS",
    "USER_AGENT",
    "MINIO_ENDPOINT_URL",
    "MINIO_ROOT_USER",
    "MINIO_ROOT_PASSWORD",
    "MINIO_BUCKET_BRONZE",
    "MINIO_BUCKET_SILVER",
    "PUBLIC_MATCHES_PAGE_SIZE",
    "SCAN_PAGES_PER_RUN",
    "MATCH_RETRY_DELAY_SECONDS",
    "MATCH_MAX_ATTEMPTS",
    "DETAILS_PER_RUN",
    "HEAD_PAGES_PER_RUN",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_defaults_match_documented_values() -> None:
    settings = CollectorSettings(_env_file=None)

    assert settings.opendota_api_key == ""
    assert settings.opendota_base_url == "https://api.opendota.com/api"
    assert settings.http_timeout_seconds == 10.0
    assert settings.min_request_interval_seconds == 1.1
    assert settings.user_agent == "dota2-meta-etl/0.1.0"
    assert settings.minio_bucket_bronze == "dota2-bronze"
    assert settings.minio_bucket_silver == "dota2-silver"
    assert settings.public_matches_page_size == 100
    assert settings.scan_pages_per_run == 10
    assert settings.match_retry_delay_seconds == 300
    assert settings.match_max_attempts == 5
    assert settings.details_per_run == 50
    assert settings.head_pages_per_run == 2


def test_collection_budget_settings_are_validated() -> None:
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, public_matches_page_size=101)
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, public_matches_page_size=0)
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, scan_pages_per_run=0)
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, match_max_attempts=0)
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, details_per_run=0)
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, head_pages_per_run=0)
    with pytest.raises(ValidationError):
        CollectorSettings(_env_file=None, head_pages_per_run=11)


def test_collection_budget_settings_can_be_overridden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PUBLIC_MATCHES_PAGE_SIZE", "50")
    monkeypatch.setenv("SCAN_PAGES_PER_RUN", "3")
    monkeypatch.setenv("MATCH_RETRY_DELAY_SECONDS", "600")
    monkeypatch.setenv("MATCH_MAX_ATTEMPTS", "2")

    settings = CollectorSettings(_env_file=None)

    assert settings.public_matches_page_size == 50
    assert settings.scan_pages_per_run == 3
    assert settings.match_retry_delay_seconds == 600
    assert settings.match_max_attempts == 2


def test_override_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENDOTA_BASE_URL", "https://opendota.local")
    monkeypatch.setenv("HTTP_TIMEOUT_SECONDS", "25.5")
    monkeypatch.setenv("MIN_REQUEST_INTERVAL_SECONDS", "0.25")
    monkeypatch.setenv("USER_AGENT", "custom-agent/2.0")
    monkeypatch.setenv("MINIO_BUCKET_BRONZE", "custom-bronze")

    settings = CollectorSettings(_env_file=None)

    assert settings.opendota_base_url == "https://opendota.local"
    assert settings.http_timeout_seconds == 25.5
    assert settings.min_request_interval_seconds == 0.25
    assert settings.user_agent == "custom-agent/2.0"
    assert settings.minio_bucket_bronze == "custom-bronze"


def test_no_credentials_baked_into_defaults() -> None:
    """Пароль и ключ API не должны иметь дефолтов в коде: иначе секрет уедет в git."""
    settings = CollectorSettings(_env_file=None)

    assert settings.minio_root_password == ""
    assert settings.opendota_api_key == ""


def test_reads_values_from_env_file(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MINIO_ROOT_USER=file_user\n"
        "MINIO_ROOT_PASSWORD=file_password\n"
        "MINIO_ENDPOINT_URL=http://minio:9000\n",
        encoding="utf-8",
    )

    settings = CollectorSettings(_env_file=env_file)

    assert settings.minio_root_user == "file_user"
    assert settings.minio_root_password == "file_password"
    assert settings.minio_endpoint_url == "http://minio:9000"
