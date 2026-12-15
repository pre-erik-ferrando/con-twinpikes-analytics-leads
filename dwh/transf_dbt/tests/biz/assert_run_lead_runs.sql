-- lgn_v_run_lead has every run that is not part of another one (no parent_run_id), whether or not it has leads.
SELECT r.pk_run_id
FROM {{ ref('lgn_v_run_summary') }} AS r
WHERE r.pk_run_id NOT IN (
        SELECT p.run_id FROM {{ source('ops', 'pipeline_run') }} AS p
        WHERE JSONExtractString(p.request_json, 'parent_run_id') != '')
  AND r.pk_run_id NOT IN (SELECT pk_run_id FROM {{ ref('lgn_v_run_lead') }})
