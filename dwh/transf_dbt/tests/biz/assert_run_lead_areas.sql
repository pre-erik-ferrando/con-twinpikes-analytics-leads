-- lgn_v_run_lead has every subregion of lgn_v_search_area exactly once, as an AREA row.
SELECT a.pk_area_id, count(v.pk_area_id) AS n
FROM {{ ref('lgn_v_search_area') }} AS a
LEFT JOIN (SELECT pk_area_id FROM {{ ref('lgn_v_run_lead') }} WHERE des_row_type = 'AREA') AS v
       ON v.pk_area_id = a.pk_area_id
GROUP BY a.pk_area_id
HAVING n != 1
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
