from collections.abc import Iterable
from typing import Any

import psycopg
from psycopg.rows import dict_row

from collector import CollectorSettings


class CollectorState:
    def __init__(self, settings: CollectorSettings) -> None:
        self._sql_dir = settings.sql_dir
        self._conn = psycopg.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            dbname=settings.postgres_collector_db,
            user=settings.postgres_user,
            password=settings.postgres_password,
            autocommit=True,
            connect_timeout=5
        )

    def migrate(self) -> list[str]:
        directory = self._sql_dir

        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version text PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            );
            """
        )

        rows = self._conn.execute("SELECT version FROM schema_migrations").fetchall()
        applied_versions = {row[0] for row in rows}

        newly_applied = []

        for sql_file in sorted(directory.glob("*.sql"), key=lambda p: p.name):
            version = sql_file.name
            if version in applied_versions:
                continue

            sql_bytes = sql_file.read_bytes()
            with self._conn.transaction():
                self._conn.execute(sql_bytes)
                self._conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s);",
                    (version,),
                )
            newly_applied.append(version)

        return newly_applied

    def get_cursor(self, name: str) -> int | None:
        row = self._conn.execute(
            "SELECT value FROM collector_state WHERE key = %s", (name,)
        ).fetchone()
        return int(row[0]) if row else None

    def set_cursor(self, name: str, value: int) -> None:
        self._conn.execute(
            """
            INSERT INTO collector_state (key, value) 
            VALUES (%s, %s)
            ON CONFLICT (key) DO UPDATE
            SET value = EXCLUDED.value, 
                updated_at = now();
            """,
            (name, str(value))
        )

    def enqueue_matches(self, match_ids: Iterable[int]) -> int:
        params = [(mid,) for mid in match_ids]
        if not params:
            return 0

        with self._conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO collected_matches (match_id)
                VALUES (%s)
                ON CONFLICT (match_id) DO NOTHING;
                """,
                params,
            )
            return max(cur.rowcount, 0)

    def claim_pending(self, limit: int) -> list[int]:
        rows = self._conn.execute(
            """
            SELECT match_id
            FROM collected_matches
            WHERE status = 'pending'
              AND next_retry_at <= now()
            ORDER BY next_retry_at ASC, match_id ASC
            LIMIT %s;
            """,
            (limit,),
        ).fetchall()
        return [row[0] for row in rows]

    def mark_loaded(self, match_id: int) -> None:
        self._conn.execute(
            """
            UPDATE collected_matches
            SET status = 'loaded',
                updated_at = now()
            WHERE match_id = %s;
            """,
            (match_id,),
        )

    def mark_retry(
            self,
            match_id: int,
            error: str,
            delay_seconds: int = 300,
            max_attempts: int = 5,
    ) -> None:
        self._conn.execute(
            """
            UPDATE collected_matches
            SET attempts = attempts + 1,
                next_retry_at = now() + make_interval(secs => %s),
                status = CASE
                    WHEN attempts + 1 >= %s THEN 'failed'
                    ELSE 'pending'
                END,
                last_error = %s,
                updated_at = now()
            WHERE match_id = %s;
            """,
            (delay_seconds, max_attempts, error, match_id),
        )

    def get_match(self, match_id: int) -> dict[str, Any] | None:
        with self._conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                """
                SELECT match_id, status, attempts, last_error
                FROM collected_matches
                WHERE match_id = %s;
                """,
                (match_id,),
            ).fetchone()

    def count_by_status(self) -> dict[str, int]:
        rows = self._conn.execute(
            """
            SELECT status, COUNT(*)::int
            FROM collected_matches
            GROUP BY status;
            """
        ).fetchall()
        return {status: count for status, count in rows}

    def close(self) -> None:
        self._conn.close()
