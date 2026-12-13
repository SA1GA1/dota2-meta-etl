import pytest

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
