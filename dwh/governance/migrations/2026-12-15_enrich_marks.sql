-- 2026-12-15: the client marks in Intelek the leads an enrichment processes (decisiones.md). Hand-run.
--   biz_lead_validation.val_enrich: 1 = enrich this lead; the capture writes one PENDING row per lead with 0.
--   biz_run_request: run type ENRICH and the capture batch it enriches (des_capture_batch_id).

-- 1. the mark
ALTER TABLE fld_bizlgn.biz_lead_validation ADD COLUMN IF NOT EXISTS val_enrich UInt8 DEFAULT 0 AFTER des_active_filter;

-- 2. the ENRICH request (the three existing values keep their numbers)
ALTER TABLE fld_bizlgn.biz_run_request ADD COLUMN IF NOT EXISTS des_capture_batch_id Nullable(String) AFTER des_profile;
ALTER TABLE fld_bizlgn.biz_run_request MODIFY COLUMN des_run_type
    Enum8('COMPLETE' = 1, 'REPROCESS_RULES' = 2, 'SCORE_ONLY' = 3, 'ENRICH' = 4);

-- must return the three columns with these types
SELECT table, name, type, default_expression FROM system.columns
WHERE database = 'fld_bizlgn' AND ((table = 'biz_lead_validation' AND name = 'val_enrich')
   OR (table = 'biz_run_request' AND name IN ('des_capture_batch_id', 'des_run_type')));

-- 3. python leadgen.py dbt   (the sources follow ddl.py)
-- 4. In Intelek, refresh the columns of both tables: Enrich (0/1, editable) and Capture Batch (editable).
