-- The engine's user (leadgen.py and dbt) develops and writes; replace the placeholders before sending.
GRANT r_fld_bizlgn TO <usr_leadgen>;

-- Intelek reads the consumption views and the configuration, and writes the editable tables (DT.2.7).
GRANT r_fld_bizlgn_read_all TO <usr_intelek>;
-- Intelek adds rows, and modifies and deletes them in place (by pk_row): one pk_row is one row (2026-12-10).
GRANT INSERT, ALTER UPDATE, ALTER DELETE ON fld_bizlgn.biz_lead_validation TO <usr_intelek>;
GRANT INSERT, ALTER UPDATE, ALTER DELETE ON fld_bizlgn.biz_capture_batch TO <usr_intelek>;
GRANT INSERT, ALTER UPDATE, ALTER DELETE ON fld_bizlgn.biz_run_approval TO <usr_intelek>;
GRANT INSERT, ALTER UPDATE, ALTER DELETE ON fld_bizlgn.biz_suppression_request TO <usr_intelek>;
GRANT INSERT, ALTER UPDATE, ALTER DELETE ON fld_bizlgn.biz_run_request TO <usr_intelek>;
-- Configuration edited from Intelek, the same way.
-- One line per table if the instance does not support wildcard table grants (ClickHouse >= 24.x does).
GRANT INSERT, ALTER UPDATE, ALTER DELETE ON fld_bizlgn.biz_cfg_* TO <usr_intelek>;
