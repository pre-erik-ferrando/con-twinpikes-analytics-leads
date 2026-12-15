{{ config(materialized='view') }}
-- Current quadrant of every subregion (biz_cfg_strategic_zone): last row per key, active only (DT.2.1).
-- The runs resolve configuration at their own snapshot in Python; these views serve the lgn_v_* views.
SELECT
    argMax(src.des_country, (src.inserted_at, src.updated_by))                                                        AS country,
    argMax(toString(src.pk_admin_level), (src.inserted_at, src.updated_by))                                                    AS admin_level,
    argMax(src.pk_admin_code, (src.inserted_at, src.updated_by))                                                     AS admin_code,
    argMax(src.des_admin_name, (src.inserted_at, src.updated_by))         AS admin_name,
    argMax(toString(src.des_quadrant), (src.inserted_at, src.updated_by))           AS quadrant,
    argMax(src.val_active, (src.inserted_at, src.updated_by))             AS is_active
FROM {{ source('writeback', 'biz_cfg_strategic_zone') }} AS src
GROUP BY src.des_country, src.pk_admin_level, src.pk_admin_code
HAVING is_active = 1
