-- 2026-12-16: biz_capture_batch also has the region and the subregion in their own columns (the client's request).
-- Hand-run, in order, after 2026-12-16_enrich_per_batch.sql. Step 1 goes BEFORE the new code runs.

-- 1. the columns, after des_country
ALTER TABLE fld_bizlgn.biz_capture_batch
    ADD COLUMN IF NOT EXISTS des_region Nullable(String) AFTER des_country,
    ADD COLUMN IF NOT EXISTS des_subregion Nullable(String) AFTER des_region;

-- 2. the rows written before, from des_country_region_subregion ("AT - Wien - Wien(Stadt)", several joined by a semicolon)
ALTER TABLE fld_bizlgn.biz_capture_batch UPDATE
    des_region = nullIf(arrayStringConcat(arrayDistinct(arrayFilter(p -> p != '', arrayMap(x -> splitByString(' - ', x)[2],
                     splitByString('; ', ifNull(des_country_region_subregion, ''))))), '; '), ''),
    des_subregion = nullIf(arrayStringConcat(arrayDistinct(arrayFilter(p -> p != '', arrayMap(x -> splitByString(' - ', x)[3],
                        splitByString('; ', ifNull(des_country_region_subregion, ''))))), '; '), '')
WHERE 1 SETTINGS mutations_sync = 2;

-- 3. check
SELECT pk_row, des_country_region_subregion, des_country, des_region, des_subregion
FROM fld_bizlgn.biz_capture_batch ORDER BY pk_row;

-- 4. with the new code: python leadgen.py init (biz_capture_batch_current with the new columns). In Intelek, reload
--    biz_capture_batch (both columns read-only) and save an edit on a batch.
