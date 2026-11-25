CREATE TABLE encounters (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    occurred_at timestamptz NOT NULL,
    specialty text,
    practitioner text,
    notes text,
    UNIQUE (patient_id, id)
);

CREATE INDEX encounters_patient_timeline_idx
    ON encounters (patient_id, occurred_at DESC, id DESC);
