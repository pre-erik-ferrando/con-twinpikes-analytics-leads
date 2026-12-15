-- lgn_v_search_area has each active subregion of biz_cfg_search_area exactly once.
SELECT a.area_id, count(v.pk_area_id) AS n
FROM {{ ref('lgn_a_search_area') }} AS a
LEFT JOIN (SELECT pk_area_id FROM {{ ref('lgn_v_search_area') }}) AS v ON v.pk_area_id = a.area_id
WHERE a.level = 'SUBREGION'
GROUP BY a.area_id
HAVING n != 1
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
