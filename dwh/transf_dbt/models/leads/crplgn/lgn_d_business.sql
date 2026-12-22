{{ config(materialized='view') }}
-- One real business (DT.4.2): the master listing (most filled fields, then most reviews, then the first place_id,
-- as identity.pick_master) governs name,
-- address, coordinates, website and main category; categories are the union; reviews the maximum, with that listing's
-- rating (a tie: the last place_id, as state.business_views). Closed only if every listing is.
SELECT
    bp.business_id                                                            AS business_id,
    any(p.country)                                                            AS country,
    argMin(p.name, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))                AS name,
    argMin(p.address, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))             AS address,
    argMin(p.street, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))              AS street,
    argMin(p.city, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))                AS city,
    argMin(p.postal_code, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))         AS postal_code,
    argMin(p.latitude, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))            AS latitude,
    argMin(p.longitude, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))           AS longitude,
    argMin(p.website, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))             AS website,
    argMin(p.domain, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))              AS domain,
    argMin(p.phone_e164, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))          AS phone_e164,
    argMin(p.phone_type, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))          AS phone_type,
    argMin(p.subregion_code, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))      AS subregion_code,
    argMin(p.municipality_code, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))   AS municipality_code,
    argMin(p.owner_description, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))   AS owner_description,
    argMin(p.main_category, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))       AS main_category,
    groupUniqArrayArray(p.categories)                                         AS categories,
    -- what the filter reads (lgn_f_rule_evaluation): the master's texts and every listing's categories
    argMin(p.name_norm, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id))           AS name_norm,
    argMin(p.owner_description_norm, (-toInt64(p.n_filled), -toInt64(coalesce(p.reviews_count, 0)), p.place_id)) AS owner_description_norm,
    arraySort(groupUniqArrayArray(p.categories_norm))                         AS categories_norm,
    max(p.reviews_count)                                                      AS reviews_count,
    argMax(p.rating, (coalesce(p.reviews_count, 0), p.place_id))                            AS rating,
    min(p.is_closed_permanently)                                              AS is_closed_permanently,
    max(p.is_closed_temporarily)                                              AS is_closed_temporarily,
    groupUniqArray(p.phone_e164)                                              AS phones,
    groupUniqArray(p.domain)                                                  AS domains,
    groupUniqArray(bp.place_id)                                               AS place_ids,
    count()                                                                   AS n_listings,
    min(p.first_seen_at)                                                      AS first_seen_at,
    max(p.last_seen_at)                                                       AS last_seen_at,
    toUInt8(bp.business_id IN (
        SELECT s.business_id FROM {{ source('engine', 'business_identity_out') }} AS s
        WHERE s.kind = 'MERGE_SUSPECT'))                                     AS is_merge_suspect
FROM {{ ref('lgn_d_business_place') }} AS bp
INNER JOIN {{ ref('lgn_d_place') }} AS p ON p.place_id = bp.place_id
GROUP BY bp.business_id
SETTINGS join_algorithm = 'hash'
