CREATE TABLE medication_orders (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    drug text NOT NULL CHECK (btrim(drug) <> ''),
    dose text,
    frequency text,
    start_date date,
    end_date date,
    source text NOT NULL CHECK (btrim(source) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (start_date IS NULL OR end_date IS NULL OR start_date <= end_date),
    UNIQUE (patient_id, id)
);

CREATE TABLE medication_acquisitions (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    medication_order_id uuid,
    acquired_at date,
    status text NOT NULL CHECK (btrim(status) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (patient_id, medication_order_id) REFERENCES medication_orders (patient_id, id)
);

CREATE TABLE medication_uses (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    medication_order_id uuid,
    period_start date,
    period_end date,
    state text NOT NULL
        CHECK (state IN ('no_iniciado', 'en_curso', 'finalizado', 'no_consumido', 'desconocido')),
    reason text,
    declared_by text NOT NULL CHECK (btrim(declared_by) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (period_start IS NULL OR period_end IS NULL OR period_start <= period_end),
    FOREIGN KEY (patient_id, medication_order_id) REFERENCES medication_orders (patient_id, id)
);

CREATE INDEX medication_orders_patient_date_idx ON medication_orders (patient_id, created_at DESC, id DESC);
CREATE INDEX medication_acquisitions_patient_date_idx ON medication_acquisitions (patient_id, created_at DESC, id DESC);
CREATE INDEX medication_uses_patient_date_idx ON medication_uses (patient_id, created_at DESC, id DESC);

ALTER TABLE resource_audit DROP CONSTRAINT resource_audit_resource_type_check;
ALTER TABLE resource_audit ADD CONSTRAINT resource_audit_resource_type_check CHECK (
    resource_type IN (
        'encounter', 'document', 'exam_order', 'exam_result', 'exam_link',
        'medication_order', 'medication_acquisition', 'medication_use'
    )
);
ALTER TABLE resource_audit DROP CONSTRAINT resource_audit_action_check;
ALTER TABLE resource_audit ADD CONSTRAINT resource_audit_action_check
    CHECK (action IN ('read', 'create', 'unlink'));
