-- 2026-12-02: Intelek reads the six views of DT.8.2 only (lgn_v_lead, lgn_v_lead_discarded,
-- lgn_v_validation_queue, lgn_v_category_pending, lgn_v_run_summary, lgn_v_coverage). dbt never drops a
-- view whose model was removed: these six were added without being in the definition. Hand-run.
-- Nothing reads them: the engine reads lgn_f_* and the score views, not these.

DROP VIEW IF EXISTS fld_bizlgn.lgn_v_map_zones;
DROP VIEW IF EXISTS fld_bizlgn.lgn_v_map_zones_month;
DROP VIEW IF EXISTS fld_bizlgn.lgn_v_map_leads;
DROP VIEW IF EXISTS fld_bizlgn.lgn_v_kpi_validation;
DROP VIEW IF EXISTS fld_bizlgn.lgn_v_published_customer_conflict;
DROP VIEW IF EXISTS fld_bizlgn.lgn_v_salesforce_export;
