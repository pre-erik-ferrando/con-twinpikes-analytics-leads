-- 2026-12-24: des_decision of biz_lead_validation splits Auto-Excluded into Excluded in capture, Excluded in enrichment
-- and Excluded in validation, by the phase of the gate that excludes the lead (our proposal, decisiones.md). Hand-run,
-- in order. Between step 1 and step 5 nobody launches a task nor edits the table in Intelek.

-- 1. the column as text (ClickHouse does not renumber the values of an Enum)
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN des_decision String SETTINGS mutations_sync = 2, alter_sync = 2;

-- 2. Pending for now: step 5 gives each one its phase
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_decision = 'Pending' WHERE des_decision = 'Auto-Excluded'
SETTINGS mutations_sync = 2;

-- 3. a closed list again, with the new values
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN des_decision
    Enum8('Pending' = 1, 'Excluded in capture' = 2, 'Excluded in enrichment' = 3, 'Excluded in validation' = 4,
          'Approved' = 5, 'Rejected' = 6) SETTINGS mutations_sync = 2, alter_sync = 2;

-- 4. with the new code: python leadgen.py init   and then   python leadgen.py dbt

-- 5. the Pending leads the engine excludes, with the phase the view gives them
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_decision = 'Excluded in capture'
WHERE des_decision = 'Pending' AND (toUInt64(pk_business_id), toString(pk_profile)) IN (
    SELECT pk_business_id, toString(pk_profile) FROM fld_bizlgn.lgn_v_lead WHERE des_status = 'Excluded in capture')
SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_decision = 'Excluded in enrichment'
WHERE des_decision = 'Pending' AND (toUInt64(pk_business_id), toString(pk_profile)) IN (
    SELECT pk_business_id, toString(pk_profile) FROM fld_bizlgn.lgn_v_lead WHERE des_status = 'Excluded in enrichment')
SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE des_decision = 'Excluded in validation'
WHERE des_decision = 'Pending' AND (toUInt64(pk_business_id), toString(pk_profile)) IN (
    SELECT pk_business_id, toString(pk_profile) FROM fld_bizlgn.lgn_v_lead WHERE des_status = 'Excluded in validation')
SETTINGS mutations_sync = 2;

-- 6. check: as many Excluded in … as there were Auto-Excluded
SELECT des_decision, count() FROM fld_bizlgn.biz_lead_validation GROUP BY des_decision ORDER BY des_decision;

-- 7. in Intelek, reload the columns of biz_lead_validation, and change any filter or panel that reads Auto-Excluded
--    (biz_lead_validation.des_decision, lgn_v_lead.des_status and the views over it).
