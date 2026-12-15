{{ config(materialized='view') }}
-- Current exclusions by name (biz_cfg_title_rule): last row per key, active only.
SELECT
    argMax(src.des_country, (src.inserted_at, src.updated_by))                                                        AS country,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by))                                                        AS profile,
    argMax(src.pk_pattern_normalized, (src.inserted_at, src.updated_by))                                             AS pattern_normalized,
    argMax(src.des_pattern, (src.inserted_at, src.updated_by))            AS pattern,
    argMax(toString(src.des_match_type), (src.inserted_at, src.updated_by))         AS match_type,
    argMax(toString(src.des_rule_class), (src.inserted_at, src.updated_by))         AS rule_class,
    argMax(toString(src.des_reason_code), (src.inserted_at, src.updated_by))        AS reason_code,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_title_rule') }} AS src
GROUP BY src.des_country, src.pk_profile, src.pk_pattern_normalized
HAVING is_active = 1
