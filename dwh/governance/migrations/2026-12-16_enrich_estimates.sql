-- 2026-12-16: biz_lead_validation shows what enriching each lead costs and takes (imp_estimated_cost_usd,
-- val_estimated_seconds; the client's request, decisiones.md), so Sales Ops can add up the marked leads before launching.
-- Hand-run, in order. Step 1 goes BEFORE the new code runs; the code of before keeps working after it.

-- 1. the columns, after val_score
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS imp_estimated_cost_usd Nullable(Float64) AFTER val_score,
    ADD COLUMN IF NOT EXISTS val_estimated_seconds Nullable(UInt32) AFTER imp_estimated_cost_usd;

-- 2. the two averages, as run parameters (the same rows as the seeds; only if they are not there)
INSERT INTO fld_bizlgn.biz_cfg_run_parameter
    (pk_row, des_country, pk_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by)
SELECT (SELECT max(pk_row) FROM fld_bizlgn.biz_cfg_run_parameter) + n, NULL, parameter, value, value_type, unit, notes, 1,
       'seed:2026.12.2'
FROM values('n UInt32, parameter String, value String, value_type String, unit String, notes String',
    (1, 'enrich_cost_per_lead_usd', '0.04', 'FLOAT', 'USD', '[PROPUESTA] shown to Sales Ops per lead: average model cost of 94 leads up to 2026-12-16 (the approval uses its own upper bound)'),
    (2, 'enrich_seconds_per_lead', '35', 'INT', 's', '[PROPUESTA] shown to Sales Ops per lead: average of 42 leads whose website was downloaded up to 2026-12-16 (DIRECT mode)'))
WHERE parameter NOT IN (SELECT pk_parameter FROM fld_bizlgn.biz_cfg_run_parameter);

-- 3. the rows written before: 0 without a website of its own (none, or only a social network, directory...)
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE imp_estimated_cost_usd = 0.04, val_estimated_seconds = 35
WHERE 1 SETTINGS mutations_sync = 2;

ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE imp_estimated_cost_usd = 0, val_estimated_seconds = 0
WHERE ifNull(des_website, '') = ''
   OR cutToFirstSignificantSubdomain(if(position(des_website, '://') > 0, des_website, concat('https://', des_website))) IN
      (SELECT pk_domain FROM fld_bizlgn.biz_cfg_shared_domain WHERE val_active = 1 AND toString(des_kind) != 'SITE_BUILDER')
SETTINGS mutations_sync = 2;

-- 4. check: leads per estimate
SELECT imp_estimated_cost_usd, val_estimated_seconds, count() FROM fld_bizlgn.biz_lead_validation
GROUP BY imp_estimated_cost_usd, val_estimated_seconds;

-- 5. with the new code: python leadgen.py init (biz_lead_validation_current with the new columns); in Intelek, reload
--    biz_lead_validation (both columns read-only) and save an edit on a lead.
