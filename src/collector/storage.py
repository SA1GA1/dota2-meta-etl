import gzip
import json
from datetime import UTC, datetime
from typing import Any

import boto3
from botocore.config import Config

from collector import CollectorSettings


class BronzeStorage:
    def __init__(self, settings: CollectorSettings):
        self._bucket = settings.minio_bucket_bronze
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.minio_endpoint_url,
            aws_access_key_id = settings.minio_root_user,
            aws_secret_access_key = settings.minio_root_password,
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}),
        )


    @staticmethod
    def build_key(prefix: str, ingested_at: datetime, name: str) -> str:
        dt_utc = (
            ingested_at.replace(tzinfo=UTC)
            if ingested_at.tzinfo is None
            else ingested_at.astimezone(UTC)
        )
        clean_prefix = prefix.strip("/")
        clean_name = name.removesuffix(".json.gz").removesuffix(".json")
        return (
            f"opendota/{clean_prefix}/"
            f"dt={dt_utc:%Y-%m-%d}/"
            f"hour={dt_utc:%H}/"
            f"{clean_name}.json.gz"
        )

    def put_json_gzip(self, key: str, payload: Any) -> str:
        raw_json = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        compressed = gzip.compress(raw_json)

        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=compressed,
            ContentType="application/json",
            ContentEncoding="gzip",
        )
        return key
