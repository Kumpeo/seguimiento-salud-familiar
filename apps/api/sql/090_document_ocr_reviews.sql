CREATE TABLE document_ocr_reviews (
    id uuid PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    reviewed_by text NOT NULL CHECK (btrim(reviewed_by) <> ''),
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    reviewed_text text NOT NULL CHECK (
        char_length(reviewed_text) BETWEEN 1 AND 20000
        AND btrim(reviewed_text) <> ''
    )
);

CREATE INDEX document_ocr_reviews_document_idx
    ON document_ocr_reviews (document_id, reviewed_at DESC, id);
