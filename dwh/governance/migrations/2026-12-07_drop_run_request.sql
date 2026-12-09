-- 2026-12-07: Intelek launches the runs itself (a task that calls leadgen.py), so biz_run_request and its
-- poll parameter are dropped (DT.9.1 offered them only if Intelek could not call the orchestrator). Hand-run.

-- 1. must return 0 (nothing was ever requested through the table)
SELECT count() FROM fld_bizlgn.biz_run_request;

-- 2. the table and its current-row view
DROP VIEW IF EXISTS fld_bizlgn.biz_run_request_current;
DROP TABLE IF EXISTS fld_bizlgn.biz_run_request;

-- 3. the parameter, retired the insert-only way (a new row with val_active = 0)
INSERT INTO fld_bizlgn.biz_cfg_run_parameter (pk_country, pk_parameter, des_value, des_value_type, des_unit,
                                              des_notes, val_active, updated_by)
VALUES (NULL, 'run_request_poll_interval_s', '60', 'INT', 's', 'dropped with biz_run_request', 0, 'migration_2026-12-07');

-- 4. python leadgen.py dbt   (the source biz_run_request is gone from _sources.yml)
