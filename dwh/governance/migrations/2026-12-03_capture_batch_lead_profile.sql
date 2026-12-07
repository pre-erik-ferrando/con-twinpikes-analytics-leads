-- 2026-12-03: capture_batch_lead.profile is never NULL (a capture is always for one profile), so it stops being
-- Nullable; lgn_v_lead.pk_profile, a key column, becomes LowCardinality(String). Hand-run.

-- 1. must return 0 before step 2
SELECT count() FROM fld_opslgn.capture_batch_lead WHERE isNull(profile);

-- 2. ClickHouse asks for a DEFAULT to drop Nullable; it is removed right after (ddl.py has none)
ALTER TABLE fld_opslgn.capture_batch_lead MODIFY COLUMN profile LowCardinality(String) DEFAULT '';
ALTER TABLE fld_opslgn.capture_batch_lead MODIFY COLUMN profile REMOVE DEFAULT;

-- must return LowCardinality(String) and an empty default_expression
SELECT type, default_expression FROM system.columns
WHERE database = 'fld_opslgn' AND table = 'capture_batch_lead' AND name = 'profile';

-- 3. python leadgen.py dbt   (rebuilds the views; lgn_v_salesforce_export and lgn_a_category_of_interest are new)
