-- Antecedentes: alergias y vacunas. Igual que el resto de los registros clínicos, se
-- guardan en <tabla>_all con anulación auditada y se leen por una vista sin lo anulado.
-- "Sin registro" no equivale a "no tiene": por eso existe la declaración explícita
-- "sin alergias conocidas" (category = 'ninguna_conocida').
CREATE TABLE allergies_all (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    substance text NOT NULL CHECK (btrim(substance) <> ''),
    category text NOT NULL DEFAULT 'desconocida'
        CHECK (category IN ('medicamento', 'alimento', 'ambiental', 'otra', 'desconocida', 'ninguna_conocida')),
    reaction text,
    severity text NOT NULL DEFAULT 'desconocida'
        CHECK (severity IN ('leve', 'moderada', 'grave', 'desconocida')),
    status text NOT NULL DEFAULT 'activa' CHECK (status IN ('activa', 'resuelta', 'descartada')),
    noted_on date,
    source text NOT NULL DEFAULT 'declarado' CHECK (source IN ('declarado', 'documental', 'indicado_por_profesional')),
    document_id uuid,
    created_by text NOT NULL REFERENCES record_accounts (oidc_subject),
    created_at timestamptz NOT NULL DEFAULT now(),
    voided_at timestamptz,
    voided_by text REFERENCES record_accounts (oidc_subject),
    void_reason text,
    replaced_by uuid,
    CHECK ((voided_at IS NULL) = (voided_by IS NULL)),
    CHECK ((voided_at IS NULL) = (void_reason IS NULL)),
    CHECK (void_reason IS NULL OR btrim(void_reason) <> ''),
    CHECK (replaced_by IS NULL OR voided_at IS NOT NULL),
    FOREIGN KEY (patient_id, document_id) REFERENCES documents_all (patient_id, id),
    UNIQUE (patient_id, id)
);

CREATE TABLE immunizations_all (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    vaccine text NOT NULL CHECK (btrim(vaccine) <> ''),
    dose text,
    administered_on date,
    place text,
    lot text,
    source text NOT NULL DEFAULT 'declarado' CHECK (source IN ('declarado', 'documental', 'carnet')),
    document_id uuid,
    notes text,
    created_by text NOT NULL REFERENCES record_accounts (oidc_subject),
    created_at timestamptz NOT NULL DEFAULT now(),
    voided_at timestamptz,
    voided_by text REFERENCES record_accounts (oidc_subject),
    void_reason text,
    replaced_by uuid,
    CHECK ((voided_at IS NULL) = (voided_by IS NULL)),
    CHECK ((voided_at IS NULL) = (void_reason IS NULL)),
    CHECK (void_reason IS NULL OR btrim(void_reason) <> ''),
    CHECK (replaced_by IS NULL OR voided_at IS NOT NULL),
    FOREIGN KEY (patient_id, document_id) REFERENCES documents_all (patient_id, id),
    UNIQUE (patient_id, id)
);

CREATE INDEX allergies_patient_idx ON allergies_all (patient_id, created_at DESC, id DESC);
CREATE INDEX immunizations_patient_idx ON immunizations_all (patient_id, administered_on DESC NULLS LAST, id DESC);

CREATE VIEW allergies AS
    SELECT id, patient_id, substance, category, reaction, severity, status, noted_on, source,
           document_id, created_by, created_at
    FROM allergies_all WHERE voided_at IS NULL;
CREATE VIEW immunizations AS
    SELECT id, patient_id, vaccine, dose, administered_on, place, lot, source, document_id, notes,
           created_by, created_at
    FROM immunizations_all WHERE voided_at IS NULL;

ALTER TABLE resource_audit DROP CONSTRAINT resource_audit_resource_type_check;
ALTER TABLE resource_audit ADD CONSTRAINT resource_audit_resource_type_check
    CHECK (resource_type IN (
        'encounter', 'document', 'exam_order', 'exam_result', 'exam_link',
        'medication_order', 'medication_acquisition', 'medication_use',
        'observation', 'report', 'allergy', 'immunization'
    ));
