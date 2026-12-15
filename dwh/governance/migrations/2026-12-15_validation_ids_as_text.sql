-- 2026-12-15: Intelek could not save edits to biz_lead_validation (ROW_STATE_CONFLICT): its browser rounds the
-- business ids, numbers above 2^53, so the row it sends back never matches. The ids are text in this table; the
-- engine converts (store.py) and lgn_f_validation reads them as numbers. Hand-run, in order.

-- 1. the business id as text
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN pk_business_id String SETTINGS mutations_sync = 2;

-- 2. the id it duplicates, as text (des_, as every text column)
ALTER TABLE fld_bizlgn.biz_lead_validation RENAME COLUMN IF EXISTS val_duplicate_of TO des_duplicate_of;
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN des_duplicate_of Nullable(String) SETTINGS mutations_sync = 2;

-- 3. check: the two types, and the ids as before
SELECT name, type FROM system.columns
WHERE database = 'fld_bizlgn' AND table = 'biz_lead_validation' AND name IN ('pk_business_id', 'des_duplicate_of');
SELECT pk_row, pk_business_id, des_name FROM fld_bizlgn.biz_lead_validation ORDER BY pk_row LIMIT 5;

-- 4. python leadgen.py dbt; in Intelek, refresh the columns of the table and edit Enrich again.
