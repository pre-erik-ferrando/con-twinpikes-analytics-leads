-- 2026-12-15: biz_lead_validation shows whom Sales Ops decides on: name, phone, website, region and subregion
-- of the lead (the client's request, decisiones.md). The engine copies them when it writes a row; this fills
-- the rows written before. pk_business_id stays (the engine's link to the lead). Hand-run, in order.

-- 1. the columns, after pk_business_id
ALTER TABLE fld_bizlgn.biz_lead_validation
    ADD COLUMN IF NOT EXISTS des_name Nullable(String) AFTER pk_business_id,
    ADD COLUMN IF NOT EXISTS des_phone Nullable(String) AFTER des_name,
    ADD COLUMN IF NOT EXISTS des_website Nullable(String) AFTER des_phone,
    ADD COLUMN IF NOT EXISTS des_region Nullable(String) AFTER des_website,
    ADD COLUMN IF NOT EXISTS des_subregion Nullable(String) AFTER des_region;

-- 2. python leadgen.py dbt   (the sources follow ddl.py)

-- 3. the existing rows: a lookup of every lead as lgn_v_lead shows it (one row per business and profile)
CREATE TABLE fld_bizlgn.tmp_lead_card ENGINE = Join(ANY, LEFT, business_id, profile) AS
SELECT pk_business_id AS business_id, toString(pk_profile) AS profile,
       CAST(des_name AS Nullable(String)) AS des_name, CAST(des_phone AS Nullable(String)) AS des_phone,
       CAST(des_website AS Nullable(String)) AS des_website, CAST(des_region AS Nullable(String)) AS des_region,
       CAST(des_subregion AS Nullable(String)) AS des_subregion
FROM fld_bizlgn.lgn_v_lead;

-- 4. fill them (a business absorbed by another is not in lgn_v_lead: its rows stay empty)
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE
    des_name = joinGet('fld_bizlgn.tmp_lead_card', 'des_name', pk_business_id, toString(pk_profile)),
    des_phone = joinGet('fld_bizlgn.tmp_lead_card', 'des_phone', pk_business_id, toString(pk_profile)),
    des_website = joinGet('fld_bizlgn.tmp_lead_card', 'des_website', pk_business_id, toString(pk_profile)),
    des_region = joinGet('fld_bizlgn.tmp_lead_card', 'des_region', pk_business_id, toString(pk_profile)),
    des_subregion = joinGet('fld_bizlgn.tmp_lead_card', 'des_subregion', pk_business_id, toString(pk_profile))
WHERE des_name IS NULL SETTINGS mutations_sync = 2;

-- 5. the lookup goes
DROP TABLE fld_bizlgn.tmp_lead_card;

-- 6. check: rows with and without a name (without: absorbed businesses only)
SELECT isNotNull(des_name) AS has_name, count() FROM fld_bizlgn.biz_lead_validation GROUP BY has_name;

-- 7. In Intelek, refresh the columns of the table: Name, Phone, Website, Region, Subregion (read-only).
