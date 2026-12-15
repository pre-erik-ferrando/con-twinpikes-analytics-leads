-- 2026-12-15: Intelek could not save edits to biz_lead_validation (ROW_STATE_CONFLICT): it shows dt_captured_at
-- without milliseconds (23/11/26 11:38:57) while the table holds 11:38:57.699, so its copy of the row never
-- matched. dt_captured_at is stored to the second. Hand-run.
ALTER TABLE fld_bizlgn.biz_lead_validation
    MODIFY COLUMN dt_captured_at DateTime DEFAULT now() SETTINGS mutations_sync = 2;
-- check: 2026-11-23 11:38:57 for row 1, type DateTime
SELECT pk_row, dt_captured_at, toTypeName(dt_captured_at) FROM fld_bizlgn.biz_lead_validation WHERE pk_row = 1;
-- then: python leadgen.py dbt; in Intelek, reload the table and edit Enrich again.
