-- 2026-12-16: val_enrich of biz_capture_batch has a fourth value, Nothing to enrich, that the engine sets on a batch without
-- any lead that can be enriched (the client's request, decisiones.md). Hand-run, in order, BEFORE the new code runs.

-- 1. the value (the others keep their numbers)
ALTER TABLE fld_bizlgn.biz_capture_batch
    MODIFY COLUMN val_enrich Enum8('No' = 1, 'Yes' = 2, 'Enriched' = 3, 'Nothing to enrich' = 4) DEFAULT 'No';

-- 2. on the batches that had nothing to enrich
ALTER TABLE fld_bizlgn.biz_capture_batch UPDATE val_enrich = 'Nothing to enrich'
WHERE val_enrich = 'No' AND val_leads_to_enrich = 0 SETTINGS mutations_sync = 2;

-- 3. check
SELECT pk_row, des_country_region_subregion, val_leads_to_enrich, val_enrich
FROM fld_bizlgn.biz_capture_batch ORDER BY pk_row;

-- 4. python leadgen.py init (biz_capture_batch_current with the new value). In Intelek, reload biz_capture_batch.
