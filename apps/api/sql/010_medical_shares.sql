-- RF-13 / US-05: invitaciones nominales, independientes de los permisos familiares.
CREATE TABLE medical_shares (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    created_by text NOT NULL REFERENCES record_accounts (oidc_subject),
    recipient_email text NOT NULL CHECK (recipient_email = lower(recipient_email) AND btrim(recipient_email) <> ''),
    recipient_subject text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL,
    activated_at timestamptz,
    revoked_at timestamptz,
    revoked_by text REFERENCES record_accounts (oidc_subject),
    UNIQUE (patient_id, id),
    CHECK (created_at < expires_at),
    CHECK ((recipient_subject IS NULL) = (activated_at IS NULL)),
    CHECK (recipient_subject IS NULL OR btrim(recipient_subject) <> ''),
    CHECK ((revoked_at IS NULL) = (revoked_by IS NULL))
);

CREATE TABLE medical_share_encounters (
    patient_id text NOT NULL,
    share_id uuid NOT NULL,
    encounter_id uuid NOT NULL,
    PRIMARY KEY (share_id, encounter_id),
    FOREIGN KEY (patient_id, share_id) REFERENCES medical_shares (patient_id, id),
    FOREIGN KEY (patient_id, encounter_id) REFERENCES encounters (patient_id, id)
);

-- Solo metadatos de seguridad; sin direcciones de correo ni contenido clínico.
CREATE TABLE medical_share_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject text,
    patient_id text,
    share_id uuid,
    action text NOT NULL CHECK (action IN ('create', 'activate', 'revoke', 'read')),
    outcome text NOT NULL CHECK (outcome IN ('allowed', 'denied', 'unauthenticated')),
    CHECK (
        (outcome = 'allowed' AND actor_subject IS NOT NULL AND patient_id IS NOT NULL AND share_id IS NOT NULL)
        OR (outcome = 'denied' AND actor_subject IS NOT NULL AND patient_id IS NULL AND share_id IS NULL)
        OR (outcome = 'unauthenticated' AND actor_subject IS NULL AND patient_id IS NULL AND share_id IS NULL)
    ),
    FOREIGN KEY (patient_id, share_id) REFERENCES medical_shares (patient_id, id)
);

CREATE INDEX medical_share_audit_patient_idx ON medical_share_audit (patient_id, occurred_at);
