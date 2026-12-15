-- lgn_v_run_lead has every lead of lgn_v_lead, each exactly once, under the run that owns its batch.
SELECT l.pk_business_id, l.pk_profile, count(rl.pk_business_id) AS n
FROM {{ ref('lgn_v_lead') }} AS l
LEFT JOIN (SELECT pk_business_id, pk_profile FROM {{ ref('lgn_v_run_lead') }} WHERE pk_business_id IS NOT NULL) AS rl
       ON rl.pk_business_id = l.pk_business_id AND rl.pk_profile = l.pk_profile
GROUP BY l.pk_business_id, l.pk_profile
HAVING n != 1
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
