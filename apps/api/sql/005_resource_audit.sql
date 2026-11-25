CREATE TABLE resource_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject text,
    record_id text,
    resource_type text NOT NULL CHECK (resource_type IN ('encounter', 'document')),
    resource_id uuid,
    action text NOT NULL CHECK (action IN ('read', 'create')),
    outcome text NOT NULL,
    CHECK (
        (outcome = 'allowed' AND actor_subject IS NOT NULL AND record_id IS NOT NULL)
        OR (outcome = 'denied' AND actor_subject IS NOT NULL AND resource_id IS NULL)
        OR (outcome = 'unauthenticated' AND actor_subject IS NULL AND record_id IS NULL AND resource_id IS NULL)
    ),
    CHECK (outcome <> 'allowed' OR action <> 'create' OR resource_id IS NOT NULL)
);

CREATE INDEX resource_audit_record_time_idx
    ON resource_audit (record_id, occurred_at DESC, id DESC);
