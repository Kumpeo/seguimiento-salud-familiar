-- RF-11: preserve the original numeric value, unit, time and provenance.
CREATE TABLE observations (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    type text NOT NULL CHECK (btrim(type) <> ''),
    value numeric NOT NULL CHECK (value > '-Infinity'::numeric AND value < 'Infinity'::numeric),
    unit text NOT NULL CHECK (btrim(unit) <> ''),
    measured_at timestamptz NOT NULL,
    method text CHECK (method IS NULL OR btrim(method) <> ''),
    source_id uuid,
    UNIQUE (patient_id, id),
    FOREIGN KEY (patient_id, source_id) REFERENCES documents (patient_id, id)
);

CREATE INDEX observations_patient_series_idx
    ON observations (patient_id, type, unit, measured_at, id);
