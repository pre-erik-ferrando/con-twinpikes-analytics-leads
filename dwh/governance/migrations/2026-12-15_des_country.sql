-- 2026-12-15: country is des_country in every table Intelek reads or writes (the client's request): the config
-- tables called it pk_country because it is part of their key. Intelek's charts on these tables must use the new
-- name (and lgn_v_coverage: pk_country -> des_country). Hand-run, in order.

-- 1. the rename (19 tables)
ALTER TABLE fld_bizlgn.biz_cfg_profile RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_search_term RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_search_area RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_category_rule RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_title_rule RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_pool_signal RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_brand RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_name_stopword RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_matching_rule RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_strategic_zone RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_scoring_rule RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_rating_band RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_category_of_interest RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_sales_owner RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_export_column RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_value_map RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_legal_form RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_control_set RENAME COLUMN IF EXISTS pk_country TO des_country;
ALTER TABLE fld_bizlgn.biz_cfg_run_parameter RENAME COLUMN IF EXISTS pk_country TO des_country;

-- 2. their _current views, rebuilt from ddl.py (they named pk_country); every writeback view too, so it lists
--    the columns added today
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_profile_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_profile_code, (src.inserted_at, src.updated_by)) AS pk_profile_code,
    argMax(src.des_label, (src.inserted_at, src.updated_by)) AS des_label,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_profile AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_search_term_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_language, (src.inserted_at, src.updated_by)) AS pk_language,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by)) AS pk_profile,
    argMax(src.pk_term, (src.inserted_at, src.updated_by)) AS pk_term,
    argMax(src.val_preselected, (src.inserted_at, src.updated_by)) AS val_preselected,
    argMax(src.val_priority, (src.inserted_at, src.updated_by)) AS val_priority,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_search_term AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_search_area_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_area_id, (src.inserted_at, src.updated_by)) AS pk_area_id,
    argMax(src.des_parent_area_id, (src.inserted_at, src.updated_by)) AS des_parent_area_id,
    argMax(src.des_level, (src.inserted_at, src.updated_by)) AS des_level,
    argMax(src.des_admin_code, (src.inserted_at, src.updated_by)) AS des_admin_code,
    argMax(src.des_area_name, (src.inserted_at, src.updated_by)) AS des_area_name,
    argMax(src.des_region_name, (src.inserted_at, src.updated_by)) AS des_region_name,
    argMax(src.des_default_language, (src.inserted_at, src.updated_by)) AS des_default_language,
    argMax(src.des_actor_fields, (src.inserted_at, src.updated_by)) AS des_actor_fields,
    argMax(src.val_priority, (src.inserted_at, src.updated_by)) AS val_priority,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_search_area AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_category_rule_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_language, (src.inserted_at, src.updated_by)) AS pk_language,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by)) AS pk_profile,
    argMax(src.des_category, (src.inserted_at, src.updated_by)) AS des_category,
    argMax(src.pk_category_normalized, (src.inserted_at, src.updated_by)) AS pk_category_normalized,
    argMax(src.des_classification, (src.inserted_at, src.updated_by)) AS des_classification,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_category_rule AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_title_rule_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by)) AS pk_profile,
    argMax(src.des_pattern, (src.inserted_at, src.updated_by)) AS des_pattern,
    argMax(src.pk_pattern_normalized, (src.inserted_at, src.updated_by)) AS pk_pattern_normalized,
    argMax(src.des_match_type, (src.inserted_at, src.updated_by)) AS des_match_type,
    argMax(src.des_rule_class, (src.inserted_at, src.updated_by)) AS des_rule_class,
    argMax(src.des_reason_code, (src.inserted_at, src.updated_by)) AS des_reason_code,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_title_rule AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_pool_signal_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_language, (src.inserted_at, src.updated_by)) AS pk_language,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by)) AS pk_profile,
    argMax(src.pk_stem, (src.inserted_at, src.updated_by)) AS pk_stem,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_pool_signal AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_brand_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_brand, (src.inserted_at, src.updated_by)) AS pk_brand,
    argMax(src.des_owner, (src.inserted_at, src.updated_by)) AS des_owner,
    argMax(src.val_brand_group, (src.inserted_at, src.updated_by)) AS val_brand_group,
    argMax(src.des_aliases, (src.inserted_at, src.updated_by)) AS des_aliases,
    argMax(src.des_disambiguation_note, (src.inserted_at, src.updated_by)) AS des_disambiguation_note,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_brand AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_shared_domain_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_domain, (src.inserted_at, src.updated_by)) AS pk_domain,
    argMax(src.des_kind, (src.inserted_at, src.updated_by)) AS des_kind,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_shared_domain AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_name_stopword_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_language, (src.inserted_at, src.updated_by)) AS pk_language,
    argMax(src.pk_word, (src.inserted_at, src.updated_by)) AS pk_word,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_name_stopword AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_page_priority_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_pattern, (src.inserted_at, src.updated_by)) AS pk_pattern,
    argMax(src.val_priority, (src.inserted_at, src.updated_by)) AS val_priority,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_page_priority AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_matching_rule_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_signal, (src.inserted_at, src.updated_by)) AS pk_signal,
    argMax(src.des_strength, (src.inserted_at, src.updated_by)) AS des_strength,
    argMax(src.val_threshold, (src.inserted_at, src.updated_by)) AS val_threshold,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_matching_rule AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_source_column_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_source_system, (src.inserted_at, src.updated_by)) AS pk_source_system,
    argMax(src.des_entity, (src.inserted_at, src.updated_by)) AS des_entity,
    argMax(src.des_subsidiary_code, (src.inserted_at, src.updated_by)) AS des_subsidiary_code,
    argMax(src.pk_source_column, (src.inserted_at, src.updated_by)) AS pk_source_column,
    argMax(src.des_target_column, (src.inserted_at, src.updated_by)) AS des_target_column,
    argMax(src.des_transform, (src.inserted_at, src.updated_by)) AS des_transform,
    argMax(src.des_value_map, (src.inserted_at, src.updated_by)) AS des_value_map,
    argMax(src.des_coordinate_precision, (src.inserted_at, src.updated_by)) AS des_coordinate_precision,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_source_column AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_strategic_zone_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_admin_level, (src.inserted_at, src.updated_by)) AS pk_admin_level,
    argMax(src.pk_admin_code, (src.inserted_at, src.updated_by)) AS pk_admin_code,
    argMax(src.des_admin_name, (src.inserted_at, src.updated_by)) AS des_admin_name,
    argMax(src.des_quadrant, (src.inserted_at, src.updated_by)) AS des_quadrant,
    argMax(src.imp_market_eur, (src.inserted_at, src.updated_by)) AS imp_market_eur,
    argMax(src.val_fluidra_share, (src.inserted_at, src.updated_by)) AS val_fluidra_share,
    argMax(src.des_model_version, (src.inserted_at, src.updated_by)) AS des_model_version,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_strategic_zone AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_scoring_rule_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by)) AS pk_profile,
    argMax(src.pk_factor, (src.inserted_at, src.updated_by)) AS pk_factor,
    argMax(src.pk_bucket_code, (src.inserted_at, src.updated_by)) AS pk_bucket_code,
    argMax(src.des_bucket_description, (src.inserted_at, src.updated_by)) AS des_bucket_description,
    argMax(src.val_points, (src.inserted_at, src.updated_by)) AS val_points,
    argMax(src.val_sort_order, (src.inserted_at, src.updated_by)) AS val_sort_order,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_scoring_rule AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_rating_band_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_rating, (src.inserted_at, src.updated_by)) AS pk_rating,
    argMax(src.val_min_score, (src.inserted_at, src.updated_by)) AS val_min_score,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_rating_band AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_validation_reason_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_reason_code, (src.inserted_at, src.updated_by)) AS pk_reason_code,
    argMax(src.des_label, (src.inserted_at, src.updated_by)) AS des_label,
    argMax(src.val_requires_customer_code, (src.inserted_at, src.updated_by)) AS val_requires_customer_code,
    argMax(src.val_requires_duplicate_of, (src.inserted_at, src.updated_by)) AS val_requires_duplicate_of,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_validation_reason AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_category_of_interest_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_rule_order, (src.inserted_at, src.updated_by)) AS pk_rule_order,
    argMax(src.des_offering, (src.inserted_at, src.updated_by)) AS des_offering,
    argMax(src.des_company_type, (src.inserted_at, src.updated_by)) AS des_company_type,
    argMax(src.des_pool_focus, (src.inserted_at, src.updated_by)) AS des_pool_focus,
    argMax(src.des_category_of_interest, (src.inserted_at, src.updated_by)) AS des_category_of_interest,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_category_of_interest AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_sales_owner_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_subregion_code, (src.inserted_at, src.updated_by)) AS pk_subregion_code,
    argMax(src.des_owner_first_name, (src.inserted_at, src.updated_by)) AS des_owner_first_name,
    argMax(src.des_owner_last_name, (src.inserted_at, src.updated_by)) AS des_owner_last_name,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_sales_owner AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_export_column_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_target, (src.inserted_at, src.updated_by)) AS pk_target,
    argMax(src.pk_column_order, (src.inserted_at, src.updated_by)) AS pk_column_order,
    argMax(src.des_column_name, (src.inserted_at, src.updated_by)) AS des_column_name,
    argMax(src.des_source_kind, (src.inserted_at, src.updated_by)) AS des_source_kind,
    argMax(src.des_source_value, (src.inserted_at, src.updated_by)) AS des_source_value,
    argMax(src.des_source_field, (src.inserted_at, src.updated_by)) AS des_source_field,
    argMax(src.des_default_value, (src.inserted_at, src.updated_by)) AS des_default_value,
    argMax(src.des_format, (src.inserted_at, src.updated_by)) AS des_format,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_export_column AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_value_map_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_map_name, (src.inserted_at, src.updated_by)) AS pk_map_name,
    argMax(src.pk_source_value, (src.inserted_at, src.updated_by)) AS pk_source_value,
    argMax(src.des_target_value, (src.inserted_at, src.updated_by)) AS des_target_value,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_value_map AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_legal_form_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_form_normalized, (src.inserted_at, src.updated_by)) AS pk_form_normalized,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_legal_form AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_control_set_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_source, (src.inserted_at, src.updated_by)) AS pk_source,
    argMax(src.pk_name, (src.inserted_at, src.updated_by)) AS pk_name,
    argMax(src.des_domain, (src.inserted_at, src.updated_by)) AS des_domain,
    argMax(src.des_phone, (src.inserted_at, src.updated_by)) AS des_phone,
    argMax(src.des_expected, (src.inserted_at, src.updated_by)) AS des_expected,
    argMax(src.des_expected_reason, (src.inserted_at, src.updated_by)) AS des_expected_reason,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_control_set AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_cfg_run_parameter_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.des_country, (src.inserted_at, src.updated_by)) AS des_country,
    argMax(src.pk_parameter, (src.inserted_at, src.updated_by)) AS pk_parameter,
    argMax(src.des_value, (src.inserted_at, src.updated_by)) AS des_value,
    argMax(src.des_value_type, (src.inserted_at, src.updated_by)) AS des_value_type,
    argMax(src.des_unit, (src.inserted_at, src.updated_by)) AS des_unit,
    argMax(src.des_notes, (src.inserted_at, src.updated_by)) AS des_notes,
    argMax(src.val_active, (src.inserted_at, src.updated_by)) AS val_active,
    argMax(src.updated_by, (src.inserted_at, src.updated_by)) AS updated_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_cfg_run_parameter AS src
GROUP BY src.pk_row
HAVING val_active = 1;
CREATE OR REPLACE VIEW fld_bizlgn.biz_lead_validation_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.pk_business_id, (src.inserted_at, src.des_reviewed_by)) AS pk_business_id,
    argMax(src.des_name, (src.inserted_at, src.des_reviewed_by)) AS des_name,
    argMax(src.des_phone, (src.inserted_at, src.des_reviewed_by)) AS des_phone,
    argMax(src.des_website, (src.inserted_at, src.des_reviewed_by)) AS des_website,
    argMax(src.des_region, (src.inserted_at, src.des_reviewed_by)) AS des_region,
    argMax(src.des_subregion, (src.inserted_at, src.des_reviewed_by)) AS des_subregion,
    argMax(src.pk_profile, (src.inserted_at, src.des_reviewed_by)) AS pk_profile,
    argMax(src.des_country, (src.inserted_at, src.des_reviewed_by)) AS des_country,
    argMax(src.des_run_id, (src.inserted_at, src.des_reviewed_by)) AS des_run_id,
    argMax(src.des_capture_batch_id, (src.inserted_at, src.des_reviewed_by)) AS des_capture_batch_id,
    argMax(src.dt_captured_at, (src.inserted_at, src.des_reviewed_by)) AS dt_captured_at,
    argMax(src.des_decision, (src.inserted_at, src.des_reviewed_by)) AS des_decision,
    argMax(src.des_exclusion_reason, (src.inserted_at, src.des_reviewed_by)) AS des_exclusion_reason,
    argMax(src.des_subsidiary_code, (src.inserted_at, src.des_reviewed_by)) AS des_subsidiary_code,
    argMax(src.des_customer_code, (src.inserted_at, src.des_reviewed_by)) AS des_customer_code,
    argMax(src.val_duplicate_of, (src.inserted_at, src.des_reviewed_by)) AS val_duplicate_of,
    argMax(src.des_comment, (src.inserted_at, src.des_reviewed_by)) AS des_comment,
    argMax(src.des_approval_scope, (src.inserted_at, src.des_reviewed_by)) AS des_approval_scope,
    argMax(src.des_active_filter, (src.inserted_at, src.des_reviewed_by)) AS des_active_filter,
    argMax(src.val_enrich, (src.inserted_at, src.des_reviewed_by)) AS val_enrich,
    argMax(src.des_reviewed_by, (src.inserted_at, src.des_reviewed_by)) AS des_reviewed_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_lead_validation AS src
GROUP BY src.pk_row;
CREATE OR REPLACE VIEW fld_bizlgn.biz_run_approval_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.pk_run_id, (src.inserted_at, src.des_approved_by)) AS pk_run_id,
    argMax(src.pk_approval_type, (src.inserted_at, src.des_approved_by)) AS pk_approval_type,
    argMax(src.imp_approved_amount_usd, (src.inserted_at, src.des_approved_by)) AS imp_approved_amount_usd,
    argMax(src.des_comment, (src.inserted_at, src.des_approved_by)) AS des_comment,
    argMax(src.des_approved_by, (src.inserted_at, src.des_approved_by)) AS des_approved_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_run_approval AS src
GROUP BY src.pk_row;
CREATE OR REPLACE VIEW fld_bizlgn.biz_suppression_request_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.val_business_id, (src.inserted_at, src.des_requested_by)) AS val_business_id,
    argMax(src.des_place_id, (src.inserted_at, src.des_requested_by)) AS des_place_id,
    argMax(src.des_phone, (src.inserted_at, src.des_requested_by)) AS des_phone,
    argMax(src.des_domain, (src.inserted_at, src.des_requested_by)) AS des_domain,
    argMax(src.des_reason, (src.inserted_at, src.des_requested_by)) AS des_reason,
    argMax(src.des_requested_by, (src.inserted_at, src.des_requested_by)) AS des_requested_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_suppression_request AS src
GROUP BY src.pk_row;
CREATE OR REPLACE VIEW fld_bizlgn.biz_run_request_current AS
SELECT
    src.pk_row AS pk_row,
    argMax(src.pk_request_id, (src.inserted_at, src.des_requested_by)) AS pk_request_id,
    argMax(src.des_run_type, (src.inserted_at, src.des_requested_by)) AS des_run_type,
    argMax(src.des_country, (src.inserted_at, src.des_requested_by)) AS des_country,
    argMax(src.des_profile, (src.inserted_at, src.des_requested_by)) AS des_profile,
    argMax(src.des_search_terms, (src.inserted_at, src.des_requested_by)) AS des_search_terms,
    argMax(src.des_area_ids, (src.inserted_at, src.des_requested_by)) AS des_area_ids,
    argMax(src.val_max_places_per_search, (src.inserted_at, src.des_requested_by)) AS val_max_places_per_search,
    argMax(src.val_subdivide, (src.inserted_at, src.des_requested_by)) AS val_subdivide,
    argMax(src.des_llm_mode, (src.inserted_at, src.des_requested_by)) AS des_llm_mode,
    argMax(src.des_requested_by, (src.inserted_at, src.des_requested_by)) AS des_requested_by,
    max(src.inserted_at) AS inserted_at
FROM fld_bizlgn.biz_run_request AS src
GROUP BY src.pk_row;

-- 3. check: must return 0 rows (no pk_country left)
SELECT table FROM system.columns WHERE database = 'fld_bizlgn' AND name = 'pk_country';
-- if system.columns is not allowed: SELECT des_country FROM fld_bizlgn.biz_cfg_search_term LIMIT 1;

-- 4. python leadgen.py dbt; in Intelek, change pk_country to des_country in every chart that uses it.
