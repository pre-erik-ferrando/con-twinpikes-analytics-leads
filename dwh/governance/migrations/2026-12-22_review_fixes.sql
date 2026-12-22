-- 2026-12-22: the business id of biz_suppression_request as text (decisiones.md): Intelek's browser rounds numbers
-- above 2^53, so a suppression by business id never matched. Hand-run, once; then `python leadgen.py dbt`
-- (lgn_d_place keeps only the linking country's rows; lgn_f_rule_evaluation reads the id as text).

ALTER TABLE fld_bizlgn.biz_suppression_request MODIFY COLUMN val_business_id Nullable(String)
SETTINGS alter_sync = 2;

-- Check: String, and any row already there (rounded by the browser: delete and re-enter it in Intelek).
SELECT type FROM system.columns WHERE database = 'fld_bizlgn' AND table = 'biz_suppression_request'
  AND name = 'val_business_id';
SELECT pk_row, val_business_id, des_reason FROM fld_bizlgn.biz_suppression_request WHERE val_business_id != '';
