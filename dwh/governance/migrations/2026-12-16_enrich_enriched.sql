-- 2026-12-16: val_enrich has a third value, Enriched, that the engine sets on the leads an enrichment analysed
-- (the client's request, decisiones.md): No (default) -> Yes (Sales Ops, in Intelek) -> Enriched (the engine).
-- The leads enriched before today get it too. Hand-run, in order.

-- 1. the value (No and Yes keep their numbers)
ALTER TABLE fld_bizlgn.biz_lead_validation
    MODIFY COLUMN val_enrich Enum8('No' = 1, 'Yes' = 2, 'Enriched' = 3) DEFAULT 'No';

-- 2. how many rows step 3 changes: leads with a website analysis for their profile
SELECT count() FROM fld_bizlgn.biz_lead_validation
WHERE (toUInt64(pk_business_id), toString(pk_profile)) IN
      (SELECT business_id, toString(profile) FROM fld_bizlgn.web_validation_out);

-- 3. Enriched on them
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE val_enrich = 'Enriched'
WHERE (toUInt64(pk_business_id), toString(pk_profile)) IN
      (SELECT business_id, toString(profile) FROM fld_bizlgn.web_validation_out)
SETTINGS mutations_sync = 2;

-- 4. check: the counts per value
SELECT val_enrich, count() FROM fld_bizlgn.biz_lead_validation GROUP BY val_enrich;

-- 5. python leadgen.py dbt; in Intelek, reload the table (Enrich: No / Yes / Enriched; only Yes is for Sales Ops).
