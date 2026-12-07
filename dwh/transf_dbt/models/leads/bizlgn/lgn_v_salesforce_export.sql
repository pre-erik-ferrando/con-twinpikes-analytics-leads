{{ config(materialized='view') }}
-- The Salesforce export (DT.1.5.5, DT.8.5): the Approved leads with the fields biz_cfg_export_column can
-- point to, named as steps/export.lead_fields names them. `leadgen.py export` writes the file with the same
-- values (tests_db checks the two are equal); it also skips suppressed leads and blocks leads with no Owner.
-- Configuration rows: country NULL applies to every country, the run's country wins on the same key
-- (config.scoped). Owner: the salesperson of the subregion, else the country's default (subregion NULL).
-- Category of Interest: the first rule by rule_order whose filled columns all match.
WITH countries AS (
    SELECT DISTINCT country FROM {{ ref('lgn_a_search_area') }}
),
owner AS (
    SELECT c.country AS country, o.subregion_code AS subregion_code,
           argMax(o.owner_first_name, isNotNull(o.country)) AS owner_first_name,
           argMax(o.owner_last_name, isNotNull(o.country))  AS owner_last_name
    FROM countries AS c
    CROSS JOIN {{ ref('lgn_a_sales_owner') }} AS o
    WHERE o.country = c.country OR isNull(o.country)
    GROUP BY c.country, o.subregion_code
),
coi AS (
    -- per country, its rules in rule_order: (offering, company_type, pool_focus, category_of_interest)
    SELECT country, arrayMap(x -> x.2, arraySort(x -> x.1, groupArray((rule_order, rule)))) AS rules
    FROM (
        SELECT c.country AS country, r.rule_order AS rule_order,
               argMax((r.offering, r.company_type, r.pool_focus, r.category_of_interest), isNotNull(r.country)) AS rule
        FROM countries AS c
        CROSS JOIN {{ ref('lgn_a_category_of_interest') }} AS r
        WHERE r.country = c.country OR isNull(r.country)
        GROUP BY c.country, r.rule_order
    )
    GROUP BY country
)
SELECT
    l.pk_business_id                                                         AS business_id,
    l.pk_profile                                                             AS profile,
    l.des_capture_batch_id                                                   AS capture_batch_id,
    l.des_lead_code                                                          AS lead_code,
    l.des_contact_name                                                       AS contact_name,
    coalesce(l.des_contact_name, l.des_name)                                 AS last_name,
    coalesce(l.des_legal_name, l.des_name)                                   AS company,
    l.des_name                                                               AS company_google,
    if(isNotNull(o.country), o.owner_first_name, d.owner_first_name)         AS owner_first_name,
    if(isNotNull(o.country), o.owner_last_name, d.owner_last_name)           AS owner_last_name,
    if(l.des_country = 'CH', 'CHF', 'EUR')                                   AS currency,
    l.des_rating                                                             AS rating,
    l.val_score                                                              AS score,
    l.des_address                                                            AS street,
    l.des_city                                                               AS city,
    l.des_postal_code                                                        AS zip_code,
    coalesce(st.area_name, sa.region_name)                                   AS province,
    l.des_country                                                            AS country_code,
    l.des_subregion_code                                                     AS subregion_code,
    nullIf(arrayFirst(r -> (isNull(r.1) OR r.1 = l.des_offering) AND (isNull(r.2) OR r.2 = l.des_company_type)
                           AND (isNull(r.3) OR r.3 = l.des_pool_focus), k.rules).4, '') AS category_of_interest,
    if(l.des_fluidra_brands != '', concat('Fluidra brands: ', l.des_fluidra_brands, '. ', coalesce(l.des_why, '')),
       l.des_why)                                                            AS family_comments,
    l.des_phone                                                              AS phone,
    if(if(isNotNull(e.phone_e164), e.phone_type, b.phone_type) = 'MOBILE', l.des_phone, NULL) AS mobile,
    l.des_email                                                              AS email,
    l.des_website                                                            AS website,
    l.val_has_ecommerce                                                      AS has_ecommerce,
    toString(today())                                                        AS created_date,
    'NEW'                                                                    AS lead_status
FROM {{ ref('lgn_v_lead') }} AS l
LEFT JOIN {{ ref('lgn_d_business') }} AS b ON b.business_id = l.pk_business_id
LEFT JOIN {{ ref('lgn_d_enrichment') }} AS e ON e.business_id = l.pk_business_id AND e.profile = l.pk_profile
LEFT JOIN owner AS o ON o.country = l.des_country AND o.subregion_code = l.des_subregion_code
LEFT JOIN (SELECT * FROM owner WHERE isNull(subregion_code)) AS d ON d.country = l.des_country
LEFT JOIN coi AS k ON k.country = l.des_country
LEFT JOIN {{ ref('lgn_a_search_area') }} AS sa
       ON sa.country = l.des_country AND sa.admin_code = l.des_subregion_code AND sa.level = 'SUBREGION'
LEFT JOIN {{ ref('lgn_a_search_area') }} AS st ON st.country = l.des_country AND st.area_id = sa.parent_area_id
WHERE l.des_status = 'Approved'
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
