-- 2026-12-15: the enrichment mark of biz_lead_validation is No / Yes (a category in Intelek) instead of 0 / 1
-- (the client's request, decisiones.md). Same name, val_enrich, so Intelek's column keeps it: a new Enum8
-- column takes the marks and replaces the old one. Hand-run, in order.

-- 1. the new column (temporary name)
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS des_enrich Enum8('No' = 1, 'Yes' = 2) DEFAULT 'No' AFTER val_enrich;

-- 2. the marks, 1 -> Yes
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_enrich = if(val_enrich = 1, 'Yes', 'No')
WHERE 1 SETTINGS mutations_sync = 2;

-- 3. must return 0 with No and 1 with Yes only
SELECT val_enrich, des_enrich, count() FROM fld_bizlgn.biz_lead_validation GROUP BY val_enrich, des_enrich;

-- 4. the old column goes and the new one takes its name
ALTER TABLE fld_bizlgn.biz_lead_validation DROP COLUMN val_enrich SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_lead_validation RENAME COLUMN des_enrich TO val_enrich;

-- 5. check: Enum8('No' = 1, 'Yes' = 2), default 'No'
SELECT name, type, default_expression FROM system.columns
WHERE database = 'fld_bizlgn' AND table = 'biz_lead_validation' AND name = 'val_enrich';

-- 6. python leadgen.py dbt; in Intelek, refresh the columns of the table: Enrich is now No / Yes.
