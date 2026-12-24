{{ config(materialized='view') }}
-- One row per run: type, current state, who, from where (INTELEK or CLI: leadgen.py) and when, its message and cost (DT.9). A COMPLETE run spends
-- through its capture and enrichment (runs whose request names it as parent_run_id): its actual cost is theirs.
WITH parents AS (
    SELECT p.run_id AS run_id, JSONExtractString(p.request_json, 'parent_run_id') AS parent_run_id
    FROM {{ source('ops', 'pipeline_run') }} AS p
    WHERE p.state = 'REQUESTED' AND JSONExtractString(p.request_json, 'parent_run_id') != ''
),
own AS (
    SELECT c.run_id AS run_id,
           sumIf(c.amount_usd, c.kind = 'ESTIMATED') AS estimated_usd,
           sumIf(c.amount_usd, c.kind = 'ACTUAL')    AS actual_usd
    FROM {{ source('ops', 'cost_ledger') }} AS c
    GROUP BY c.run_id
),
costs AS (
    SELECT x.run_id AS run_id, sum(x.estimated_usd) AS estimated_usd, sum(x.actual_usd) AS actual_usd
    FROM (
        SELECT o.run_id AS run_id, o.estimated_usd AS estimated_usd, o.actual_usd AS actual_usd FROM own AS o
        UNION ALL
        SELECT pa.parent_run_id AS run_id, 0 AS estimated_usd, o.actual_usd AS actual_usd
        FROM own AS o INNER JOIN parents AS pa ON pa.run_id = o.run_id
    ) AS x
    GROUP BY x.run_id
)
SELECT
    r.run_id                                            AS pk_run_id,
    any(r.run_type)                                     AS des_run_type,
    argMax(r.state, r.inserted_at)                      AS des_state,
    any(r.country)                                      AS des_country,
    any(r.profile)                                      AS des_profile,
    argMax(r.capture_batch_id, r.inserted_at)           AS des_capture_batch_id,
    argMin(r.requested_by, r.inserted_at)               AS des_requested_by,
    argMin(r.launched_from, r.inserted_at)              AS des_launched_from,
    {{ lgn_local('min(r.inserted_at)') }}               AS dt_requested_at,
    {{ lgn_local('max(r.inserted_at)') }}               AS dt_last_change,
    argMax(r.message, r.inserted_at)                    AS des_message,
    any(k.estimated_usd)                                AS imp_estimated_usd,
    any(k.actual_usd)                                   AS imp_actual_usd
FROM {{ source('ops', 'pipeline_run') }} AS r
LEFT JOIN costs AS k ON k.run_id = r.run_id
GROUP BY r.run_id
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
