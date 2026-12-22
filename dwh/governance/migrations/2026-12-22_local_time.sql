-- 2026-12-22: the dates of the tables Intelek reads show on the users' clock, Europe/Berlin (the same as Madrid,
-- Vienna and Zurich), not UTC (decisiones.md). Hand-run, in order, once.
-- Run it when no run is going (lgn_v_run_summary: nothing RUNNING, AWAITING_BATCHES or COLLECTING), and deploy the
-- engine that writes local enriched_at at the same time: the old one would write UTC text after step 2.

-- 1. the time zone of each date column. A DateTime stores an instant: this changes how it is shown and parsed as
--    text, not what is stored, so it applies to every row already there. Defaults restated.
ALTER TABLE fld_bizlgn.biz_cfg_profile MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_search_term MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_search_area MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_category_rule MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_title_rule MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_pool_signal MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_brand MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_shared_domain MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_name_stopword MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_page_priority MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_matching_rule MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_source_column MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_strategic_zone MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_scoring_rule MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_rating_band MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_validation_reason MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_category_of_interest MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_sales_owner MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_export_column MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_value_map MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_legal_form MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_control_set MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_cfg_run_parameter MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN dt_captured_at DateTime('Europe/Berlin') DEFAULT now() SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_lead_validation MODIFY COLUMN dt_row_created_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_capture_batch MODIFY COLUMN dt_captured_at DateTime('Europe/Berlin') DEFAULT now() SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_run_approval MODIFY COLUMN inserted_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_suppression_request MODIFY COLUMN dt_requested_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;
ALTER TABLE fld_bizlgn.biz_run_request MODIFY COLUMN dt_requested_at DateTime64(3, 'Europe/Berlin') DEFAULT now64(3) SETTINGS alter_sync = 2;

-- 2. des_enriched_at is text written in UTC: rewritten on the local clock. NOT idempotent: run it once.
ALTER TABLE fld_bizlgn.biz_lead_validation
    UPDATE des_enriched_at = toString(toDateTime(des_enriched_at, 'UTC'), 'Europe/Berlin')
    WHERE des_enriched_at != '' SETTINGS mutations_sync = 2;

-- 3. the views: `python leadgen.py init` (recreates biz_*_current) and `python leadgen.py dbt` (the lgn_v_* views).

-- Check: the latest capture shows the local hour (one more than UTC in winter).
SELECT pk_capture_batch_id, dt_captured_at, toTimeZone(dt_captured_at, 'UTC') AS utc
FROM fld_bizlgn.biz_capture_batch ORDER BY dt_captured_at DESC LIMIT 1;
