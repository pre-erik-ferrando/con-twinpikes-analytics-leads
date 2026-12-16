-- 2026-12-16: the time a row was written is named after the lead's date it is (the client's request, decisiones.md):
-- captured_at, enriched_at, validated_at, and requested_at in the requests; dt_row_created_at in biz_lead_validation, where it is none of them.
-- Hand-run, in order, with no run in progress. From step 1 the old code fails and from step 2 only the new code works:
-- the copy of the code Intelek runs is updated in between, before any task is launched.

-- 0. nothing running: must return no rows
SELECT pk_run_id, des_run_type, des_state FROM fld_bizlgn.lgn_v_run_summary
WHERE des_state NOT IN ('CLOSED', 'FAILED', 'CANCELLED');

-- 1. the renames. web_validation_out and lead_validated_out are partitioned by inserted_at, which cannot be renamed:
--    they are set aside, created again by init and copied.
ALTER TABLE fld_opslgn.capture_batch RENAME COLUMN inserted_at TO captured_at;
ALTER TABLE fld_opslgn.capture_batch_lead RENAME COLUMN inserted_at TO captured_at;
ALTER TABLE fld_bizlgn.biz_lead_validation RENAME COLUMN inserted_at TO dt_row_created_at;
ALTER TABLE fld_bizlgn.biz_run_request RENAME COLUMN inserted_at TO dt_requested_at;
ALTER TABLE fld_bizlgn.biz_suppression_request RENAME COLUMN inserted_at TO dt_requested_at;
RENAME TABLE fld_bizlgn.web_validation_out TO fld_bizlgn.web_validation_out_old;
RENAME TABLE fld_bizlgn.lead_validated_out TO fld_bizlgn.lead_validated_out_old;

-- 2. with the new code: python leadgen.py init

-- 3. the copies
INSERT INTO fld_bizlgn.web_validation_out (
    run_id, business_id, country, profile, domain, custom_id, prompt_version, crawl_status,
    validation, review_reason, validation_reason_text, offering, pool_focus, company_type,
    legal_name, legal_address, vat_id, vat_check_status, register_id, register_type, register_court,
    contact_name, contact_role, email, phone_e164, phone_type, phone_source, has_ecommerce,
    detected_brands, fluidra_brands, sources_json, n_unsupported_claims, is_indirect_customer,
    final_domain,
    enriched_at)
SELECT
    run_id, business_id, country, profile, domain, custom_id, prompt_version, crawl_status,
    validation, review_reason, validation_reason_text, offering, pool_focus, company_type,
    legal_name, legal_address, vat_id, vat_check_status, register_id, register_type, register_court,
    contact_name, contact_role, email, phone_e164, phone_type, phone_source, has_ecommerce,
    detected_brands, fluidra_brands, sources_json, n_unsupported_claims, is_indirect_customer,
    final_domain,
    inserted_at
FROM fld_bizlgn.web_validation_out_old;

INSERT INTO fld_bizlgn.lead_validated_out
    (save_no, validation_row, business_id, country, profile, decision, validated_at, run_id)
SELECT dense_rank() OVER (ORDER BY inserted_at), validation_row, business_id, country, profile, decision,
       validated_at, run_id
FROM fld_bizlgn.lead_validated_out_old;

-- 4. check: in each row, the two counts are equal
SELECT 'web_validation_out' AS t, (SELECT count() FROM fld_bizlgn.web_validation_out_old) AS before,
       (SELECT count() FROM fld_bizlgn.web_validation_out) AS after
UNION ALL
SELECT 'lead_validated_out', (SELECT count() FROM fld_bizlgn.lead_validated_out_old),
       (SELECT count() FROM fld_bizlgn.lead_validated_out);

-- 5. python leadgen.py dbt; in Intelek, reload the columns of biz_lead_validation (Row Created At replaces
--    Inserted At), biz_run_request and biz_suppression_request (Requested At), lgn_v_lead and lgn_v_lead_discarded
--    (First Captured At replaces First Found At)

-- 6. only once step 4 is right and lgn_v_lead shows its dates
DROP TABLE fld_bizlgn.web_validation_out_old;
DROP TABLE fld_bizlgn.lead_validated_out_old;
