{{ config(materialized='view') }}
-- Current business type -> Salesforce Category of Interest rules (biz_cfg_category_of_interest); country
-- NULL applies to every country. The first matching row by rule_order wins (config.category_of_interest).
SELECT
    argMax(src.des_country, (src.inserted_at, src.updated_by))                                                                AS country,
    argMax(src.pk_rule_order, (src.inserted_at, src.updated_by))                                                             AS rule_order,
    argMax(toString(src.des_offering), (src.inserted_at, src.updated_by))         AS offering,
    argMax(toString(src.des_company_type), (src.inserted_at, src.updated_by))     AS company_type,
    argMax(toString(src.des_pool_focus), (src.inserted_at, src.updated_by))       AS pool_focus,
    argMax(src.des_category_of_interest, (src.inserted_at, src.updated_by))       AS category_of_interest,
    argMax(src.val_active, (src.inserted_at, src.updated_by))                     AS is_active
FROM {{ source('writeback', 'biz_cfg_category_of_interest') }} AS src
GROUP BY src.des_country, src.pk_rule_order
HAVING is_active = 1
