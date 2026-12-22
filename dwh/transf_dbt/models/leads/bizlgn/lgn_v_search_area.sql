{{ config(materialized='view') }}
-- The areas a run can search, for Intelek's launch screen (DF.4: country, region, one or more subregions): one
-- row per active subregion with its country and region, so filtering one column narrows the others (an Intelek
-- dashboard reads a single view). pk_area_id is what a run request takes in area_ids. Quadrant for the
-- [PROPUESTA] of DT.3.3: Attack and Activate subregions first.
-- The latest capture batch that searched the subregion (any profile), so Sales Ops sees which ones to run again:
-- a Google Maps search batch covers a subregion if it was asked for it or for its region (area_ids).
WITH covered AS (
    SELECT s.area_id AS area_id, cb.capture_batch_id AS capture_batch_id, cb.captured_at AS captured_at
    FROM {{ ref('lgn_a_search_area') }} AS s
    INNER JOIN {{ source('ops', 'capture_batch') }} AS cb ON cb.country = s.country
    WHERE s.level = 'SUBREGION' AND cb.source = 'SEARCH'
      AND (has(cb.area_ids, s.area_id) OR has(cb.area_ids, ifNull(s.parent_area_id, '')))
),
latest AS (
    SELECT c.area_id AS area_id, argMax(c.capture_batch_id, c.captured_at) AS capture_batch_id,
           max(c.captured_at) AS captured_at
    FROM covered AS c
    GROUP BY c.area_id
)
SELECT
    a.area_id                AS pk_area_id,
    a.country                AS des_country,
    a.region_name            AS des_region,
    a.area_name              AS des_subregion,
    a.admin_code             AS des_subregion_code,
    {{ lgn_subregion_map_code('a.country', 'a.admin_code') }} AS des_subregion_map_code,   -- Intelek's maps
    {{ lgn_region_map_code('a.country', 'a.admin_code') }} AS des_region_map_code,
    {{ lgn_language_name('a.default_language') }} AS des_language,
    z.quadrant               AS des_quadrant,
    l.capture_batch_id       AS des_last_capture_batch_id,
    {{ lgn_local('l.captured_at') }} AS dt_last_captured_at
FROM {{ ref('lgn_a_search_area') }} AS a
LEFT JOIN {{ ref('lgn_a_strategic_zone') }} AS z
       ON z.country = a.country AND z.admin_code = a.admin_code AND z.admin_level = 'SUBREGION'
LEFT JOIN latest AS l ON l.area_id = a.area_id
WHERE a.level = 'SUBREGION'
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
