import pytest

from collector.config import CollectorSettings


@pytest.fixture
def settings() -> CollectorSettings:
    """Настройки, изолированные от реального .env и окружения машины."""
    return CollectorSettings(
        _env_file=None,
        opendota_api_key="",
        opendota_base_url="https://api.opendota.com/api",
        http_timeout_seconds=5.0,
        min_request_interval_seconds=0.0,
        user_agent="dota2-meta-etl/test",
        minio_endpoint_url="https://s3.amazonaws.com",
        minio_root_user="test_user",
        minio_root_password="test_password",
        minio_bucket_bronze="dota2-bronze",
        minio_bucket_silver="dota2-silver",
    )
