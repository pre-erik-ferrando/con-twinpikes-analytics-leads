{{ config(materialized='view') }}
-- Current pool words (biz_cfg_pool_signal): last row per key, active only.
SELECT
    argMax(src.pk_country, (src.inserted_at, src.updated_by))                                                        AS country,
    argMax(src.pk_language, (src.inserted_at, src.updated_by))                                                       AS language,
    argMax(src.pk_profile, (src.inserted_at, src.updated_by))                                                        AS profile,
    argMax(src.pk_stem, (src.inserted_at, src.updated_by))                                                           AS stem,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_pool_signal') }} AS src
GROUP BY src.pk_country, src.pk_language, src.pk_profile, src.pk_stem
HAVING is_active = 1
