-- 2026-12-15: the language columns of the tables Intelek edits hold the language's name (German, French,
-- Italian, Dutch, English) instead of its code; the engine translates (store.py, macro lgn_language_code).
-- A bilingual area (de/fr) becomes German/French. Hand-run. Safe in either order with the code: it reads
-- codes and names alike.

-- 1. what changes: every distinct value now
SELECT 'biz_cfg_search_term' AS t, pk_language AS v, count() FROM fld_bizlgn.biz_cfg_search_term GROUP BY v ORDER BY v;
SELECT 'biz_cfg_category_rule' AS t, pk_language AS v, count() FROM fld_bizlgn.biz_cfg_category_rule GROUP BY v ORDER BY v;
SELECT 'biz_cfg_pool_signal' AS t, pk_language AS v, count() FROM fld_bizlgn.biz_cfg_pool_signal GROUP BY v ORDER BY v;
SELECT 'biz_cfg_name_stopword' AS t, pk_language AS v, count() FROM fld_bizlgn.biz_cfg_name_stopword GROUP BY v ORDER BY v;
SELECT 'biz_cfg_search_area' AS t, des_default_language AS v, count() FROM fld_bizlgn.biz_cfg_search_area GROUP BY v ORDER BY v;

-- 2. codes to names (in place: Intelek's tables are edited by pk_row)
ALTER TABLE fld_bizlgn.biz_cfg_search_term UPDATE pk_language = arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)), ['de', 'fr', 'it', 'nl', 'en'], ['German', 'French', 'Italian', 'Dutch', 'English'], trimBoth(x)), splitByRegexp('[/,]', pk_language)), '/')
    WHERE 1 SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_category_rule UPDATE pk_language = arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)), ['de', 'fr', 'it', 'nl', 'en'], ['German', 'French', 'Italian', 'Dutch', 'English'], trimBoth(x)), splitByRegexp('[/,]', assumeNotNull(pk_language))), '/')
    WHERE pk_language IS NOT NULL SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_pool_signal UPDATE pk_language = arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)), ['de', 'fr', 'it', 'nl', 'en'], ['German', 'French', 'Italian', 'Dutch', 'English'], trimBoth(x)), splitByRegexp('[/,]', pk_language)), '/')
    WHERE 1 SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_name_stopword UPDATE pk_language = arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)), ['de', 'fr', 'it', 'nl', 'en'], ['German', 'French', 'Italian', 'Dutch', 'English'], trimBoth(x)), splitByRegexp('[/,]', assumeNotNull(pk_language))), '/')
    WHERE pk_language IS NOT NULL SETTINGS mutations_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_search_area UPDATE des_default_language = arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)), ['de', 'fr', 'it', 'nl', 'en'], ['German', 'French', 'Italian', 'Dutch', 'English'], trimBoth(x)), splitByRegexp('[/,]', assumeNotNull(des_default_language))), '/')
    WHERE des_default_language IS NOT NULL SETTINGS mutations_sync = 2;

-- 3. step 1 again: only names (and NULL) left
SELECT * FROM (
    SELECT 'biz_cfg_search_term' AS t, toString(pk_language) AS v, count() AS n FROM fld_bizlgn.biz_cfg_search_term GROUP BY v
    UNION ALL SELECT 'biz_cfg_category_rule', toString(pk_language), count() FROM fld_bizlgn.biz_cfg_category_rule GROUP BY pk_language
    UNION ALL SELECT 'biz_cfg_pool_signal', toString(pk_language), count() FROM fld_bizlgn.biz_cfg_pool_signal GROUP BY pk_language
    UNION ALL SELECT 'biz_cfg_name_stopword', toString(pk_language), count() FROM fld_bizlgn.biz_cfg_name_stopword GROUP BY pk_language
    UNION ALL SELECT 'biz_cfg_search_area', toString(des_default_language), count() FROM fld_bizlgn.biz_cfg_search_area GROUP BY des_default_language
)
ORDER BY t, v;
-- 4. python leadgen.py dbt
