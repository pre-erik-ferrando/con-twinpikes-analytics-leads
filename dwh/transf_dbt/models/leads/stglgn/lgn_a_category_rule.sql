{{ config(materialized='view') }}
-- Current classification of Google categories (biz_cfg_category_rule).
SELECT
    argMax(src.pk_country, (src.inserted_at, src.updated_by))                                                        AS country,
    argMax(src.pk_language, (src.inserted_at, src.updated_by))                                                       AS language,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by))                                                        AS profile,
    argMax(src.pk_category_normalized, (src.inserted_at, src.updated_by))                                            AS category_normalized,
    argMax(toString(src.des_classification), (src.inserted_at, src.updated_by))     AS classification,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_category_rule') }} AS src
GROUP BY src.pk_country, src.pk_language, src.pk_profile, src.pk_category_normalized
HAVING is_active = 1
