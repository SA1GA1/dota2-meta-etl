import gzip
import json
from datetime import UTC, datetime, timedelta, timezone

import boto3
import pytest
from moto import mock_aws

from collector.config import CollectorSettings
from collector.storage import BronzeStorage


def test_build_key_formats_utc_partitions() -> None:
    key = BronzeStorage.build_key(
        "public_matches",
        datetime(2026, 12, 13, 14, 35, tzinfo=UTC),
        "batch_001",
    )

    assert key == "opendota/public_matches/dt=2026-12-13/hour=14/batch_001.json.gz"


def test_build_key_converts_to_utc() -> None:
    moscow = timezone(timedelta(hours=3))
    key = BronzeStorage.build_key(
        "public_matches",
        datetime(2026, 12, 13, 2, 15, tzinfo=moscow),
        "batch_001",
    )

    assert key.startswith("opendota/public_matches/dt=2026-12-12/hour=23/")


def test_build_key_treats_naive_datetime_as_utc() -> None:
    key = BronzeStorage.build_key(
        "public_matches",
        datetime(2026, 12, 13, 9, 5),
        "batch_001",
    )

    assert key == "opendota/public_matches/dt=2026-12-13/hour=09/batch_001.json.gz"


def test_build_key_normalizes_prefix_and_suffix() -> None:
    key = BronzeStorage.build_key(
        "/matches/",
        datetime(2026, 12, 13, 9, 5, tzinfo=UTC),
        "9140671483.json",
    )

    assert key == "opendota/matches/dt=2026-12-13/hour=09/9140671483.json.gz"


@pytest.fixture
def s3(settings: CollectorSettings, monkeypatch: pytest.MonkeyPatch):
    # moto проверяет AccessKeyId по окружению, поэтому регистрируем те же ключи,
    # что уходят в BronzeStorage.
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", settings.minio_root_user)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", settings.minio_root_password)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id=settings.minio_root_user,
            aws_secret_access_key=settings.minio_root_password,
        )
        client.create_bucket(Bucket=settings.minio_bucket_bronze)
        client.create_bucket(Bucket=settings.minio_bucket_silver)
        yield client


def test_put_writes_to_bronze_bucket_only(s3, settings: CollectorSettings) -> None:
    storage = BronzeStorage(settings)
    key = "opendota/public_matches/dt=2026-12-13/hour=16/batch.json.gz"

    assert storage.put_json_gzip(key, [{"match_id": 1}]) == key

    bronze = s3.list_objects_v2(Bucket=settings.minio_bucket_bronze)["KeyCount"]
    silver = s3.list_objects_v2(Bucket=settings.minio_bucket_silver)["KeyCount"]
    assert bronze == 1
    assert silver == 0


def test_put_writes_valid_gzip_json(s3, settings: CollectorSettings) -> None:
    storage = BronzeStorage(settings)
    payload = [
        {"match_id": 9140671483, "radiant_win": True, "duration": 2150},
        {"match_id": 9140696065, "radiant_win": False, "duration": 1840},
    ]
    key = "opendota/public_matches/dt=2026-12-13/hour=16/batch.json.gz"

    storage.put_json_gzip(key, payload)
    obj = s3.get_object(Bucket=settings.minio_bucket_bronze, Key=key)
    body = obj["Body"].read()

    assert obj["ContentType"] == "application/json"
    assert obj["ContentEncoding"] == "gzip"
    assert json.loads(gzip.decompress(body)) == payload


def test_put_is_idempotent_for_same_key(s3, settings: CollectorSettings) -> None:
    storage = BronzeStorage(settings)
    key = "opendota/public_matches/dt=2026-12-13/hour=16/batch.json.gz"

    storage.put_json_gzip(key, [{"version": 1}])
    storage.put_json_gzip(key, [{"version": 2}])

    listing = s3.list_objects_v2(Bucket=settings.minio_bucket_bronze)
    assert listing["KeyCount"] == 1

    body = s3.get_object(Bucket=settings.minio_bucket_bronze, Key=key)["Body"].read()
    assert json.loads(gzip.decompress(body)) == [{"version": 2}]
