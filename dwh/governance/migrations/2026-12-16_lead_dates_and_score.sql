-- 2026-12-16: lgn_v_lead shows when a lead was captured, enriched and validated; biz_lead_validation shows when it
-- was enriched and its score (the client's request, decisiones.md). Hand-run, in order. Step 1 goes BEFORE the new
-- code runs (init and every insert name the new columns); no Save Validation until step 4 is done.

-- 1. the columns, after dt_captured_at. des_enriched_at is text: empty until the analysis, and Intelek could not save
--    edits when this table had a Nullable date (2026-12-15_validation_captured_at_not_null.sql).
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS des_enriched_at Nullable(String) AFTER dt_captured_at,
    ADD COLUMN IF NOT EXISTS val_score Nullable(Float64) AFTER des_enriched_at;

-- 2. with the new code: python leadgen.py init (creates lead_validated_out)

-- 3. the rows of the leads enriched before, from the same views lgn_v_lead reads
DROP TABLE IF EXISTS fld_bizlgn.tmp_lead_facts;
CREATE TABLE fld_bizlgn.tmp_lead_facts ENGINE = Join(ANY, LEFT, k) AS
SELECT concat(toString(e.business_id), '|', toString(e.profile)) AS k,
       CAST(toString(toDateTime(e.analysed_at)) AS Nullable(String)) AS enriched_at,
       CAST(s.total AS Nullable(Float64)) AS score
FROM fld_crplgn.lgn_d_enrichment AS e
LEFT JOIN fld_bizlgn.lgn_f_score AS s ON s.business_id = e.business_id AND s.profile = e.profile
WHERE isNotNull(e.profile)
SETTINGS join_use_nulls = 1;

ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE
    des_enriched_at = joinGet('fld_bizlgn.tmp_lead_facts', 'enriched_at', concat(pk_business_id, '|', toString(pk_profile))),
    val_score = joinGet('fld_bizlgn.tmp_lead_facts', 'score', concat(pk_business_id, '|', toString(pk_profile)))
WHERE 1 SETTINGS mutations_sync = 2;

DROP TABLE fld_bizlgn.tmp_lead_facts;

-- 4. the decisions already taken, so the next save does not give them its date. Known: the approvals of the rest of a
--    batch, which the engine wrote as rows of their own. The others were edited in place: date unknown (NULL).
INSERT INTO fld_bizlgn.lead_validated_out
    (validation_row, business_id, country, profile, decision, validated_at, run_id)
SELECT pk_row, toUInt64(pk_business_id), des_country, pk_profile, toString(des_decision),
       if(toString(des_decision) = 'ACCEPTED' AND ifNull(des_approval_scope, '') = 'REST_OF_BATCH', inserted_at, NULL),
       'migration_2026-12-16'
FROM fld_bizlgn.biz_lead_validation
WHERE toString(des_decision) != 'PENDING'
  AND pk_row NOT IN (SELECT validation_row FROM fld_bizlgn.lead_validated_out);

-- 5. check: enriched rows with date and score; decisions with and without a date
SELECT val_enrich, countIf(isNotNull(des_enriched_at)) AS with_date, countIf(isNotNull(val_score)) AS with_score, count()
FROM fld_bizlgn.biz_lead_validation GROUP BY val_enrich;
SELECT decision, isNotNull(validated_at) AS has_date, count() FROM fld_bizlgn.lead_validated_out GROUP BY decision, has_date;

-- 6. python leadgen.py dbt; in Intelek, reload biz_lead_validation (Enriched At and Score, read-only) and save an edit on
--    a lead with a score and on one without. If Intelek cannot save, do not drop the
--    columns by hand: the code writes them; the type is changed in ddl.py and here together.
