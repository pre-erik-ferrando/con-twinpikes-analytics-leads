-- 2026-12-10: one pk_row is one row. Intelek modifies and deletes the rows of the tables it edits in place,
-- so a pk_row shared by several rows would make one edit change all of them. Configuration: only the current
-- row of each record stays (the latest per pk_row, active or not; its earlier versions are dropped, kept
-- aside in *_old). Validation and approvals keep every row (one per decision), renumbered in order of
-- creation. Generated from ddl.py. Hand-run, one step at a time, with nobody writing from Intelek.
-- Then GRANT the ALTER UPDATE / ALTER DELETE lines of schemas/fld_bizlgn/grant_roles.sql.

-- 0. what will change: tables with a pk_row on several rows
SELECT * FROM (
    SELECT 'biz_cfg_profile' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_profile
    UNION ALL
    SELECT 'biz_cfg_search_term' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_search_term
    UNION ALL
    SELECT 'biz_cfg_search_area' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_search_area
    UNION ALL
    SELECT 'biz_cfg_category_rule' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_category_rule
    UNION ALL
    SELECT 'biz_cfg_title_rule' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_title_rule
    UNION ALL
    SELECT 'biz_cfg_pool_signal' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_pool_signal
    UNION ALL
    SELECT 'biz_cfg_brand' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_brand
    UNION ALL
    SELECT 'biz_cfg_shared_domain' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_shared_domain
    UNION ALL
    SELECT 'biz_cfg_name_stopword' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_name_stopword
    UNION ALL
    SELECT 'biz_cfg_page_priority' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_page_priority
    UNION ALL
    SELECT 'biz_cfg_matching_rule' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_matching_rule
    UNION ALL
    SELECT 'biz_cfg_source_column' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_source_column
    UNION ALL
    SELECT 'biz_cfg_strategic_zone' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_strategic_zone
    UNION ALL
    SELECT 'biz_cfg_scoring_rule' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_scoring_rule
    UNION ALL
    SELECT 'biz_cfg_rating_band' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_rating_band
    UNION ALL
    SELECT 'biz_cfg_validation_reason' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_validation_reason
    UNION ALL
    SELECT 'biz_cfg_category_of_interest' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_category_of_interest
    UNION ALL
    SELECT 'biz_cfg_sales_owner' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_sales_owner
    UNION ALL
    SELECT 'biz_cfg_export_column' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_export_column
    UNION ALL
    SELECT 'biz_cfg_value_map' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_value_map
    UNION ALL
    SELECT 'biz_cfg_legal_form' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_legal_form
    UNION ALL
    SELECT 'biz_cfg_control_set' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_control_set
    UNION ALL
    SELECT 'biz_cfg_run_parameter' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_cfg_run_parameter
    UNION ALL
    SELECT 'biz_lead_validation' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_lead_validation
    UNION ALL
    SELECT 'biz_run_approval' AS table_name, count() AS n_rows, uniqExact(pk_row) AS n_pk_row FROM fld_bizlgn.biz_run_approval
) WHERE n_rows > n_pk_row ORDER BY table_name;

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
    fld_bizlgn.biz_run_approval TO fld_bizlgn.biz_run_approval_old;

-- 2. python leadgen.py init   (creates them again, empty, with their _current views)

-- 3. configuration: the current row of each pk_row
INSERT INTO fld_bizlgn.biz_cfg_profile (pk_row, pk_country, pk_profile_code, des_label, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_profile_code, (inserted_at, updated_by)), argMax(des_label, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_profile_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_search_term (pk_row, pk_country, pk_language, pk_profile, pk_term, val_preselected, val_priority, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_language, (inserted_at, updated_by)), argMax(pk_profile, (inserted_at, updated_by)), argMax(pk_term, (inserted_at, updated_by)), argMax(val_preselected, (inserted_at, updated_by)), argMax(val_priority, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_search_term_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_search_area (pk_row, pk_country, pk_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_area_id, (inserted_at, updated_by)), argMax(des_parent_area_id, (inserted_at, updated_by)), argMax(des_level, (inserted_at, updated_by)), argMax(des_subregion_type, (inserted_at, updated_by)), argMax(des_admin_code, (inserted_at, updated_by)), argMax(des_area_name, (inserted_at, updated_by)), argMax(des_region_name, (inserted_at, updated_by)), argMax(des_default_language, (inserted_at, updated_by)), argMax(des_actor_fields, (inserted_at, updated_by)), argMax(val_priority, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_search_area_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_category_rule (pk_row, pk_country, pk_language, pk_profile, des_category, pk_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_language, (inserted_at, updated_by)), argMax(pk_profile, (inserted_at, updated_by)), argMax(des_category, (inserted_at, updated_by)), argMax(pk_category_normalized, (inserted_at, updated_by)), argMax(des_classification, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_category_rule_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_title_rule (pk_row, pk_country, pk_profile, des_pattern, pk_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_profile, (inserted_at, updated_by)), argMax(des_pattern, (inserted_at, updated_by)), argMax(pk_pattern_normalized, (inserted_at, updated_by)), argMax(des_match_type, (inserted_at, updated_by)), argMax(des_rule_class, (inserted_at, updated_by)), argMax(des_reason_code, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_title_rule_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_pool_signal (pk_row, pk_country, pk_language, pk_profile, pk_stem, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_language, (inserted_at, updated_by)), argMax(pk_profile, (inserted_at, updated_by)), argMax(pk_stem, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_pool_signal_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_brand (pk_row, pk_country, pk_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_brand, (inserted_at, updated_by)), argMax(des_owner, (inserted_at, updated_by)), argMax(val_brand_group, (inserted_at, updated_by)), argMax(des_aliases, (inserted_at, updated_by)), argMax(des_disambiguation_note, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_brand_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_shared_domain (pk_row, des_country, pk_domain, des_kind, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(des_country, (inserted_at, updated_by)), argMax(pk_domain, (inserted_at, updated_by)), argMax(des_kind, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_shared_domain_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_name_stopword (pk_row, pk_country, pk_language, pk_word, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_language, (inserted_at, updated_by)), argMax(pk_word, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_name_stopword_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_page_priority (pk_row, des_country, pk_pattern, val_priority, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(des_country, (inserted_at, updated_by)), argMax(pk_pattern, (inserted_at, updated_by)), argMax(val_priority, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_page_priority_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_matching_rule (pk_row, pk_country, pk_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_signal, (inserted_at, updated_by)), argMax(des_strength, (inserted_at, updated_by)), argMax(val_threshold, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_matching_rule_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_source_column (pk_row, des_country, pk_source_system, des_entity, des_subsidiary_code, pk_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(des_country, (inserted_at, updated_by)), argMax(pk_source_system, (inserted_at, updated_by)), argMax(des_entity, (inserted_at, updated_by)), argMax(des_subsidiary_code, (inserted_at, updated_by)), argMax(pk_source_column, (inserted_at, updated_by)), argMax(des_target_column, (inserted_at, updated_by)), argMax(des_transform, (inserted_at, updated_by)), argMax(des_value_map, (inserted_at, updated_by)), argMax(des_coordinate_precision, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_source_column_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_strategic_zone (pk_row, pk_country, pk_admin_level, pk_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_admin_level, (inserted_at, updated_by)), argMax(pk_admin_code, (inserted_at, updated_by)), argMax(des_admin_name, (inserted_at, updated_by)), argMax(des_quadrant, (inserted_at, updated_by)), argMax(imp_market_eur, (inserted_at, updated_by)), argMax(val_fluidra_share, (inserted_at, updated_by)), argMax(des_model_version, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_strategic_zone_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_scoring_rule (pk_row, pk_country, pk_profile, pk_factor, pk_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_profile, (inserted_at, updated_by)), argMax(pk_factor, (inserted_at, updated_by)), argMax(pk_bucket_code, (inserted_at, updated_by)), argMax(des_bucket_description, (inserted_at, updated_by)), argMax(val_points, (inserted_at, updated_by)), argMax(val_sort_order, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_scoring_rule_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_rating_band (pk_row, pk_country, pk_rating, val_min_score, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_rating, (inserted_at, updated_by)), argMax(val_min_score, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_rating_band_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_validation_reason (pk_row, des_country, pk_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(des_country, (inserted_at, updated_by)), argMax(pk_reason_code, (inserted_at, updated_by)), argMax(des_label, (inserted_at, updated_by)), argMax(val_requires_customer_code, (inserted_at, updated_by)), argMax(val_requires_duplicate_of, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_validation_reason_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_category_of_interest (pk_row, pk_country, pk_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_rule_order, (inserted_at, updated_by)), argMax(des_offering, (inserted_at, updated_by)), argMax(des_company_type, (inserted_at, updated_by)), argMax(des_pool_focus, (inserted_at, updated_by)), argMax(des_category_of_interest, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_category_of_interest_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_sales_owner (pk_row, pk_country, pk_subregion_code, des_owner_first_name, des_owner_last_name, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_subregion_code, (inserted_at, updated_by)), argMax(des_owner_first_name, (inserted_at, updated_by)), argMax(des_owner_last_name, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_sales_owner_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_export_column (pk_row, pk_country, pk_target, pk_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_target, (inserted_at, updated_by)), argMax(pk_column_order, (inserted_at, updated_by)), argMax(des_column_name, (inserted_at, updated_by)), argMax(des_source_kind, (inserted_at, updated_by)), argMax(des_source_value, (inserted_at, updated_by)), argMax(des_source_field, (inserted_at, updated_by)), argMax(des_default_value, (inserted_at, updated_by)), argMax(des_format, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_export_column_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_value_map (pk_row, pk_country, pk_map_name, pk_source_value, des_target_value, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_map_name, (inserted_at, updated_by)), argMax(pk_source_value, (inserted_at, updated_by)), argMax(des_target_value, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_value_map_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_legal_form (pk_row, pk_country, pk_form_normalized, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_form_normalized, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_legal_form_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_control_set (pk_row, pk_country, pk_source, pk_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_source, (inserted_at, updated_by)), argMax(pk_name, (inserted_at, updated_by)), argMax(des_domain, (inserted_at, updated_by)), argMax(des_phone, (inserted_at, updated_by)), argMax(des_expected, (inserted_at, updated_by)), argMax(des_expected_reason, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_control_set_old GROUP BY pk_row;
INSERT INTO fld_bizlgn.biz_cfg_run_parameter (pk_row, pk_country, pk_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at)
SELECT pk_row, argMax(pk_country, (inserted_at, updated_by)), argMax(pk_parameter, (inserted_at, updated_by)), argMax(des_value, (inserted_at, updated_by)), argMax(des_value_type, (inserted_at, updated_by)), argMax(des_unit, (inserted_at, updated_by)), argMax(des_notes, (inserted_at, updated_by)), argMax(val_active, (inserted_at, updated_by)), argMax(updated_by, (inserted_at, updated_by)), max(inserted_at)
FROM fld_bizlgn.biz_cfg_run_parameter_old GROUP BY pk_row;

-- 4. validation and approvals: every row, its own pk_row in order of creation
INSERT INTO fld_bizlgn.biz_lead_validation (pk_row, pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_row)), pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at
FROM fld_bizlgn.biz_lead_validation_old;
INSERT INTO fld_bizlgn.biz_run_approval (pk_row, pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at)
SELECT toUInt32(row_number() OVER (ORDER BY inserted_at, pk_row)), pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at
FROM fld_bizlgn.biz_run_approval_old;

-- 5. check (step 0 again: no rows), then drop the copies
-- DROP TABLE fld_bizlgn.biz_cfg_profile_old;
-- DROP TABLE fld_bizlgn.biz_cfg_search_term_old;
-- DROP TABLE fld_bizlgn.biz_cfg_search_area_old;
-- DROP TABLE fld_bizlgn.biz_cfg_category_rule_old;
-- DROP TABLE fld_bizlgn.biz_cfg_title_rule_old;
-- DROP TABLE fld_bizlgn.biz_cfg_pool_signal_old;
-- DROP TABLE fld_bizlgn.biz_cfg_brand_old;
-- DROP TABLE fld_bizlgn.biz_cfg_shared_domain_old;
-- DROP TABLE fld_bizlgn.biz_cfg_name_stopword_old;
-- DROP TABLE fld_bizlgn.biz_cfg_page_priority_old;
-- DROP TABLE fld_bizlgn.biz_cfg_matching_rule_old;
-- DROP TABLE fld_bizlgn.biz_cfg_source_column_old;
-- DROP TABLE fld_bizlgn.biz_cfg_strategic_zone_old;
-- DROP TABLE fld_bizlgn.biz_cfg_scoring_rule_old;
-- DROP TABLE fld_bizlgn.biz_cfg_rating_band_old;
-- DROP TABLE fld_bizlgn.biz_cfg_validation_reason_old;
-- DROP TABLE fld_bizlgn.biz_cfg_category_of_interest_old;
-- DROP TABLE fld_bizlgn.biz_cfg_sales_owner_old;
-- DROP TABLE fld_bizlgn.biz_cfg_export_column_old;
-- DROP TABLE fld_bizlgn.biz_cfg_value_map_old;
-- DROP TABLE fld_bizlgn.biz_cfg_legal_form_old;
-- DROP TABLE fld_bizlgn.biz_cfg_control_set_old;
-- DROP TABLE fld_bizlgn.biz_cfg_run_parameter_old;
-- DROP TABLE fld_bizlgn.biz_lead_validation_old;
-- DROP TABLE fld_bizlgn.biz_run_approval_old;
