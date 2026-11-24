CREATE TABLE documents (
    id uuid PRIMARY KEY,
    patient_id text NOT NULL REFERENCES records (id),
    storage_key text NOT NULL UNIQUE CHECK (btrim(storage_key) <> ''),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    mime text NOT NULL CHECK (btrim(mime) <> ''),
    size_bytes bigint NOT NULL CHECK (size_bytes > 0),
    source text NOT NULL CHECK (btrim(source) <> ''),
    document_date date,
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    verification text NOT NULL DEFAULT 'documental'
        CHECK (verification IN ('documental', 'declarado', 'extraído_no_revisado', 'revisado', 'disputado')),
    UNIQUE (patient_id, id)
);

CREATE INDEX documents_patient_date_idx
    ON documents (patient_id, document_date DESC NULLS LAST, id DESC);

-- A repeated hash can trigger a warning without preventing a controlled re-upload.
CREATE INDEX documents_patient_sha256_idx ON documents (patient_id, sha256);
