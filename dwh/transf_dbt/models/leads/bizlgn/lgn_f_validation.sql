{{ config(materialized='view') }}
-- The current Sales Ops decision per business and profile (biz_lead_validation, written by Intelek; its ids are
-- text there, because a browser rounds numbers above 2^53):
-- last row by (row_created_at, reviewed_by). The alias is resolved BEFORE taking the last row, so a merged
-- business keeps one decision (the latest of its own and its absorbed businesses'), never two rows. A
-- DUPLICATE rejection of an absorbed business does not follow it: it is the merge itself, not a decision
-- on the surviving business (state.current_validations).
-- validated_at: when Save Validation first saw this decision (lead_validated_out); NULL while it is PENDING, not
-- saved yet, or decided before 2026-12-16 in Intelek. row_created_at is when the row was created, not decided:
-- Intelek edits it in place. The tuple keeps a NULL date (argMax skips NULLs and would take an older decision's).
SELECT
    v.business_id                                                 AS business_id,
    v.profile                                                     AS profile,
    argMax(v.country, (v.row_created_at, v.reviewed_by))             AS country,
    argMax(v.decision, (v.row_created_at, v.reviewed_by))            AS decision,
    argMax(v.exclusion_reason, (v.row_created_at, v.reviewed_by))    AS exclusion_reason,
    argMax(v.customer_code, (v.row_created_at, v.reviewed_by))       AS customer_code,
    argMax(v.duplicate_of, (v.row_created_at, v.reviewed_by))        AS duplicate_of,
    argMax(v.comment, (v.row_created_at, v.reviewed_by))             AS comment,
    argMax(v.approval_scope, (v.row_created_at, v.reviewed_by))      AS approval_scope,
    argMax(v.reviewed_by, (v.row_created_at, v.reviewed_by))         AS reviewed_by,
    max(v.row_created_at)                                            AS row_created_at,
    argMax(v.capture_batch_id, (v.row_created_at, v.reviewed_by))    AS capture_batch_id,
    argMax(tuple(v.validated_at), (v.row_created_at, v.reviewed_by)).1 AS validated_at
FROM (
    SELECT
        coalesce(al.surviving_id, toUInt64(src.pk_business_id))   AS business_id,
        src.pk_profile                                            AS profile,
        src.des_country                                           AS country,
        toString(src.des_decision)                                          AS decision,
        src.des_exclusion_reason                                  AS exclusion_reason,
        src.des_customer_code                                     AS customer_code,
        toUInt64OrNull(src.val_duplicate_of)                      AS duplicate_of,
        src.des_comment                                           AS comment,
        src.des_approval_scope                                    AS approval_scope,
        src.des_capture_batch_id                                  AS capture_batch_id,
        src.des_reviewed_by                                       AS reviewed_by,
        if(vd.decision = toString(src.des_decision), vd.validated_at, NULL) AS validated_at,
        src.dt_row_created_at                                     AS row_created_at
    FROM {{ source('writeback', 'biz_lead_validation') }} AS src
    LEFT JOIN {{ ref('lgn_d_business_alias') }} AS al ON al.old_id = toUInt64(src.pk_business_id)
    LEFT JOIN (
        SELECT d.validation_row AS validation_row, d.business_id AS business_id, d.profile AS profile,
               argMax(toString(d.decision), d.save_no) AS decision,
               argMax(tuple(d.validated_at), d.save_no).1 AS validated_at
        FROM {{ source('engine', 'lead_validated_out') }} AS d
        GROUP BY d.validation_row, d.business_id, d.profile
    ) AS vd ON vd.validation_row = src.pk_row AND vd.business_id = toUInt64(src.pk_business_id)
           AND vd.profile = src.pk_profile
    WHERE NOT (isNotNull(al.surviving_id) AND toString(src.des_decision) = 'EXCLUDED'
               AND ifNull(src.des_exclusion_reason, '') = 'DUPLICATE')
) AS v
GROUP BY v.business_id, v.profile
SETTINGS join_use_nulls = 1, join_algorithm = 'hash'
