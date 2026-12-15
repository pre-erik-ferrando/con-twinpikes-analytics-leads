-- 2026-12-15: an ENRICH request enriches every lead marked val_enrich = 1 in its country and profile, whatever
-- its capture batch (the client's request, decisiones.md): biz_run_request no longer takes a capture batch.
-- Hand-run.

-- 1. the column goes
ALTER TABLE fld_bizlgn.biz_run_request DROP COLUMN IF EXISTS des_capture_batch_id;

-- 2. python leadgen.py dbt   (the sources follow ddl.py)
-- 3. In Intelek, refresh the columns of biz_run_request: Capture Batch is gone.
