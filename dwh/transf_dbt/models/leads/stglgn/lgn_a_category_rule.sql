{{ config(materialized='view') }}
-- Current classification of Google categories (biz_cfg_category_rule).
SELECT
    src.des_country                                                        AS country,
    src.des_language                                                       AS language,
    src.des_profile                                                        AS profile,
    src.des_category_normalized                                            AS category_normalized,
    argMax(toString(src.des_classification), (src.inserted_at, src.updated_by))     AS classification,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_category_rule') }} AS src
GROUP BY src.des_country, src.des_language, src.des_profile, src.des_category_normalized
HAVING is_active = 1
