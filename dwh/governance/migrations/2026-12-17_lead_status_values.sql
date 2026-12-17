-- 2026-12-17: des_decision of biz_lead_validation is Pending / Auto-Excluded / Approved / Rejected instead of PENDING /
-- ACCEPTED / EXCLUDED (the client's request, decisiones.md). Auto-Excluded is new: the engine sets it. Hand-run, in order.
-- Between step 1 and step 5 nobody launches a task nor edits the table in Intelek.

-- 1. the column as text (ClickHouse does not renumber the values of an Enum)
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN des_decision String SETTINGS mutations_sync = 2, alter_sync = 2;

-- 2. the rows, and the log of dated decisions
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_decision =
    transform(des_decision, ['PENDING', 'ACCEPTED', 'EXCLUDED'], ['Pending', 'Approved', 'Rejected'], des_decision)
WHERE 1 SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.lead_validated_out UPDATE decision =
    transform(toString(decision), ['PENDING', 'ACCEPTED', 'EXCLUDED'], ['Pending', 'Approved', 'Rejected'], toString(decision))
WHERE 1 SETTINGS mutations_sync = 2;

-- 3. must show only Pending, Approved and Rejected
SELECT 'validation' AS source, toString(des_decision) AS decision, count() FROM fld_bizlgn.biz_lead_validation GROUP BY decision
UNION ALL
SELECT 'log', toString(decision) AS decision, count() FROM fld_bizlgn.lead_validated_out GROUP BY decision;

-- 4. a closed list again, with the new values
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN des_decision
    Enum8('Pending' = 1, 'Auto-Excluded' = 2, 'Approved' = 3, 'Rejected' = 4) SETTINGS mutations_sync = 2, alter_sync = 2;

-- 5. with the new code: python leadgen.py init   and then   python leadgen.py dbt

-- 6. the Pending leads the engine had already excluded
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_decision = 'Auto-Excluded'
WHERE des_decision = 'Pending' AND (toUInt64(pk_business_id), toString(pk_profile)) IN (
    SELECT pk_business_id, toString(pk_profile) FROM fld_bizlgn.lgn_v_lead WHERE des_status = 'Excluded by engine')
SETTINGS mutations_sync = 2;

-- 7. check
SELECT des_decision, count() FROM fld_bizlgn.biz_lead_validation GROUP BY des_decision ORDER BY des_decision;

-- 8. in Intelek, reload the columns of biz_lead_validation.
