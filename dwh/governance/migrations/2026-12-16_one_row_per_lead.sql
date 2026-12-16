-- 2026-12-16: biz_lead_validation has one row per lead. Approving, rejecting or reopening added a second one, and the old row
-- could be edited by mistake in Intelek. The engine now changes the row. This removes the old ones. Hand-run, in order.

-- 1. LOOK FIRST: the rows step 2 deletes (the ones that do not count: not the latest of their lead)
SELECT pk_row, des_name, des_decision, des_exclusion_reason, des_approval_scope, dt_row_created_at
FROM fld_bizlgn.biz_lead_validation
WHERE pk_row NOT IN (SELECT argMax(pk_row, (dt_row_created_at, des_reviewed_by)) FROM fld_bizlgn.biz_lead_validation
                     GROUP BY pk_business_id, pk_profile)
ORDER BY des_name, dt_row_created_at;

-- 2. delete them
ALTER TABLE fld_bizlgn.biz_lead_validation DELETE
WHERE pk_row NOT IN (SELECT argMax(pk_row, (dt_row_created_at, des_reviewed_by)) FROM fld_bizlgn.biz_lead_validation
                     GROUP BY pk_business_id, pk_profile)
SETTINGS mutations_sync = 2;

-- 3. check: both numbers equal
SELECT count() AS n_rows, uniqExact(pk_business_id, pk_profile) AS leads FROM fld_bizlgn.biz_lead_validation;
