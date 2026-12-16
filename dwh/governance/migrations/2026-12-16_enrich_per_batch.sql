-- 2026-12-16: Sales Ops marks whole capture batches to enrich, in the new table biz_capture_batch (val_enrich), instead of
-- lead by lead in biz_lead_validation (the client's request, decisiones.md).
-- Hand-run, in order. Step 0 FIRST: python leadgen.py init, with the new code (it creates the table, empty).

-- 1. one row per batch captured before. Enriched: nothing left to enrich. The estimates are the sum of its leads'
INSERT INTO fld_bizlgn.biz_capture_batch
    (pk_row, pk_capture_batch_id, des_country_region_subregion, des_country, des_profile, dt_captured_at,
     val_leads_to_enrich, imp_estimated_cost_usd, val_estimated_seconds, val_enrich, des_requested_by)
WITH batch AS (
    SELECT cb.capture_batch_id AS id, any(toString(cb.country)) AS country,
           any(ifNull(toString(cb.profile), 'POOL_SPECIALIST')) AS profile,
           toDateTime(min(cb.captured_at)) AS at, any(cb.area_ids) AS area_ids, any(cb.requested_by) AS requested_by
    FROM fld_opslgn.capture_batch AS cb
    WHERE cb.capture_batch_id NOT IN (SELECT pk_capture_batch_id FROM fld_bizlgn.biz_capture_batch)
    GROUP BY cb.capture_batch_id
),
place AS (
    SELECT x.id AS id, arrayStringConcat(arraySort(groupArray(
               if(toString(a.des_level) = 'SUBREGION', concat(x.country, ' - ', ifNull(a.des_region_name, ''), ' - ', a.des_area_name),
                  concat(x.country, ' - ', a.des_area_name)))), '; ') AS places
    FROM (SELECT id, country, arrayJoin(area_ids) AS area_id FROM batch) AS x
    INNER JOIN fld_bizlgn.biz_cfg_search_area_current AS a ON a.pk_area_id = x.area_id
    GROUP BY x.id
),
card AS (
    SELECT toUInt64(v.pk_business_id) AS business_id, toString(v.pk_profile) AS profile,
           argMax(v.imp_estimated_cost_usd, v.dt_row_created_at) AS cost,
           argMax(v.val_estimated_seconds, v.dt_row_created_at) AS seconds
    FROM fld_bizlgn.biz_lead_validation AS v
    GROUP BY toUInt64(v.pk_business_id), toString(v.pk_profile)
),
member AS (
    SELECT DISTINCT cbl.capture_batch_id AS id, toString(cbl.profile) AS profile,
           if(al.surviving_id = 0 OR isNull(al.surviving_id), cbl.business_id, assumeNotNull(al.surviving_id)) AS business_id
    FROM fld_opslgn.capture_batch_lead AS cbl
    LEFT JOIN fld_crplgn.lgn_d_business_alias AS al ON al.old_id = cbl.business_id
),
lead AS (
    SELECT m.id AS id, isNotNull(l.dt_enriched_at) AS enriched, c.cost AS cost, c.seconds AS seconds
    FROM member AS m
    INNER JOIN fld_bizlgn.lgn_v_lead AS l ON l.pk_business_id = m.business_id AND l.pk_profile = m.profile
    LEFT JOIN card AS c ON c.business_id = m.business_id AND c.profile = m.profile
    WHERE l.des_filter_decision = 'INCLUDE' AND ifNull(l.des_customer_match, '') != 'CUSTOMER'
      AND ifNull(l.des_decision, '') != 'EXCLUDED' AND isNull(l.des_exclusion_origin)
),
total AS (
    SELECT id, countIf(NOT enriched) AS pending, countIf(enriched) AS done,
           round(sumIf(ifNull(cost, 0), NOT enriched), 2) AS cost, sumIf(ifNull(seconds, 0), NOT enriched) AS seconds
    FROM lead GROUP BY id
)
SELECT (SELECT max(pk_row) FROM fld_bizlgn.biz_capture_batch) + row_number() OVER (ORDER BY b.at, b.id),
       b.id, nullIf(p.places, ''), b.country, b.profile, b.at, ifNull(t.pending, 0), ifNull(t.cost, 0), ifNull(t.seconds, 0),
       if(ifNull(t.pending, 0) = 0 AND ifNull(t.done, 0) > 0, 'Enriched', 'No'), b.requested_by
FROM batch AS b
LEFT JOIN place AS p ON p.id = b.id
LEFT JOIN total AS t ON t.id = b.id;

-- 2. the marks per lead are not read any more: a Yes left there would only confuse
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE val_enrich = 'No' WHERE val_enrich = 'Yes' SETTINGS mutations_sync = 2;

-- 3. check: the batches
SELECT pk_row, pk_capture_batch_id, des_country_region_subregion, dt_captured_at, val_leads_to_enrich,
       imp_estimated_cost_usd, val_estimated_seconds, val_enrich
FROM fld_bizlgn.biz_capture_batch ORDER BY pk_row;

-- 4. in Intelek: add biz_capture_batch as an editable table (only val_enrich editable) and make val_enrich read-only in
--    biz_lead_validation. Intelek's user needs the GRANT of schemas/fld_bizlgn/grant_roles.sql on the new table.
