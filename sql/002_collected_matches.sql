CREATE TABLE IF NOT EXISTS collected_matches (
    match_id      bigint PRIMARY KEY,
    status        text NOT NULL DEFAULT 'pending',
    attempts      int NOT NULL DEFAULT 0,
    next_retry_at timestamptz NOT NULL DEFAULT now(),
    last_error    text,
    bronze_key    text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_collected_matches_status_retry
    ON collected_matches (status, next_retry_at);
