CREATE TABLE record_accounts (
    oidc_subject text PRIMARY KEY CHECK (oidc_subject <> '')
);

CREATE TABLE record_families (
    id text PRIMARY KEY
);

CREATE TABLE record_memberships (
    family_id text REFERENCES record_families (id),
    account_id text REFERENCES record_accounts (oidc_subject),
    PRIMARY KEY (family_id, account_id)
);

CREATE TABLE records (
    id text PRIMARY KEY,
    family_id text NOT NULL REFERENCES record_families (id),
    is_minor boolean NOT NULL,
    owner_id text,
    CHECK (is_minor = (owner_id IS NULL)),
    FOREIGN KEY (family_id, owner_id) REFERENCES record_memberships (family_id, account_id)
);

CREATE TABLE record_grants (
    record_id text REFERENCES records (id),
    account_id text REFERENCES record_accounts (oidc_subject),
    scope text CHECK (scope IN ('read', 'write', 'document', 'report', 'share', 'audit')),
    starts_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked boolean NOT NULL DEFAULT false,
    PRIMARY KEY (record_id, account_id, scope, starts_at),
    CHECK (starts_at < expires_at)
);
