-- 2026-12-02: the tables Intelek edits and writes, back to the contract of Annex A of definition v3.3
-- (DT.2: "El contrato de cada tabla (clave natural, columnas, tipos y valores permitidos) está en el anexo A").
-- Hand-run, with no run in progress. Every row is copied with its history (inserted_at, updated_by, active).
--   - biz_cfg_word_list -> biz_cfg_name_stopword, biz_cfg_legal_form, biz_cfg_pool_signal, biz_cfg_shared_domain,
--     biz_cfg_page_priority (undoes 2026-11-23_word_list.sql).
--   - Closed domains typed Enum8; keys as the annex (shared_domain, page_priority, validation_reason and
--     source_column without country: pk_country -> des_country there; export_column and value_map with country
--     in the annex's position); validation_reason without applies_to_profiles; run_parameter.value not null;
--     biz_run_request.request_id UUID and max_places_per_search not null.
--   A key or type change needs a new table: each one is moved aside, created again by init, and refilled.

-- ============================================================ 1. move aside the tables that change
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_search_area_current;
RENAME TABLE fld_bizlgn.biz_cfg_search_area TO fld_bizlgn.biz_cfg_search_area_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_category_rule_current;
RENAME TABLE fld_bizlgn.biz_cfg_category_rule TO fld_bizlgn.biz_cfg_category_rule_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_title_rule_current;
RENAME TABLE fld_bizlgn.biz_cfg_title_rule TO fld_bizlgn.biz_cfg_title_rule_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_brand_current;
RENAME TABLE fld_bizlgn.biz_cfg_brand TO fld_bizlgn.biz_cfg_brand_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_matching_rule_current;
RENAME TABLE fld_bizlgn.biz_cfg_matching_rule TO fld_bizlgn.biz_cfg_matching_rule_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_source_column_current;
RENAME TABLE fld_bizlgn.biz_cfg_source_column TO fld_bizlgn.biz_cfg_source_column_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_strategic_zone_current;
RENAME TABLE fld_bizlgn.biz_cfg_strategic_zone TO fld_bizlgn.biz_cfg_strategic_zone_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_scoring_rule_current;
RENAME TABLE fld_bizlgn.biz_cfg_scoring_rule TO fld_bizlgn.biz_cfg_scoring_rule_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_rating_band_current;
RENAME TABLE fld_bizlgn.biz_cfg_rating_band TO fld_bizlgn.biz_cfg_rating_band_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_validation_reason_current;
RENAME TABLE fld_bizlgn.biz_cfg_validation_reason TO fld_bizlgn.biz_cfg_validation_reason_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_category_of_interest_current;
RENAME TABLE fld_bizlgn.biz_cfg_category_of_interest TO fld_bizlgn.biz_cfg_category_of_interest_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_export_column_current;
RENAME TABLE fld_bizlgn.biz_cfg_export_column TO fld_bizlgn.biz_cfg_export_column_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_value_map_current;
RENAME TABLE fld_bizlgn.biz_cfg_value_map TO fld_bizlgn.biz_cfg_value_map_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_control_set_current;
RENAME TABLE fld_bizlgn.biz_cfg_control_set TO fld_bizlgn.biz_cfg_control_set_old;
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_run_parameter_current;
RENAME TABLE fld_bizlgn.biz_cfg_run_parameter TO fld_bizlgn.biz_cfg_run_parameter_old;
RENAME TABLE fld_bizlgn.biz_lead_validation TO fld_bizlgn.biz_lead_validation_old;
RENAME TABLE fld_bizlgn.biz_run_approval TO fld_bizlgn.biz_run_approval_old;
RENAME TABLE fld_bizlgn.biz_run_request TO fld_bizlgn.biz_run_request_old;

-- ============================================================ 2. python leadgen.py init   (creates the tables and their views)

-- ============================================================ 3. copy the rows
INSERT INTO fld_bizlgn.biz_cfg_name_stopword (pk_country, pk_language, pk_word, val_active, updated_by, inserted_at)
SELECT pk_country, pk_language, pk_value, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_word_list WHERE pk_list_name = 'NAME_STOPWORD';
INSERT INTO fld_bizlgn.biz_cfg_legal_form (pk_country, pk_form_normalized, val_active, updated_by, inserted_at)
SELECT pk_country, pk_value, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_word_list WHERE pk_list_name = 'LEGAL_FORM';
INSERT INTO fld_bizlgn.biz_cfg_pool_signal (pk_country, pk_language, pk_profile, pk_stem, val_active, updated_by, inserted_at)
SELECT pk_country, pk_language, pk_profile, pk_value, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_word_list WHERE pk_list_name = 'POOL_SIGNAL';
INSERT INTO fld_bizlgn.biz_cfg_shared_domain (des_country, pk_domain, des_kind, val_active, updated_by, inserted_at)
SELECT pk_country, pk_value, des_kind, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_word_list WHERE pk_list_name = 'SHARED_DOMAIN';
INSERT INTO fld_bizlgn.biz_cfg_page_priority (des_country, pk_pattern, val_priority, val_active, updated_by, inserted_at)
SELECT pk_country, pk_value, coalesce(val_priority, 100), val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_word_list WHERE pk_list_name = 'PAGE_PRIORITY';

INSERT INTO fld_bizlgn.biz_cfg_search_area (pk_country, pk_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at)
SELECT pk_country, pk_area_id, des_parent_area_id, des_level, des_subregion_type, des_admin_code, des_area_name, des_region_name, des_default_language, des_actor_fields, val_priority, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_search_area_old;
INSERT INTO fld_bizlgn.biz_cfg_category_rule (pk_country, pk_language, pk_profile, des_category, pk_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at)
SELECT pk_country, pk_language, pk_profile, des_category, pk_category_normalized, des_classification, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_category_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_title_rule (pk_country, pk_profile, des_pattern, pk_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at)
SELECT pk_country, pk_profile, des_pattern, pk_pattern_normalized, des_match_type, des_rule_class, des_reason_code, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_title_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_brand (pk_country, pk_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at)
SELECT pk_country, pk_brand, des_owner, val_brand_group, des_aliases, des_disambiguation_note, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_brand_old;
INSERT INTO fld_bizlgn.biz_cfg_matching_rule (pk_country, pk_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at)
SELECT pk_country, pk_signal, des_strength, val_threshold, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_matching_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_source_column (des_country, pk_source_system, des_entity, des_subsidiary_code, pk_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at)
SELECT pk_country, pk_source_system, des_entity, des_subsidiary_code, pk_source_column, des_target_column, des_transform, des_value_map, des_coordinate_precision, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_source_column_old
WHERE des_entity != 'COCKPIT_OUTCOME';      -- the cockpit's call results, removed in v3.3 (26 rows, not copied)
INSERT INTO fld_bizlgn.biz_cfg_strategic_zone (pk_country, pk_admin_level, pk_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at)
SELECT pk_country, pk_admin_level, pk_admin_code, des_admin_name, des_quadrant, imp_market_eur, val_fluidra_share, des_model_version, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_strategic_zone_old;
INSERT INTO fld_bizlgn.biz_cfg_scoring_rule (pk_country, pk_profile, pk_factor, pk_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at)
SELECT pk_country, pk_profile, pk_factor, pk_bucket_code, des_bucket_description, val_points, val_sort_order, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_scoring_rule_old;
INSERT INTO fld_bizlgn.biz_cfg_rating_band (pk_country, pk_rating, val_min_score, val_active, updated_by, inserted_at)
SELECT pk_country, pk_rating, val_min_score, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_rating_band_old;
INSERT INTO fld_bizlgn.biz_cfg_validation_reason (des_country, pk_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at)
SELECT pk_country, pk_reason_code, des_label, val_requires_customer_code, val_requires_duplicate_of, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_validation_reason_old;
INSERT INTO fld_bizlgn.biz_cfg_category_of_interest (pk_country, pk_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at)
SELECT pk_country, pk_rule_order, des_offering, des_company_type, des_pool_focus, des_category_of_interest, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_category_of_interest_old;
INSERT INTO fld_bizlgn.biz_cfg_export_column (pk_country, pk_target, pk_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at)
SELECT pk_country, pk_target, pk_column_order, des_column_name, des_source_kind, des_source_value, des_source_field, des_default_value, des_format, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_export_column_old;
INSERT INTO fld_bizlgn.biz_cfg_value_map (pk_country, pk_map_name, pk_source_value, des_target_value, val_active, updated_by, inserted_at)
SELECT pk_country, pk_map_name, pk_source_value, des_target_value, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_value_map_old;
INSERT INTO fld_bizlgn.biz_cfg_control_set (pk_country, pk_source, pk_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at)
SELECT pk_country, pk_source, pk_name, des_domain, des_phone, des_expected, des_expected_reason, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_control_set_old;
INSERT INTO fld_bizlgn.biz_cfg_run_parameter (pk_country, pk_parameter, des_value, des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at)
SELECT pk_country, pk_parameter, ifNull(des_value, ''), des_value_type, des_unit, des_notes, val_active, updated_by, inserted_at
FROM fld_bizlgn.biz_cfg_run_parameter_old;
INSERT INTO fld_bizlgn.biz_lead_validation (pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at)
SELECT pk_business_id, pk_profile, des_country, des_run_id, des_capture_batch_id, des_decision, des_exclusion_reason, des_subsidiary_code, des_customer_code, val_duplicate_of, des_comment, des_approval_scope, des_active_filter, des_reviewed_by, inserted_at
FROM fld_bizlgn.biz_lead_validation_old;
INSERT INTO fld_bizlgn.biz_run_approval (pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at)
SELECT pk_run_id, pk_approval_type, imp_approved_amount_usd, des_comment, des_approved_by, inserted_at
FROM fld_bizlgn.biz_run_approval_old;
INSERT INTO fld_bizlgn.biz_run_request (pk_request_id, des_run_type, des_country, des_profile, des_capture_batch_id, des_search_terms, des_area_ids, val_max_places_per_search, val_subdivide, des_llm_mode, val_max_leads, des_requested_by, inserted_at)
SELECT ifNull(toUUIDOrNull(pk_request_id), generateUUIDv4()), des_run_type, des_country, des_profile, des_capture_batch_id, des_search_terms, des_area_ids, ifNull(val_max_places_per_search, 0), val_subdivide, des_llm_mode, val_max_leads, des_requested_by, inserted_at
FROM fld_bizlgn.biz_run_request_old;

-- Check: the two numbers of each line are equal.
SELECT 'word lists', (SELECT count() FROM fld_bizlgn.biz_cfg_word_list),
       (SELECT count() FROM fld_bizlgn.biz_cfg_name_stopword) + (SELECT count() FROM fld_bizlgn.biz_cfg_legal_form)
       + (SELECT count() FROM fld_bizlgn.biz_cfg_pool_signal) + (SELECT count() FROM fld_bizlgn.biz_cfg_shared_domain)
       + (SELECT count() FROM fld_bizlgn.biz_cfg_page_priority);
SELECT 'biz_cfg_search_area', (SELECT count() FROM fld_bizlgn.biz_cfg_search_area_old), (SELECT count() FROM fld_bizlgn.biz_cfg_search_area);
SELECT 'biz_cfg_category_rule', (SELECT count() FROM fld_bizlgn.biz_cfg_category_rule_old), (SELECT count() FROM fld_bizlgn.biz_cfg_category_rule);
SELECT 'biz_cfg_title_rule', (SELECT count() FROM fld_bizlgn.biz_cfg_title_rule_old), (SELECT count() FROM fld_bizlgn.biz_cfg_title_rule);
SELECT 'biz_cfg_brand', (SELECT count() FROM fld_bizlgn.biz_cfg_brand_old), (SELECT count() FROM fld_bizlgn.biz_cfg_brand);
SELECT 'biz_cfg_matching_rule', (SELECT count() FROM fld_bizlgn.biz_cfg_matching_rule_old), (SELECT count() FROM fld_bizlgn.biz_cfg_matching_rule);
SELECT 'biz_cfg_source_column', (SELECT count() FROM fld_bizlgn.biz_cfg_source_column_old WHERE des_entity != 'COCKPIT_OUTCOME'), (SELECT count() FROM fld_bizlgn.biz_cfg_source_column);
SELECT 'biz_cfg_strategic_zone', (SELECT count() FROM fld_bizlgn.biz_cfg_strategic_zone_old), (SELECT count() FROM fld_bizlgn.biz_cfg_strategic_zone);
SELECT 'biz_cfg_scoring_rule', (SELECT count() FROM fld_bizlgn.biz_cfg_scoring_rule_old), (SELECT count() FROM fld_bizlgn.biz_cfg_scoring_rule);
SELECT 'biz_cfg_rating_band', (SELECT count() FROM fld_bizlgn.biz_cfg_rating_band_old), (SELECT count() FROM fld_bizlgn.biz_cfg_rating_band);
SELECT 'biz_cfg_validation_reason', (SELECT count() FROM fld_bizlgn.biz_cfg_validation_reason_old), (SELECT count() FROM fld_bizlgn.biz_cfg_validation_reason);
SELECT 'biz_cfg_category_of_interest', (SELECT count() FROM fld_bizlgn.biz_cfg_category_of_interest_old), (SELECT count() FROM fld_bizlgn.biz_cfg_category_of_interest);
SELECT 'biz_cfg_export_column', (SELECT count() FROM fld_bizlgn.biz_cfg_export_column_old), (SELECT count() FROM fld_bizlgn.biz_cfg_export_column);
SELECT 'biz_cfg_value_map', (SELECT count() FROM fld_bizlgn.biz_cfg_value_map_old), (SELECT count() FROM fld_bizlgn.biz_cfg_value_map);
SELECT 'biz_cfg_control_set', (SELECT count() FROM fld_bizlgn.biz_cfg_control_set_old), (SELECT count() FROM fld_bizlgn.biz_cfg_control_set);
SELECT 'biz_cfg_run_parameter', (SELECT count() FROM fld_bizlgn.biz_cfg_run_parameter_old), (SELECT count() FROM fld_bizlgn.biz_cfg_run_parameter);
SELECT 'biz_lead_validation', (SELECT count() FROM fld_bizlgn.biz_lead_validation_old), (SELECT count() FROM fld_bizlgn.biz_lead_validation);
SELECT 'biz_run_approval', (SELECT count() FROM fld_bizlgn.biz_run_approval_old), (SELECT count() FROM fld_bizlgn.biz_run_approval);
SELECT 'biz_run_request', (SELECT count() FROM fld_bizlgn.biz_run_request_old), (SELECT count() FROM fld_bizlgn.biz_run_request);

-- ============================================================ 4. python leadgen.py dbt, then drop the old tables
DROP VIEW IF EXISTS fld_bizlgn.biz_cfg_word_list_current;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_word_list;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_search_area_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_category_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_title_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_brand_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_matching_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_source_column_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_strategic_zone_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_scoring_rule_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_rating_band_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_validation_reason_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_category_of_interest_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_export_column_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_value_map_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_control_set_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_cfg_run_parameter_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_lead_validation_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_run_approval_old;
DROP TABLE IF EXISTS fld_bizlgn.biz_run_request_old;
