-- 2026-12-15: Intelek could not save edits to biz_lead_validation (ROW_OPERATION_FAILED). dt_captured_at was the
-- only Nullable(DateTime64(3)) of the tables Intelek edits; it takes inserted_at's type, which Intelek handles in
-- every table (a row written without a batch date takes the time it is written). Every row has a date today.
-- Hand-run, in order.

-- 1. must return 0: no row without a date
SELECT count() FROM fld_bizlgn.biz_lead_validation WHERE dt_captured_at IS NULL;

-- 2. the type
ALTER TABLE fld_bizlgn.biz_lead_validation
    MODIFY COLUMN dt_captured_at DateTime64(3) DEFAULT now64(3) SETTINGS mutations_sync = 2;

-- 3. check
SELECT name, type, default_expression FROM system.columns
WHERE database = 'fld_bizlgn' AND table = 'biz_lead_validation' AND name = 'dt_captured_at';

-- 4. python leadgen.py dbt; in Intelek, refresh the columns of the table and edit Enrich again.
