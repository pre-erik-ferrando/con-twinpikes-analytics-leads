-- 2026-12-15: the enrichment mark of biz_lead_validation is No / Yes (a category in Intelek) instead of 0 / 1
-- (the client's request, decisiones.md): val_enrich UInt8 becomes des_enrich Enum8. Hand-run, in order.

-- 1. the new column
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS des_enrich Enum8('No' = 1, 'Yes' = 2) DEFAULT 'No' AFTER val_enrich;

-- 2. the marks, 1 -> Yes
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_enrich = if(val_enrich = 1, 'Yes', 'No')
WHERE 1 SETTINGS mutations_sync = 2;

-- 3. must return the same counts per pair: 0 with No, 1 with Yes
SELECT val_enrich, des_enrich, count() FROM fld_bizlgn.biz_lead_validation GROUP BY val_enrich, des_enrich;

-- 4. the old column goes
ALTER TABLE fld_bizlgn.biz_lead_validation DROP COLUMN val_enrich SETTINGS mutations_sync = 2;

-- 5. python leadgen.py dbt; in Intelek, refresh the columns of the table: Enrich is now No / Yes.
