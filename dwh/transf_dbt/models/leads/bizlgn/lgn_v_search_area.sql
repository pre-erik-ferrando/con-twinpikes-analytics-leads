{{ config(materialized='view') }}
-- The areas a run can search, for Intelek's launch screen (DF.4: country, region, one or more subregions): one
-- row per active subregion with its country and region, so filtering one column narrows the others (an Intelek
-- dashboard reads a single view). pk_area_id is what a run request takes in area_ids. Quadrant for the
-- [PROPUESTA] of DT.3.3: Attack and Activate subregions first.
SELECT
    a.area_id                AS pk_area_id,
    a.country                AS des_country,
    a.region_name            AS des_region,
    a.area_name              AS des_subregion,
    a.admin_code             AS des_subregion_code,
    {{ lgn_language_name('a.default_language') }} AS des_language,
    z.quadrant               AS des_quadrant
FROM {{ ref('lgn_a_search_area') }} AS a
LEFT JOIN {{ ref('lgn_a_strategic_zone') }} AS z
       ON z.country = a.country AND z.admin_code = a.admin_code AND z.admin_level = 'SUBREGION'
WHERE a.level = 'SUBREGION'
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
