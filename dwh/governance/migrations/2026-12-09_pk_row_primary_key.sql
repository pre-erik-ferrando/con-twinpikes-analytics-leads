-- 2026-12-09: pk_row becomes the primary key of the tables Intelek edits (ORDER BY pk_row; current row =
-- latest per pk_row) and is one number per record, kept by every later row of it. Undoes
-- 2026-12-09_natural_key_names.sql: the natural-key columns get pk_ back. Existing rows are renumbered:
-- one pk_row per natural key, in order of creation. Generated from ddl.py. Hand-run, one step at a time,
-- with nobody writing from Intelek.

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

-- 2. python leadgen.py init   (creates the tables ordered by pk_row and their _current views)

-- 3. the rows, one pk_row per record
INSERT INTO fld_bizlgn.biz_cfg_profile (pk_row, pk_country, pk_profile_code, des_label, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_profile_code)), des_country, des_profile_code, des_label, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_profile_code) AS first_at FROM fld_bizlgn.biz_cfg_profile_old);
INSERT INTO fld_bizlgn.biz_cfg_search_term (pk_row, pk_country, pk_language, pk_profile, pk_term, val_preselected, val_priority, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_language, des_profile, des_term)), des_country, des_language, des_profile, des_term, val_preselected, val_priority, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_language, des_profile, des_term) AS first_at FROM fld_bizlgn.biz_cfg_search_term_old);
INSERT INTO fld_bizlgn.biz_cfg_search_area (pk_row, pk_country, pk_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_area_id)), des_country, des_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_area_id) AS first_at FROM fld_bizlgn.biz_cfg_search_area_old);
INSERT INTO fld_bizlgn.biz_cfg_category_rule (pk_row, pk_country, pk_language, pk_profile, des_category, pk_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_language, des_profile, des_category_normalized)), des_country, des_language, des_profile, des_category, des_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_language, des_profile, des_category_normalized) AS first_at FROM fld_bizlgn.biz_cfg_category_rule_old);
INSERT INTO fld_bizlgn.biz_cfg_title_rule (pk_row, pk_country, pk_profile, des_pattern, pk_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_profile, des_pattern_normalized)), des_country, des_profile, des_pattern, des_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_profile, des_pattern_normalized) AS first_at FROM fld_bizlgn.biz_cfg_title_rule_old);
INSERT INTO fld_bizlgn.biz_cfg_pool_signal (pk_row, pk_country, pk_language, pk_profile, pk_stem, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_language, des_profile, des_stem)), des_country, des_language, des_profile, des_stem, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_language, des_profile, des_stem) AS first_at FROM fld_bizlgn.biz_cfg_pool_signal_old);
INSERT INTO fld_bizlgn.biz_cfg_brand (pk_row, pk_country, pk_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_brand)), des_country, des_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_brand) AS first_at FROM fld_bizlgn.biz_cfg_brand_old);
INSERT INTO fld_bizlgn.biz_cfg_shared_domain (pk_row, des_country, pk_domain, des_kind, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_domain)), des_country, des_domain, des_kind, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_domain) AS first_at FROM fld_bizlgn.biz_cfg_shared_domain_old);
INSERT INTO fld_bizlgn.biz_cfg_name_stopword (pk_row, pk_country, pk_language, pk_word, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_language, des_word)), des_country, des_language, des_word, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_language, des_word) AS first_at FROM fld_bizlgn.biz_cfg_name_stopword_old);
INSERT INTO fld_bizlgn.biz_cfg_page_priority (pk_row, des_country, pk_pattern, val_priority, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_pattern)), des_country, des_pattern, val_priority, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_pattern) AS first_at FROM fld_bizlgn.biz_cfg_page_priority_old);
INSERT INTO fld_bizlgn.biz_cfg_matching_rule (pk_row, pk_country, pk_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_signal)), des_country, des_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_signal) AS first_at FROM fld_bizlgn.biz_cfg_matching_rule_old);
INSERT INTO fld_bizlgn.biz_cfg_source_column (pk_row, des_country, pk_source_system, des_entity, des_subsidiary_code, pk_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_source_system, des_source_column)), des_country, des_source_system, des_entity, des_subsidiary_code, des_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_source_system, des_source_column) AS first_at FROM fld_bizlgn.biz_cfg_source_column_old);
INSERT INTO fld_bizlgn.biz_cfg_strategic_zone (pk_row, pk_country, pk_admin_level, pk_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_admin_level, des_admin_code)), des_country, des_admin_level, des_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_admin_level, des_admin_code) AS first_at FROM fld_bizlgn.biz_cfg_strategic_zone_old);
INSERT INTO fld_bizlgn.biz_cfg_scoring_rule (pk_row, pk_country, pk_profile, pk_factor, pk_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_profile, des_factor, des_bucket_code)), des_country, des_profile, des_factor, des_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_profile, des_factor, des_bucket_code) AS first_at FROM fld_bizlgn.biz_cfg_scoring_rule_old);
INSERT INTO fld_bizlgn.biz_cfg_rating_band (pk_row, pk_country, pk_rating, val_min_score, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_rating)), des_country, des_rating, val_min_score, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_rating) AS first_at FROM fld_bizlgn.biz_cfg_rating_band_old);
INSERT INTO fld_bizlgn.biz_cfg_validation_reason (pk_row, des_country, pk_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_reason_code)), des_country, des_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_reason_code) AS first_at FROM fld_bizlgn.biz_cfg_validation_reason_old);
INSERT INTO fld_bizlgn.biz_cfg_category_of_interest (pk_row, pk_country, pk_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, val_rule_order)), des_country, val_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, val_rule_order) AS first_at FROM fld_bizlgn.biz_cfg_category_of_interest_old);
INSERT INTO fld_bizlgn.biz_cfg_sales_owner (pk_row, pk_country, pk_subregion_code, des_owner_first_name, des_owner_last_name, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_subregion_code)), des_country, des_subregion_code, des_owner_first_name, des_owner_last_name, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_subregion_code) AS first_at FROM fld_bizlgn.biz_cfg_sales_owner_old);
INSERT INTO fld_bizlgn.biz_cfg_export_column (pk_row, pk_country, pk_target, pk_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_target, des_country, val_column_order)), des_country, des_target, val_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_target, des_country, val_column_order) AS first_at FROM fld_bizlgn.biz_cfg_export_column_old);
INSERT INTO fld_bizlgn.biz_cfg_value_map (pk_row, pk_country, pk_map_name, pk_source_value, des_target_value, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_map_name, des_country, des_source_value)), des_country, des_map_name, des_source_value, des_target_value, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_map_name, des_country, des_source_value) AS first_at FROM fld_bizlgn.biz_cfg_value_map_old);
INSERT INTO fld_bizlgn.biz_cfg_legal_form (pk_row, pk_country, pk_form_normalized, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_form_normalized)), des_country, des_form_normalized, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_form_normalized) AS first_at FROM fld_bizlgn.biz_cfg_legal_form_old);
INSERT INTO fld_bizlgn.biz_cfg_control_set (pk_row, pk_country, pk_source, pk_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_source, des_name)), des_country, des_source, des_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_source, des_name) AS first_at FROM fld_bizlgn.biz_cfg_control_set_old);
INSERT INTO fld_bizlgn.biz_cfg_run_parameter (pk_row, pk_country, pk_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_country, des_parameter)), des_country, des_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_country, des_parameter) AS first_at FROM fld_bizlgn.biz_cfg_run_parameter_old);
INSERT INTO fld_bizlgn.biz_lead_validation (pk_row, pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, val_business_id, des_profile)), val_business_id, des_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY val_business_id, des_profile) AS first_at FROM fld_bizlgn.biz_lead_validation_old);
INSERT INTO fld_bizlgn.biz_run_approval (pk_row, pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at)
SELECT toUInt32(dense_rank() OVER (ORDER BY first_at, des_run_id, des_approval_type)), des_run_id, des_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at
FROM (SELECT *, min(inserted_at) OVER (PARTITION BY des_run_id, des_approval_type) AS first_at FROM fld_bizlgn.biz_run_approval_old);
INSERT INTO fld_bizlgn.biz_suppression_request (pk_row, val_business_id, des_place_id, des_phone, des_domain, des_reason, des_requested_by, inserted_at)
SELECT pk_row, val_business_id, des_place_id, des_phone, des_domain, des_reason, des_requested_by, inserted_at
FROM fld_bizlgn.biz_suppression_request_old;

-- 4. must return 26 (every table compared) and then no rows (same counts)
SELECT count()
FROM system.tables AS n
INNER JOIN system.tables AS o ON o.database = n.database AND o.name = concat(n.name, '_old')
WHERE n.database = 'fld_bizlgn';

SELECT n.name, o.total_rows AS old, n.total_rows AS new
FROM system.tables AS n
INNER JOIN system.tables AS o ON o.database = n.database AND o.name = concat(n.name, '_old')
WHERE n.database = 'fld_bizlgn' AND o.total_rows != n.total_rows;

-- 5. only after step 4
DROP TABLE fld_bizlgn.biz_cfg_profile_old;
DROP TABLE fld_bizlgn.biz_cfg_search_term_old;
DROP TABLE fld_bizlgn.biz_cfg_search_area_old;
DROP TABLE fld_bizlgn.biz_cfg_category_rule_old;
DROP TABLE fld_bizlgn.biz_cfg_title_rule_old;
DROP TABLE fld_bizlgn.biz_cfg_pool_signal_old;
DROP TABLE fld_bizlgn.biz_cfg_brand_old;
DROP TABLE fld_bizlgn.biz_cfg_shared_domain_old;
DROP TABLE fld_bizlgn.biz_cfg_name_stopword_old;
DROP TABLE fld_bizlgn.biz_cfg_page_priority_old;
DROP TABLE fld_bizlgn.biz_cfg_matching_rule_old;
DROP TABLE fld_bizlgn.biz_cfg_source_column_old;
DROP TABLE fld_bizlgn.biz_cfg_strategic_zone_old;
DROP TABLE fld_bizlgn.biz_cfg_scoring_rule_old;
DROP TABLE fld_bizlgn.biz_cfg_rating_band_old;
DROP TABLE fld_bizlgn.biz_cfg_validation_reason_old;
DROP TABLE fld_bizlgn.biz_cfg_category_of_interest_old;
DROP TABLE fld_bizlgn.biz_cfg_sales_owner_old;
DROP TABLE fld_bizlgn.biz_cfg_export_column_old;
DROP TABLE fld_bizlgn.biz_cfg_value_map_old;
DROP TABLE fld_bizlgn.biz_cfg_legal_form_old;
DROP TABLE fld_bizlgn.biz_cfg_control_set_old;
DROP TABLE fld_bizlgn.biz_cfg_run_parameter_old;
DROP TABLE fld_bizlgn.biz_lead_validation_old;
DROP TABLE fld_bizlgn.biz_run_approval_old;
DROP TABLE fld_bizlgn.biz_suppression_request_old;

-- 6. python leadgen.py dbt
