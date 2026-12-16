-- 2026-12-16: the rows the engine added when approving, rejecting or reopening a lead said val_enrich = No although the lead
-- was enriched (fixed in steps/common.lead_cards). Corrects the rows written before. Hand-run, any time.

-- 1. Enriched on every lead with a website analysis for its profile
ALTER TABLE fld_bizlgn.biz_lead_validation UPDATE val_enrich = 'Enriched'
WHERE val_enrich != 'Enriched' AND (toUInt64(pk_business_id), toString(pk_profile)) IN
      (SELECT business_id, toString(profile) FROM fld_bizlgn.web_validation_out)
SETTINGS mutations_sync = 2;

-- 2. check: the leads per value
SELECT val_enrich, count() FROM fld_bizlgn.biz_lead_validation GROUP BY val_enrich;
