-- 2026-12-15: 2026-12-15_validation_ids_as_text.sql renamed val_duplicate_of to des_duplicate_of and Intelek's
-- table on biz_lead_validation stopped loading: it asks for the column by its name. The name comes back; the
-- type stays text. Hand-run.
ALTER TABLE fld_bizlgn.biz_lead_validation RENAME COLUMN des_duplicate_of TO val_duplicate_of;
-- then: python leadgen.py dbt
