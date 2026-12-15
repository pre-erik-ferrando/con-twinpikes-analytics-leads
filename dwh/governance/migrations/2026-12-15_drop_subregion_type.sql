-- 2026-12-15: biz_cfg_search_area.subregion_type is dropped. Neither the definition (Annex A) nor TWP's
-- inputs Excel has it, and nothing read it. Hand-run.

-- 1. what is lost (expected: no non-null values; the Excel v4 has no such column)
SELECT des_subregion_type, count() FROM fld_bizlgn.biz_cfg_search_area GROUP BY des_subregion_type;

-- 2. the column
ALTER TABLE fld_bizlgn.biz_cfg_search_area DROP COLUMN IF EXISTS des_subregion_type;

-- 3. python leadgen.py dbt   (the source column is gone from _sources.yml)
