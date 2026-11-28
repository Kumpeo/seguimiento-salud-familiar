CREATE TABLE exam_orders (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    encounter_id uuid,
    ordered_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'desconocido'
        CHECK (status IN ('solicitado', 'tomado', 'informado', 'cancelado', 'desconocido')),
    notes text,
    document_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (patient_id, id),
    FOREIGN KEY (patient_id, encounter_id) REFERENCES encounters (patient_id, id),
    FOREIGN KEY (patient_id, document_id) REFERENCES documents (patient_id, id)
);

CREATE TABLE exam_results (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    performed_at date,
    reported_at date,
    analyte text NOT NULL CHECK (btrim(analyte) <> ''),
    value numeric,
    unit text,
    ref_range text,
    document_id uuid,
    source_type text NOT NULL
        CHECK (source_type IN ('documental', 'declarado', 'extraído_no_revisado', 'revisado', 'disputado')),
    status text NOT NULL DEFAULT 'recibido'
        CHECK (status IN ('recibido', 'validado_por_usuario', 'corregido', 'desconocido')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (patient_id, id),
    FOREIGN KEY (patient_id, document_id) REFERENCES documents (patient_id, id)
);

CREATE TABLE order_result_links (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    order_id uuid NOT NULL,
    result_id uuid NOT NULL,
    linked_by text NOT NULL CHECK (btrim(linked_by) <> ''),
    linked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_by text,
    revoked_at timestamptz,
    CHECK ((revoked_by IS NULL) = (revoked_at IS NULL)),
    CHECK (revoked_by IS NULL OR btrim(revoked_by) <> ''),
    CHECK (revoked_at IS NULL OR revoked_at >= linked_at),
    FOREIGN KEY (patient_id, order_id) REFERENCES exam_orders (patient_id, id),
    FOREIGN KEY (patient_id, result_id) REFERENCES exam_results (patient_id, id)
);

CREATE UNIQUE INDEX order_result_links_active_idx
    ON order_result_links (patient_id, order_id, result_id)
    WHERE revoked_at IS NULL;
CREATE INDEX exam_orders_patient_date_idx ON exam_orders (patient_id, ordered_at DESC, id DESC);
CREATE INDEX exam_results_patient_date_idx ON exam_results (patient_id, performed_at DESC NULLS LAST, id DESC);
