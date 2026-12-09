{{ config(materialized='view') }}
-- Current points per factor and bucket (biz_cfg_scoring_rule): last row per key, active only. country and
-- profile may be NULL (every country / profile): the score keeps the most specific row (config.scoped).
SELECT
    src.des_country                                                        AS country,
    src.des_profile                                                        AS profile,
    toString(src.des_factor)                                                         AS factor,
    src.des_bucket_code                                                    AS bucket_code,
    argMax(src.val_points, (src.inserted_at, src.updated_by))             AS points,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_scoring_rule') }} AS src
GROUP BY src.des_country, src.des_profile, toString(src.des_factor), src.des_bucket_code
HAVING is_active = 1
