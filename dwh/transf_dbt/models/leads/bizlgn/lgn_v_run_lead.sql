{{ config(materialized='view') }}
-- Runs and their leads in one view, because an Intelek dashboard reads a single view (DT.8.2, DT.9.1):
--   * one row per lead of a run, with the run's columns;
--   * one row with empty lead columns for a run without leads (waiting for approval, capturing, SCORE_ONLY);
--   * one row with empty run columns for a lead whose batch has no run here (none in normal operation: every
--     batch is created by a run), so every lead of lgn_v_lead is in this view exactly once.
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
    r.pk_run_id AS pk_run_id, r.des_run_type AS des_run_type, r.des_state AS des_state,
    r.des_country AS des_country, r.des_profile AS des_profile,
    if(o.capture_batch_id IS NULL, r.des_capture_batch_id, o.capture_batch_id) AS des_capture_batch_id,
    r.des_requested_by AS des_requested_by, r.dt_requested_at AS dt_requested_at,
    r.dt_last_change AS dt_last_change, r.des_message AS des_message,
    r.imp_estimated_usd AS imp_estimated_usd, r.imp_actual_usd AS imp_actual_usd,
    l.* EXCEPT (des_country, des_capture_batch_id)
FROM top AS r
LEFT JOIN owner AS o ON o.run_id = r.pk_run_id
LEFT JOIN {{ ref('lgn_v_lead') }} AS l ON l.des_capture_batch_id = o.capture_batch_id
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'

UNION ALL

SELECT
    NULL AS pk_run_id, NULL AS des_run_type, NULL AS des_state, l.des_country AS des_country,
    l.pk_profile AS des_profile, l.des_capture_batch_id AS des_capture_batch_id, NULL AS des_requested_by,
    NULL AS dt_requested_at, NULL AS dt_last_change, NULL AS des_message, NULL AS imp_estimated_usd,
    NULL AS imp_actual_usd,
    l.* EXCEPT (des_country, des_capture_batch_id)
FROM {{ ref('lgn_v_lead') }} AS l
WHERE l.des_capture_batch_id NOT IN (SELECT o.capture_batch_id FROM owner AS o)
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
