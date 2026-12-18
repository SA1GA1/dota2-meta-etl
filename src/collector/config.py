from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class CollectorSettings(BaseSettings):
    opendota_api_key: str = ""
    opendota_base_url: str = "https://api.opendota.com/api"
    http_timeout_seconds: float = 10.0
    min_request_interval_seconds: float = 1.1
    user_agent: str = "dota2-meta-etl/0.1.0"

    minio_endpoint_url: str = "http://localhost:9000"
    minio_root_user: str = ""
    minio_root_password: str = ""
    minio_bucket_bronze: str = "dota2-bronze"
    minio_bucket_silver: str = "dota2-silver"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = ""
    postgres_password: str = ""
    postgres_collector_db: str = "dota_meta"

    public_matches_page_size: int = Field(default=100, ge=1, le=100)
    scan_pages_per_run: int = Field(default=10, ge=1, le=20)
    match_retry_delay_seconds: int = Field(default=300, ge=0)
    match_max_attempts: int = Field(default=5, ge=1)

    sql_dir: Path = Path(__file__).resolve().parents[2] / "sql"

    details_per_run: int = Field(default=50, ge=1, le=1000)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
