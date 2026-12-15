CREATE TABLE record_read_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject text,
    record_id text,
    outcome text NOT NULL,
    CHECK (
        (outcome = 'allowed' AND actor_subject IS NOT NULL AND record_id IS NOT NULL)
        OR (outcome = 'denied' AND actor_subject IS NOT NULL)
        OR (outcome = 'unauthenticated' AND actor_subject IS NULL AND record_id IS NULL)
    )
);
