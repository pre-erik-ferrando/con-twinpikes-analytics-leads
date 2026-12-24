{{ config(materialized='view') }}
-- What Intelek reads (DT.8.2): one row per business and profile found by a capture, with its latest
-- state and every filter as a literal column, because Intelek does not do joins. Style A names.
--
-- des_status, computed (never stored: insert-only model), review "Estado del lead". The names are the client's
-- (17-12-2026; the three Excluded in … are ours, 24-12-2026), the same as biz_lead_validation's plus Published; DF.4's
-- Found and To review are both Pending:
--   Published           exported (export not FAILED, DF.4, DT.8.5), and no later customer match (DF.6: the monthly
--                       update disqualifies an approved or published lead that turns out to be a customer)
--   Rejected            Sales Ops' current decision is Rejected
--   Excluded in …       the engine excludes it; the first gate in lgn_v_lead_discarded's order says the phase, by the
--                       gate, not by a date (common.exclusion_phase):
--     capture           filter EXCLUDE (live: also after a rule changes) but PREVIOUSLY_EXCLUDED, or a customer match
--                       of pass CAPTURE
--     enrichment        a customer match of pass ENRICH, or a NOT_VALID website
--     validation        filter PREVIOUSLY_EXCLUDED (Sales Ops' Rejected in another profile, a Salesforce discard), a
--                       customer match of pass REMATCH or MANUAL (Sales Ops, Salesforce), or a Salesforce exclusion
-- A published lead stays Published whatever its state in Salesforce (des_sf_status, DT.8.4), also when
-- the file says it is already a customer: only the rematch against the extract (origin AUTO) disqualifies.
--   Approved            current decision Approved, not published
--   Pending             everything else: not enriched yet (val_score empty, DF.4's Found) or to review (scored)
-- Aliases are resolved in `leads` (like lgn_d_business, lgn_f_validation and lgn_f_exclusion): a merged
-- business is one row under its surviving id, with the captures of the businesses it absorbed.
-- des_exclusion_reason (the client's, 18-12-2026): Rejected, Sales Ops' reason; Excluded in …, why the engine excluded
-- it in a few words, as common.mark_auto_excluded writes it in biz_lead_validation (also for the leads without a row
-- there): the first gate in lgn_v_lead_discarded's order, in the words of biz_cfg_value_map AUTO_EXCLUSION_REASON by
-- "stage.rule" (TITLE_RULE.KA_CHAIN), else by stage, else "stage.rule" itself (common.auto_exclusion_reason); the
-- lead's country's words before the common ones (config.scoped). Empty in any other state.
WITH (
    SELECT mapFromArrays(groupArray(toString(vm.source_value)), groupArray(toString(vm.target_value)))
    FROM {{ ref('lgn_a_value_map') }} AS vm
    WHERE vm.map_name = 'AUTO_EXCLUSION_REASON' AND isNull(vm.country)
) AS auto_exclusion_words,
country_words AS (
    SELECT toString(vm.country) AS country,
           mapFromArrays(groupArray(toString(vm.source_value)), groupArray(toString(vm.target_value))) AS words
    FROM {{ ref('lgn_a_value_map') }} AS vm
    WHERE vm.map_name = 'AUTO_EXCLUSION_REASON' AND isNotNull(vm.country)
    GROUP BY vm.country
),
-- des_industry_segment (TWP, 22-12-2026): the business's main Google category (its master listing's) through
-- biz_cfg_value_map INDUSTRY_SEGMENT, as Google names it in the area's language, case ignored; the lead's
-- country's rows before the common ones; 'Other' when no row matches.
(
    SELECT mapFromArrays(groupArray(lowerUTF8(toString(vm.source_value))), groupArray(toString(vm.target_value)))
    FROM {{ ref('lgn_a_value_map') }} AS vm
    WHERE vm.map_name = 'INDUSTRY_SEGMENT' AND isNull(vm.country)
) AS segment_words,
country_segments AS (
    SELECT toString(vm.country) AS country,
           mapFromArrays(groupArray(lowerUTF8(toString(vm.source_value))), groupArray(toString(vm.target_value))) AS words
    FROM {{ ref('lgn_a_value_map') }} AS vm
    WHERE vm.map_name = 'INDUSTRY_SEGMENT' AND isNotNull(vm.country)
    GROUP BY vm.country
),
leads AS (
    SELECT
        coalesce(al.surviving_id, cbl.business_id)        AS business_id,
        cbl.profile                                       AS profile,
        any(cbl.country)                                  AS country,
        min(cbl.captured_at)                              AS first_captured_at,
        argMax(cbl.capture_batch_id, cbl.captured_at)     AS capture_batch_id,
        max(cbl.captured_at)                              AS batch_captured_at
    FROM {{ source('ops', 'capture_batch_lead') }} AS cbl
    LEFT JOIN {{ ref('lgn_d_business_alias') }} AS al ON al.old_id = cbl.business_id
    GROUP BY coalesce(al.surviving_id, cbl.business_id), cbl.profile
),
published AS (
    SELECT e.business_id AS business_id, min(e.status_at) AS published_at
    FROM {{ ref('lgn_f_export_lead') }} AS e
    WHERE e.status IN ('GENERATED', 'UPLOADED')
    GROUP BY e.business_id
),
engine_exclusion AS (
    SELECT x.business_id AS business_id, argMax(x.origin, x.excluded_at) AS origin,
           argMax(x.reason, x.excluded_at) AS reason
    FROM {{ ref('lgn_f_exclusion') }} AS x
    WHERE x.origin <> 'HUMAN'
    GROUP BY x.business_id
),
batch_validation AS (    -- the last time Save Validation saved a decision on any lead of the batch; reopening does not undo it.
                         -- Only after its capture: a lead found again brings its decision, not a validation of the new batch
    SELECT l.capture_batch_id AS capture_batch_id, max(d.validated_at) AS last_validated_at
    FROM {{ source('engine', 'lead_validated_out') }} AS d
    LEFT JOIN {{ ref('lgn_d_business_alias') }} AS al ON al.old_id = d.business_id
    INNER JOIN leads AS l ON l.business_id = coalesce(al.surviving_id, d.business_id) AND l.profile = d.profile
    WHERE d.validated_at > l.batch_captured_at
    GROUP BY l.capture_batch_id
)
SELECT
    l.business_id                                                     AS pk_business_id,
    l.profile                                                         AS pk_profile,
    l.country                                                         AS des_country,
    multiIf(isNotNull(pub.business_id)
                AND NOT (coalesce(m.outcome, '') = 'CUSTOMER' AND coalesce(m.origin, '') = 'AUTO'), 'Published',
            v.decision = 'Rejected', 'Rejected',
            r.decision = 'EXCLUDE', if(r.stage = 'PREVIOUSLY_EXCLUDED', 'Excluded in validation', 'Excluded in capture'),
            m.outcome = 'CUSTOMER', multiIf(m.match_pass = 'CAPTURE', 'Excluded in capture',
                                            m.match_pass = 'ENRICH', 'Excluded in enrichment', 'Excluded in validation'),
            e.validation = 'NOT_VALID', 'Excluded in enrichment',
            isNotNull(xe.business_id), 'Excluded in validation',
            v.decision = 'Approved', 'Approved',
            'Pending')                                                AS des_status,
    -- identification and address
    b.name                                                            AS des_name,
    e.legal_name                                                      AS des_legal_name,
    b.address                                                         AS des_address,
    b.city                                                            AS des_city,
    b.postal_code                                                     AS des_postal_code,
    b.subregion_code                                                  AS des_subregion_code,
    {{ lgn_subregion_map_code('l.country', 'b.subregion_code') }}     AS des_subregion_map_code,   -- Intelek's maps
    {{ lgn_region_map_code('l.country', 'b.subregion_code') }}        AS des_region_map_code,
    sa.area_name                                                      AS des_subregion,
    sa.region_name                                                    AS des_region,
    {{ lgn_language_name('sa.default_language') }}                    AS des_language,   -- the subregion's
    b.municipality_code                                               AS des_municipality_code,
    z.quadrant                                                        AS des_quadrant,
    b.latitude                                                        AS val_latitude,
    b.longitude                                                       AS val_longitude,
    b.website                                                         AS des_website,
    -- contact (phone from the website, else Google's)
    e.contact_name                                                    AS des_contact_name,
    e.contact_role                                                    AS des_contact_role,
    e.email                                                           AS des_email,
    coalesce(e.phone_e164, b.phone_e164)                              AS des_phone,
    if(isNotNull(e.phone_e164), 'WEB', if(isNotNull(b.phone_e164), 'GOOGLE', NULL)) AS des_phone_source,
    if(e.vat_check_status = 'VALID', e.vat_id, NULL)                  AS des_vat_id,
    -- what Google and the website say
    arrayStringConcat(b.categories, ', ')                             AS des_categories,
    coalesce(nullIf(cs.words[lowerUTF8(coalesce(b.main_category, ''))], ''),
             nullIf(segment_words[lowerUTF8(coalesce(b.main_category, ''))], ''), 'Other') AS des_industry_segment,
    b.owner_description                                               AS des_owner_description,
    e.validation                                                      AS des_web_validation,
    e.review_reason                                                   AS des_review_reason,
    e.validation_reason_text                                          AS des_why,
    e.company_type                                                    AS des_company_type,
    e.offering                                                        AS des_offering,
    e.pool_focus                                                      AS des_pool_focus,
    e.has_ecommerce                                                   AS val_has_ecommerce,
    arrayStringConcat(e.detected_brands, ', ')                        AS des_competitor_brands,
    arrayStringConcat(e.fluidra_brands, ', ')                         AS des_fluidra_brands,
    -- each brand with the page it was found on (DT.8.2): "Brand: URL, …"; the URL is missing for analyses
    -- made before 2026-12-07
    arrayStringConcat(arrayMap(x -> concat(x, ': ', JSONExtractString(e.sources_json, concat('brand:', x))),
                               e.detected_brands), ', ')                AS des_competitor_brand_pages,
    arrayStringConcat(arrayMap(x -> concat(x, ': ', JSONExtractString(e.sources_json, concat('brand:', x))),
                               e.fluidra_brands), ', ')                 AS des_fluidra_brand_pages,
    e.is_indirect_customer                                            AS val_is_indirect_customer,
    e.crawl_status                                                    AS des_crawl_status,
    b.rating                                                          AS val_google_rating,
    b.reviews_count                                                   AS val_reviews,
    -- score
    s.total                                                           AS val_score,
    s.rating                                                          AS des_rating,
    if(isNotNull(s.total), s.breakdown[1], NULL)                    AS val_points_company_type,
    if(isNotNull(s.total), s.breakdown[2], NULL)                    AS val_points_brands,
    if(isNotNull(s.total), s.breakdown[3], NULL)                    AS val_points_zone,
    if(isNotNull(s.total), s.breakdown[4], NULL)                    AS val_points_digital,
    if(isNotNull(s.total), s.breakdown[5], NULL)                    AS val_points_contact,
    if(isNotNull(s.total), s.breakdown[6], NULL)                    AS val_points_reviews,
    -- every gate, literal
    r.decision                                                        AS des_filter_decision,
    r.stage                                                           AS des_filter_stage,
    r.rule                                                            AS des_filter_rule,
    r.trigger_value                                                   AS des_filter_value,
    r.is_closed_temporarily                                           AS val_is_closed_temporarily,
    m.outcome                                                         AS des_customer_match,
    m.reason_text                                                     AS des_customer_match_reason,
    xe.origin                                                         AS des_exclusion_origin,
    multiIf(des_status = 'Rejected', v.exclusion_reason,
            des_status NOT IN {{ lgn_engine_excluded() }}, NULL,
            r.decision = 'EXCLUDE',
                coalesce({{ lgn_exclusion_words("concat(toString(r.stage), '.', ifNull(toString(r.rule), ''))") }},
                         {{ lgn_exclusion_words("toString(r.stage)") }},
                         if(empty(ifNull(toString(r.rule), '')), toString(r.stage),
                            concat(toString(r.stage), '.', toString(r.rule)))),
            m.outcome = 'CUSTOMER', coalesce({{ lgn_exclusion_words("'CUSTOMER_MATCH'") }}, 'CUSTOMER_MATCH'),
            e.validation = 'NOT_VALID', coalesce({{ lgn_exclusion_words("'NOT_VALID'") }}, 'NOT_VALID'),
            coalesce({{ lgn_exclusion_words("'SALESFORCE_EXCLUSION'") }}, 'SALESFORCE_EXCLUSION'))
                                                                      AS des_exclusion_reason,
    -- human validation, export and call
    v.decision                                                        AS des_decision,
    sf.status                                                         AS des_sf_status,
    sf.status_month                                                   AS des_sf_status_month,
    -- appearances
    l.capture_batch_id                                                AS des_capture_batch_id,
    -- captured: the batch above; enriched: the latest website analysis; last validated: of the whole batch, the
    -- same for all its leads, decided or not (the date of each decision is in lgn_f_validation)
    {{ lgn_local('cb.captured_at') }}                                     AS dt_captured_at,
    {{ lgn_local('e.enriched_at') }}                                      AS dt_enriched_at,
    {{ lgn_local('bv.last_validated_at') }}                               AS dt_last_validated_at,
    {{ lgn_local('l.first_captured_at') }}                                AS dt_first_captured_at,
    {{ lgn_local('b.last_seen_at') }}                                     AS dt_last_seen_at
FROM leads AS l
LEFT JOIN (SELECT c.capture_batch_id AS capture_batch_id, min(c.captured_at) AS captured_at
           FROM {{ source('ops', 'capture_batch') }} AS c GROUP BY c.capture_batch_id) AS cb
       ON cb.capture_batch_id = l.capture_batch_id
LEFT JOIN batch_validation AS bv ON bv.capture_batch_id = l.capture_batch_id
LEFT JOIN {{ ref('lgn_d_business') }} AS b ON b.business_id = l.business_id
LEFT JOIN {{ ref('lgn_d_enrichment') }} AS e ON e.business_id = l.business_id AND e.profile = l.profile
LEFT JOIN {{ ref('lgn_f_score') }} AS s ON s.business_id = l.business_id AND s.profile = l.profile
LEFT JOIN {{ ref('lgn_f_rule_evaluation') }} AS r ON r.business_id = l.business_id AND r.profile = l.profile
LEFT JOIN {{ ref('lgn_f_customer_match') }} AS m ON m.business_id = l.business_id
LEFT JOIN {{ ref('lgn_f_validation') }} AS v ON v.business_id = l.business_id AND v.profile = l.profile
LEFT JOIN published AS pub ON pub.business_id = l.business_id
LEFT JOIN engine_exclusion AS xe ON xe.business_id = l.business_id
LEFT JOIN {{ ref('lgn_d_sf_status') }} AS sf ON sf.business_id = l.business_id AND sf.is_current = 1
LEFT JOIN {{ ref('lgn_a_search_area') }} AS sa
       ON sa.country = l.country AND sa.admin_code = b.subregion_code AND sa.level = 'SUBREGION'
LEFT JOIN {{ ref('lgn_a_strategic_zone') }} AS z ON z.country = l.country AND z.admin_code = b.subregion_code
LEFT JOIN country_words AS cw ON cw.country = toString(l.country)
LEFT JOIN country_segments AS cs ON cs.country = toString(l.country)
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
