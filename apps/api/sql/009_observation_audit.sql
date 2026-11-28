-- Preserve the F2/F3 audit types when extending F4.
ALTER TABLE resource_audit DROP CONSTRAINT resource_audit_resource_type_check;
ALTER TABLE resource_audit ADD CONSTRAINT resource_audit_resource_type_check
    CHECK (resource_type IN (
        'encounter', 'document', 'exam_order', 'exam_result', 'exam_link',
        'medication_order', 'medication_acquisition', 'medication_use',
        'observation', 'report'
    ));
