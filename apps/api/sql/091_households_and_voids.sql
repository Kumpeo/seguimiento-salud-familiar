-- Administración del hogar: roles, nombres visibles y trazabilidad de permisos.
ALTER TABLE record_memberships
    ADD COLUMN role text NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member')),
    ADD COLUMN display_name text CHECK (display_name IS NULL OR btrim(display_name) <> '');

ALTER TABLE records
    ADD COLUMN display_name text CHECK (display_name IS NULL OR btrim(display_name) <> ''),
    ADD COLUMN birth_date date;

ALTER TABLE record_grants
    ADD COLUMN granted_by text REFERENCES record_accounts (oidc_subject),
    ADD COLUMN revoked_at timestamptz,
    ADD CHECK (revoked OR revoked_at IS NULL);

CREATE TABLE household_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject text NOT NULL,
    family_id text,
    record_id text,
    action text NOT NULL CHECK (action IN (
        'read_household', 'add_member', 'create_record', 'grant', 'revoke', 'void', 'export', 'read_audit'
    )),
    target text,
    outcome text NOT NULL CHECK (outcome IN ('allowed', 'denied'))
);

CREATE INDEX household_audit_record_time_idx ON household_audit (record_id, occurred_at DESC, id DESC);
CREATE INDEX household_audit_family_time_idx ON household_audit (family_id, occurred_at DESC, id DESC);

-- Anulación auditada: los registros clínicos se conservan en <tabla>_all y las
-- consultas existentes leen una vista con el mismo nombre que excluye lo anulado.
DO $$
DECLARE
    clinical text;
    columns text;
BEGIN
    FOREACH clinical IN ARRAY ARRAY[
        'encounters', 'observations', 'exam_orders', 'exam_results',
        'medication_orders', 'medication_acquisitions', 'medication_uses', 'documents'
    ] LOOP
        SELECT string_agg(quote_ident(column_name), ', ' ORDER BY ordinal_position)
          INTO columns
          FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = clinical;
        EXECUTE format('ALTER TABLE %I RENAME TO %I', clinical, clinical || '_all');
        EXECUTE format(
            'ALTER TABLE %I
                 ADD COLUMN voided_at timestamptz,
                 ADD COLUMN voided_by text REFERENCES record_accounts (oidc_subject),
                 ADD COLUMN void_reason text,
                 ADD COLUMN replaced_by uuid,
                 ADD CHECK ((voided_at IS NULL) = (voided_by IS NULL)),
                 ADD CHECK ((voided_at IS NULL) = (void_reason IS NULL)),
                 ADD CHECK (void_reason IS NULL OR btrim(void_reason) <> %L),
                 ADD CHECK (replaced_by IS NULL OR voided_at IS NOT NULL)',
            clinical || '_all', ''
        );
        EXECUTE format(
            'CREATE VIEW %I AS SELECT %s FROM %I WHERE voided_at IS NULL',
            clinical, columns, clinical || '_all'
        );
    END LOOP;
END
$$;
