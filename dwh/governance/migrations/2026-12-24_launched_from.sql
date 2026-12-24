-- 2026-12-24: every run and capture batch says where it was launched: INTELEK (a task or a request of Intelek) or CLI
-- (leadgen.py), in launched_from (des_launched_from in biz_capture_batch). Our proposal, decisiones.md.
-- Hand-run, in order. Step 1 goes BEFORE the new code runs; the code of before keeps working after it.

-- 1. the columns, after requested_by
ALTER TABLE fld_opslgn.pipeline_run
    ADD COLUMN IF NOT EXISTS launched_from LowCardinality(Nullable(String)) AFTER requested_by;
ALTER TABLE fld_opslgn.capture_batch
    ADD COLUMN IF NOT EXISTS launched_from LowCardinality(Nullable(String)) AFTER requested_by;
ALTER TABLE fld_bizlgn.biz_capture_batch
    ADD COLUMN IF NOT EXISTS des_launched_from LowCardinality(Nullable(String)) AFTER des_requested_by;

-- 2. the rows written before: Intelek's runner runs as root (checked on 24-12-2026: root since 15-12-2026, the first
--    Intelek task); every other user was us from the command line or a laptop, the test request test_poll included
ALTER TABLE fld_opslgn.pipeline_run UPDATE launched_from = if(requested_by = 'root', 'INTELEK', 'CLI')
WHERE isNull(launched_from) SETTINGS mutations_sync = 2;
ALTER TABLE fld_opslgn.capture_batch UPDATE launched_from = if(requested_by = 'root', 'INTELEK', 'CLI')
WHERE isNull(launched_from) SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_capture_batch UPDATE des_launched_from = if(des_requested_by = 'root', 'INTELEK', 'CLI')
WHERE isNull(des_launched_from) SETTINGS mutations_sync = 2;

-- 3. check: who and from where
SELECT 'run' AS source, requested_by, launched_from, uniqExact(run_id) AS n FROM fld_opslgn.pipeline_run
GROUP BY requested_by, launched_from
UNION ALL
SELECT 'batch', des_requested_by, des_launched_from, count() FROM fld_bizlgn.biz_capture_batch
GROUP BY des_requested_by, des_launched_from;

-- 4. with the new code: python leadgen.py init (biz_capture_batch_current with the new column), then
--    python leadgen.py dbt. In Intelek, reload biz_capture_batch (the new column read-only), lgn_v_run_summary and
--    lgn_v_run_lead.
