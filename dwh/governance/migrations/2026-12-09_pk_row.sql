-- 2026-12-09: every table Intelek edits gets pk_row UInt32 as its first column, a number per inserted row
-- (max + 1, given by Intelek and by leadgen.py). The record is still its natural key. Generated from ddl.py.
-- Hand-run, one step at a time, with nobody writing from Intelek. Existing rows are numbered 1..n by
-- (inserted_at, key), copying them into the new table (insert-only: no ALTER UPDATE).

-- 1. the tables as they are, kept aside
RENAME TABLE
    fld_bizlgn.biz_cfg_profile TO fld_bizlgn.biz_cfg_profile_old,
    fld_bizlgn.biz_cfg_search_term TO fld_bizlgn.biz_cfg_search_term_old,
    fld_bizlgn.biz_cfg_search_area TO fld_bizlgn.biz_cfg_search_area_old,
    fld_bizlgn.biz_cfg_category_rule TO fld_bizlgn.biz_cfg_category_rule_old,
    fld_bizlgn.biz_cfg_title_rule TO fld_bizlgn.biz_cfg_title_rule_old,
    fld_bizlgn.biz_cfg_pool_signal TO fld_bizlgn.biz_cfg_pool_signal_old,
    fld_bizlgn.biz_cfg_brand TO fld_bizlgn.biz_cfg_brand_old,
    fld_bizlgn.biz_cfg_shared_domain TO fld_bizlgn.biz_cfg_shared_domain_old,
    fld_bizlgn.biz_cfg_name_stopword TO fld_bizlgn.biz_cfg_name_stopword_old,
    fld_bizlgn.biz_cfg_page_priority TO fld_bizlgn.biz_cfg_page_priority_old,
    fld_bizlgn.biz_cfg_matching_rule TO fld_bizlgn.biz_cfg_matching_rule_old,
    fld_bizlgn.biz_cfg_source_column TO fld_bizlgn.biz_cfg_source_column_old,
    fld_bizlgn.biz_cfg_strategic_zone TO fld_bizlgn.biz_cfg_strategic_zone_old,
    fld_bizlgn.biz_cfg_scoring_rule TO fld_bizlgn.biz_cfg_scoring_rule_old,
    fld_bizlgn.biz_cfg_rating_band TO fld_bizlgn.biz_cfg_rating_band_old,
    fld_bizlgn.biz_cfg_validation_reason TO fld_bizlgn.biz_cfg_validation_reason_old,
    fld_bizlgn.biz_cfg_category_of_interest TO fld_bizlgn.biz_cfg_category_of_interest_old,
    fld_bizlgn.biz_cfg_sales_owner TO fld_bizlgn.biz_cfg_sales_owner_old,
    fld_bizlgn.biz_cfg_export_column TO fld_bizlgn.biz_cfg_export_column_old,
    fld_bizlgn.biz_cfg_value_map TO fld_bizlgn.biz_cfg_value_map_old,
    fld_bizlgn.biz_cfg_legal_form TO fld_bizlgn.biz_cfg_legal_form_old,
    fld_bizlgn.biz_cfg_control_set TO fld_bizlgn.biz_cfg_control_set_old,
    fld_bizlgn.biz_cfg_run_parameter TO fld_bizlgn.biz_cfg_run_parameter_old,
    fld_bizlgn.biz_lead_validation TO fld_bizlgn.biz_lead_validation_old,
    fld_bizlgn.biz_run_approval TO fld_bizlgn.biz_run_approval_old,
    fld_bizlgn.biz_suppression_request TO fld_bizlgn.biz_suppression_request_old;

-- 2. python leadgen.py init   (creates the tables with pk_row and their _current views)

-- 3. the rows, numbered
INSERT INTO fld_bizlgn.biz_cfg_profile (pk_row, pk_country, pk_profile_code, des_label, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_profile_code)), pk_country, pk_profile_code, des_label, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_profile_old;
INSERT INTO fld_bizlgn.biz_cfg_search_term (pk_row, pk_country, pk_language, pk_profile, pk_term, val_preselected, val_priority, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_language, pk_profile, pk_term)), pk_country, pk_language, pk_profile, pk_term, val_preselected, val_priority, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_search_term_old;
INSERT INTO fld_bizlgn.biz_cfg_search_area (pk_row, pk_country, pk_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_area_id)), pk_country, pk_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_search_area_old;
INSERT INTO fld_bizlgn.biz_cfg_category_rule (pk_row, pk_country, pk_language, pk_profile, des_category, pk_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_language, pk_profile, pk_category_normalized)), pk_country, pk_language, pk_profile, des_category, pk_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_category_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_title_rule (pk_row, pk_country, pk_profile, des_pattern, pk_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_profile, pk_pattern_normalized)), pk_country, pk_profile, des_pattern, pk_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_title_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_pool_signal (pk_row, pk_country, pk_language, pk_profile, pk_stem, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_language, pk_profile, pk_stem)), pk_country, pk_language, pk_profile, pk_stem, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_pool_signal_old;
INSERT INTO fld_bizlgn.biz_cfg_brand (pk_row, pk_country, pk_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_brand)), pk_country, pk_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_brand_old;
INSERT INTO fld_bizlgn.biz_cfg_shared_domain (pk_row, des_country, pk_domain, des_kind, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_domain)), des_country, pk_domain, des_kind, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_shared_domain_old;
INSERT INTO fld_bizlgn.biz_cfg_name_stopword (pk_row, pk_country, pk_language, pk_word, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_language, pk_word)), pk_country, pk_language, pk_word, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_name_stopword_old;
INSERT INTO fld_bizlgn.biz_cfg_page_priority (pk_row, des_country, pk_pattern, val_priority, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_pattern)), des_country, pk_pattern, val_priority, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_page_priority_old;
INSERT INTO fld_bizlgn.biz_cfg_matching_rule (pk_row, pk_country, pk_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_signal)), pk_country, pk_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_matching_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_source_column (pk_row, des_country, pk_source_system, des_entity, des_subsidiary_code, pk_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_source_system, pk_source_column)), des_country, pk_source_system, des_entity, des_subsidiary_code, pk_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_source_column_old;
INSERT INTO fld_bizlgn.biz_cfg_strategic_zone (pk_row, pk_country, pk_admin_level, pk_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_admin_level, pk_admin_code)), pk_country, pk_admin_level, pk_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_strategic_zone_old;
INSERT INTO fld_bizlgn.biz_cfg_scoring_rule (pk_row, pk_country, pk_profile, pk_factor, pk_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_profile, pk_factor, pk_bucket_code)), pk_country, pk_profile, pk_factor, pk_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_scoring_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_rating_band (pk_row, pk_country, pk_rating, val_min_score, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_rating)), pk_country, pk_rating, val_min_score, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_rating_band_old;
INSERT INTO fld_bizlgn.biz_cfg_validation_reason (pk_row, des_country, pk_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_reason_code)), des_country, pk_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_validation_reason_old;
INSERT INTO fld_bizlgn.biz_cfg_category_of_interest (pk_row, pk_country, pk_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_rule_order)), pk_country, pk_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_category_of_interest_old;
INSERT INTO fld_bizlgn.biz_cfg_sales_owner (pk_row, pk_country, pk_subregion_code, des_owner_first_name, des_owner_last_name, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_subregion_code)), pk_country, pk_subregion_code, des_owner_first_name, des_owner_last_name, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_sales_owner_old;
INSERT INTO fld_bizlgn.biz_cfg_export_column (pk_row, pk_country, pk_target, pk_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_target, pk_country, pk_column_order)), pk_country, pk_target, pk_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_export_column_old;
INSERT INTO fld_bizlgn.biz_cfg_value_map (pk_row, pk_country, pk_map_name, pk_source_value, des_target_value, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_map_name, pk_country, pk_source_value)), pk_country, pk_map_name, pk_source_value, des_target_value, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_value_map_old;
INSERT INTO fld_bizlgn.biz_cfg_legal_form (pk_row, pk_country, pk_form_normalized, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_form_normalized)), pk_country, pk_form_normalized, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_legal_form_old;
INSERT INTO fld_bizlgn.biz_cfg_control_set (pk_row, pk_country, pk_source, pk_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_source, pk_name)), pk_country, pk_source, pk_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_control_set_old;
INSERT INTO fld_bizlgn.biz_cfg_run_parameter (pk_row, pk_country, pk_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_country, pk_parameter)), pk_country, pk_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_run_parameter_old;
INSERT INTO fld_bizlgn.biz_lead_validation (pk_row, pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_business_id, pk_profile)), pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at
FROM fld_bizlgn.biz_lead_validation_old;
INSERT INTO fld_bizlgn.biz_run_approval (pk_row, pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_run_id, pk_approval_type)), pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at
FROM fld_bizlgn.biz_run_approval_old;
INSERT INTO fld_bizlgn.biz_suppression_request (pk_row, val_business_id, des_place_id, des_phone, des_domain, des_reason, des_requested_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at)), val_business_id, des_place_id, des_phone, des_domain, des_reason, des_requested_by, inserted_at
FROM fld_bizlgn.biz_suppression_request_old;

-- 4. each line must show the same two counts
SELECT 'biz_cfg_profile' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_profile_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_profile) AS new
UNION ALL
SELECT 'biz_cfg_search_term' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_search_term_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_search_term) AS new
UNION ALL
SELECT 'biz_cfg_search_area' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_search_area_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_search_area) AS new
UNION ALL
SELECT 'biz_cfg_category_rule' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_category_rule_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_category_rule) AS new
UNION ALL
SELECT 'biz_cfg_title_rule' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_title_rule_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_title_rule) AS new
UNION ALL
SELECT 'biz_cfg_pool_signal' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_pool_signal_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_pool_signal) AS new
UNION ALL
SELECT 'biz_cfg_brand' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_brand_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_brand) AS new
UNION ALL
SELECT 'biz_cfg_shared_domain' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_shared_domain_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_shared_domain) AS new
UNION ALL
SELECT 'biz_cfg_name_stopword' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_name_stopword_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_name_stopword) AS new
UNION ALL
SELECT 'biz_cfg_page_priority' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_page_priority_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_page_priority) AS new
UNION ALL
SELECT 'biz_cfg_matching_rule' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_matching_rule_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_matching_rule) AS new
UNION ALL
SELECT 'biz_cfg_source_column' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_source_column_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_source_column) AS new
UNION ALL
SELECT 'biz_cfg_strategic_zone' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_strategic_zone_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_strategic_zone) AS new
UNION ALL
SELECT 'biz_cfg_scoring_rule' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_scoring_rule_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_scoring_rule) AS new
UNION ALL
SELECT 'biz_cfg_rating_band' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_rating_band_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_rating_band) AS new
UNION ALL
SELECT 'biz_cfg_validation_reason' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_validation_reason_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_validation_reason) AS new
UNION ALL
SELECT 'biz_cfg_category_of_interest' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_category_of_interest_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_category_of_interest) AS new
UNION ALL
SELECT 'biz_cfg_sales_owner' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_sales_owner_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_sales_owner) AS new
UNION ALL
SELECT 'biz_cfg_export_column' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_export_column_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_export_column) AS new
UNION ALL
SELECT 'biz_cfg_value_map' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_value_map_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_value_map) AS new
UNION ALL
SELECT 'biz_cfg_legal_form' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_legal_form_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_legal_form) AS new
UNION ALL
SELECT 'biz_cfg_control_set' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_control_set_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_control_set) AS new
UNION ALL
SELECT 'biz_cfg_run_parameter' AS t, (SELECT count() FROM fld_bizlgn.biz_cfg_run_parameter_old) AS old, (SELECT count() FROM fld_bizlgn.biz_cfg_run_parameter) AS new
UNION ALL
SELECT 'biz_lead_validation' AS t, (SELECT count() FROM fld_bizlgn.biz_lead_validation_old) AS old, (SELECT count() FROM fld_bizlgn.biz_lead_validation) AS new
UNION ALL
SELECT 'biz_run_approval' AS t, (SELECT count() FROM fld_bizlgn.biz_run_approval_old) AS old, (SELECT count() FROM fld_bizlgn.biz_run_approval) AS new
UNION ALL
SELECT 'biz_suppression_request' AS t, (SELECT count() FROM fld_bizlgn.biz_suppression_request_old) AS old, (SELECT count() FROM fld_bizlgn.biz_suppression_request) AS new;

-- 5. only after step 4
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_profile_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_search_term_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_search_area_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_category_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_title_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_pool_signal_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_brand_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_shared_domain_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_name_stopword_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_page_priority_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_matching_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_source_column_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_strategic_zone_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_scoring_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_rating_band_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_validation_reason_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_category_of_interest_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_sales_owner_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_export_column_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_value_map_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_legal_form_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_control_set_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_run_parameter_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_lead_validation_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_run_approval_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_suppression_request_old;

-- 6. python leadgen.py dbt
