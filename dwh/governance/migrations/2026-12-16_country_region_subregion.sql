-- 2026-12-16: biz_lead_validation gets country, region and subregion in one column (des_country_region_subregion,
-- the client's request, decisiones.md), as lgn_v_run_lead shows it.
-- Hand-run, in order. Step 1 goes BEFORE the new code runs, the code of before keeps working after it.

-- 1. the column, after des_subregion
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS des_country_region_subregion Nullable(String) AFTER des_subregion;

-- 2. the rows written before (empty if the lead has no region or subregion)
ALTER TABLE fld_bizlgn.biz_lead_validation
    UPDATE des_country_region_subregion = concat(toString(des_country), ' - ', des_region, ' - ', des_subregion)
WHERE 1 SETTINGS mutations_sync = 2;

-- 3. check: leads per place
SELECT des_country_region_subregion, count() FROM fld_bizlgn.biz_lead_validation
GROUP BY des_country_region_subregion ORDER BY des_country_region_subregion;

-- 4. with the new code: python leadgen.py init, then python leadgen.py dbt, in Intelek, reload biz_lead_validation
--    (the new column read-only) and lgn_v_run_lead, and save an edit on a lead.
