-- Ingreso propio: usuario y contraseña, con código TOTP opcional. Reemplaza a Keycloak.
-- El identificador interno (subject) es el mismo que usan hogares, expedientes y permisos.
CREATE TABLE app_users (
    subject text PRIMARY KEY REFERENCES record_accounts (oidc_subject),
    username text NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9._-]{3,32}$'),
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    password_hash text NOT NULL,
    totp_secret text,
    totp_pending text,
    totp_last_step bigint,
    failed_attempts integer NOT NULL DEFAULT 0,
    locked_until timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    password_changed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- Solo se guarda el resumen SHA-256 del token; el token vive en el navegador.
CREATE TABLE app_sessions (
    token_sha256 text PRIMARY KEY,
    subject text NOT NULL REFERENCES app_users (subject) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL
);

CREATE INDEX app_sessions_subject_idx ON app_sessions (subject);

CREATE TABLE app_login_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    username text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN (
        'ok', 'bad_password', 'bad_code', 'code_required', 'locked', 'unknown_user', 'logout',
        'password_changed', 'totp_enabled', 'totp_disabled'
    ))
);
