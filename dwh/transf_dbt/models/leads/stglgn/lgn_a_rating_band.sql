{{ config(materialized='view') }}
-- Current Rating thresholds (biz_cfg_rating_band): last row per key, active only; country NULL = every country.
SELECT
    argMax(src.des_country, (src.inserted_at, src.updated_by))                                                        AS country,
    argMax(toString(src.pk_rating), (src.inserted_at, src.updated_by))                                                         AS rating,
    argMax(src.val_min_score, (src.inserted_at, src.updated_by))          AS min_score,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_rating_band') }} AS src
GROUP BY src.des_country, src.pk_rating
HAVING is_active = 1
