{{ config(materialized='view') }}
-- Runs, their leads and the areas to search in one view, because an Intelek dashboard reads a single view
-- (DT.8.2, DT.9.1). des_row_type tells them apart:
--   * LEAD: one row per lead of a run, with the run's columns;
--   * RUN: one row with empty lead columns for a run without leads (waiting for approval, capturing, SCORE_ONLY);
--   * LEAD with empty run columns: a lead whose batch has no run here (none in normal operation: every batch is
--     created by a run), so every lead of lgn_v_lead is in this view exactly once;
--   * AREA: one row per subregion of lgn_v_search_area (pk_area_id, country, region, subregion, code, quadrant, language
--     in the lead's columns of the same name), so filtering country or region narrows areas and leads together;
--     des_capture_batch_id is the latest batch that searched it and dt_last_captured_at when (empty: never).
-- des_country_region_subregion joins the three names in one column (the same in biz_lead_validation); empty if any is.
-- Only runs that are not part of another one: a COMPLETE run's CAPTURE and ENRICH are left out (their cost is the
-- parent's in lgn_v_run_summary).
-- A batch's leads go to ONE run, its owner: the run that captured it, or that run's COMPLETE parent. Other runs
-- with the same batch (an enrichment or reprocess of it) show no leads, so no lead is repeated. A lead belongs
-- to its latest batch (lgn_v_lead). Tests: assert_run_lead_complete, assert_run_lead_runs.
WITH children AS (
    SELECT p.run_id AS run_id, any(JSONExtractString(p.request_json, 'parent_run_id')) AS parent_run_id
    FROM {{ source('ops', 'pipeline_run') }} AS p
    WHERE p.state = 'REQUESTED' AND JSONExtractString(p.request_json, 'parent_run_id') != ''
    GROUP BY p.run_id
),
top AS (
    SELECT r.* FROM {{ ref('lgn_v_run_summary') }} AS r
    WHERE r.pk_run_id NOT IN (SELECT c.run_id FROM children AS c)
),
owner AS (      -- one row per batch whose owner run is in `top`
    SELECT x.capture_batch_id AS capture_batch_id, x.run_id AS run_id
    FROM (
        SELECT cb.capture_batch_id                                                                 AS capture_batch_id,
               any(if(c.parent_run_id IS NULL OR c.parent_run_id = '', cb.run_id, c.parent_run_id)) AS run_id
        FROM {{ source('ops', 'capture_batch') }} AS cb
        LEFT JOIN children AS c ON c.run_id = cb.run_id
        GROUP BY cb.capture_batch_id
    ) AS x
    WHERE x.run_id IN (SELECT t.pk_run_id FROM top AS t)
)
SELECT                                     -- every name explicit: a column of both r and l would be `r.x`
    if(l.pk_business_id IS NULL, 'RUN', 'LEAD') AS des_row_type, CAST(NULL AS Nullable(String)) AS pk_area_id,
    r.pk_run_id AS pk_run_id, r.des_run_type AS des_run_type, r.des_state AS des_state,
    r.des_country AS des_country,
    concat(toString(r.des_country), ' - ', l.des_region, ' - ', l.des_subregion) AS des_country_region_subregion,
    r.des_profile AS des_profile,
    if(o.capture_batch_id IS NULL, r.des_capture_batch_id, o.capture_batch_id) AS des_capture_batch_id,
    {{ lgn_local('CAST(NULL AS Nullable(DateTime64(3)))') }} AS dt_last_captured_at,
    r.des_requested_by AS des_requested_by, r.des_launched_from AS des_launched_from, r.dt_requested_at AS dt_requested_at,
    r.dt_last_change AS dt_last_change, r.des_message AS des_message,
    r.imp_estimated_usd AS imp_estimated_usd, r.imp_actual_usd AS imp_actual_usd,
    l.* EXCEPT (des_country, des_capture_batch_id)
FROM top AS r
LEFT JOIN owner AS o ON o.run_id = r.pk_run_id
LEFT JOIN {{ ref('lgn_v_lead') }} AS l ON l.des_capture_batch_id = o.capture_batch_id
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'

UNION ALL

SELECT
    'LEAD' AS des_row_type, NULL AS pk_area_id,
    NULL AS pk_run_id, NULL AS des_run_type, NULL AS des_state, l.des_country AS des_country,
    concat(toString(l.des_country), ' - ', l.des_region, ' - ', l.des_subregion) AS des_country_region_subregion,
    l.pk_profile AS des_profile, l.des_capture_batch_id AS des_capture_batch_id, NULL AS dt_last_captured_at,
    NULL AS des_requested_by, NULL AS des_launched_from,
    NULL AS dt_requested_at, NULL AS dt_last_change, NULL AS des_message, NULL AS imp_estimated_usd,
    NULL AS imp_actual_usd,
    l.* EXCEPT (des_country, des_capture_batch_id)
FROM {{ ref('lgn_v_lead') }} AS l
WHERE l.des_capture_batch_id NOT IN (SELECT o.capture_batch_id FROM owner AS o)
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'

UNION ALL

{#- the lead's columns, in lgn_v_lead's order, empty except the geography: listed from the built view, so the
    area rows do not read it (a third copy of lgn_v_lead makes the query plan too big for ClickHouse) -#}
{%- set geo = {'des_region': 'a.des_region', 'des_subregion': 'a.des_subregion',
               'des_subregion_code': 'a.des_subregion_code', 'des_quadrant': 'a.des_quadrant',
               'des_subregion_map_code': 'a.des_subregion_map_code', 'des_region_map_code': 'a.des_region_map_code',
               'des_language': 'a.des_language'} -%}
{%- set lead_cols = [] -%}
{%- if execute -%}
  {%- for c in adapter.get_columns_in_relation(ref('lgn_v_lead')) -%}
    {%- if c.name not in ('des_country', 'des_capture_batch_id') -%}{%- do lead_cols.append(c.name) -%}{%- endif -%}
  {%- endfor -%}
{%- endif %}
SELECT
    'AREA' AS des_row_type, a.pk_area_id AS pk_area_id,
    NULL AS pk_run_id, NULL AS des_run_type, NULL AS des_state, a.des_country AS des_country,
    concat(toString(a.des_country), ' - ', a.des_region, ' - ', a.des_subregion) AS des_country_region_subregion,
    NULL AS des_profile, a.des_last_capture_batch_id AS des_capture_batch_id,
    a.dt_last_captured_at AS dt_last_captured_at, NULL AS des_requested_by, NULL AS des_launched_from,
    NULL AS dt_requested_at, NULL AS dt_last_change, NULL AS des_message, NULL AS imp_estimated_usd,
    NULL AS imp_actual_usd
    {%- for c in lead_cols %},
    {{ geo.get(c, 'NULL') }} AS {{ c }}
    {%- endfor %}
FROM {{ ref('lgn_v_search_area') }} AS a
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
