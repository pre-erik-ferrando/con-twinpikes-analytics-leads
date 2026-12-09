{{ config(materialized='view') }}
-- Current pool words (biz_cfg_pool_signal): last row per key, active only.
SELECT
    src.des_country                                                        AS country,
    src.des_language                                                       AS language,
    src.des_profile                                                        AS profile,
    src.des_stem                                                           AS stem,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_pool_signal') }} AS src
GROUP BY src.des_country, src.des_language, src.des_profile, src.des_stem
HAVING is_active = 1
