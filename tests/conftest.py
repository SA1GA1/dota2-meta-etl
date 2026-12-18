import os

import psycopg
import pytest

from collector.config import CollectorSettings

TEST_DATABASE = "dota_meta_test"


@pytest.fixture(scope="session", autouse=True)
def test_database() -> None:
    """Все тесты работают с отдельной базой dota_meta_test.

    Тесты миграций и очереди удаляют/очищают таблицы, поэтому рабочие данные
    в dota_meta они трогать не должны. База создаётся автоматически.
    """
    os.environ["POSTGRES_COLLECTOR_DB"] = TEST_DATABASE

    settings = CollectorSettings()
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname="postgres",
        user=settings.postgres_user,
        password=settings.postgres_password,
        autocommit=True,
    ) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DATABASE,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{TEST_DATABASE}"')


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
