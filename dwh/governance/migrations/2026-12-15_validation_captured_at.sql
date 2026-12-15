-- 2026-12-15: biz_lead_validation shows when the lead's capture batch was captured (dt_captured_at, the
-- client's request, decisiones.md). The engine writes it with each row; this fills the rows written before.
-- Hand-run, in order.

-- 1. the column, after des_capture_batch_id
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS dt_captured_at Nullable(DateTime64(3)) AFTER des_capture_batch_id;

-- 2. a lookup of each batch's date
CREATE TABLE fld_bizlgn.tmp_batch_date ENGINE = Join(ANY, LEFT, capture_batch_id) AS
SELECT capture_batch_id, CAST(min(inserted_at) AS Nullable(DateTime64(3))) AS captured_at
FROM fld_opslgn.capture_batch GROUP BY capture_batch_id;

-- 3. fill the rows
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE
    dt_captured_at = joinGet('fld_bizlgn.tmp_batch_date', 'captured_at', ifNull(des_capture_batch_id, ''))
WHERE dt_captured_at IS NULL SETTINGS mutations_sync = 2;

-- 4. the lookup goes
DROP TABLE fld_bizlgn.tmp_batch_date;

-- 5. check: rows with and without a date (without: rows with no capture batch)
SELECT isNotNull(dt_captured_at) AS has_date, count() FROM fld_bizlgn.biz_lead_validation GROUP BY has_date;

-- 6. python leadgen.py dbt; in Intelek, refresh the columns of the table: Captured At (read-only).
