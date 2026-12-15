-- 2026-12-15: every search term names its country (the client's request, decisiones.md); none is left for
-- "every country" (NULL). The rows loaded with a NULL country become one row per country, from the
-- Countries column of TWP's Excel (tab Profiles & keywords): German AT, DE, CH; French CH, BE;
-- Dutch NL, BE; Italian CH. Hand-run, in order.

-- 1. what changes: NULL-country rows per language. Every language must be one of the four above
--    (anything else is not expanded and step 4 shows it)
SELECT pk_language, val_active, count() FROM fld_bizlgn.biz_cfg_search_term
WHERE pk_country IS NULL GROUP BY pk_language, val_active ORDER BY pk_language, val_active;

-- 2. one row per country, new pk_row (max + n); a row that already exists for that country is not repeated
INSERT INTO fld_bizlgn.biz_cfg_search_term
    (pk_row, pk_country, pk_language, pk_profile, pk_term, val_preselected, val_priority, des_notes, val_active, updated_by)
SELECT
    (SELECT max(pk_row) FROM fld_bizlgn.biz_cfg_search_term) + row_number() OVER (ORDER BY t.pk_row, c),
    c, t.pk_language, t.pk_profile, t.pk_term, t.val_preselected, t.val_priority, t.des_notes, t.val_active,
    'migration 2026-12-15'
FROM fld_bizlgn.biz_cfg_search_term AS t
ARRAY JOIN multiIf(t.pk_language = 'German', ['AT', 'DE', 'CH'], t.pk_language = 'French', ['CH', 'BE'],
                   t.pk_language = 'Dutch', ['NL', 'BE'], t.pk_language = 'Italian', ['CH'], emptyArrayString()) AS c
WHERE t.pk_country IS NULL
  AND (c, toString(t.pk_language), toString(t.pk_profile), t.pk_term) NOT IN (
      SELECT toString(pk_country), toString(pk_language), toString(pk_profile), pk_term
      FROM fld_bizlgn.biz_cfg_search_term WHERE pk_country IS NOT NULL);

-- 3. the NULL-country rows go
ALTER TABLE fld_bizlgn.biz_cfg_search_term DELETE WHERE pk_country IS NULL SETTINGS mutations_sync = 2;

-- 4. per country and language now; no NULL country left, and no term twice in a country
SELECT toString(pk_country) AS country, toString(pk_language) AS language, count() AS n,
       count() - uniqExact(pk_profile, pk_term) AS repeated
FROM fld_bizlgn.biz_cfg_search_term GROUP BY country, language ORDER BY country, language;

-- 5. In Intelek, the search terms table shows Country filled on every row.
