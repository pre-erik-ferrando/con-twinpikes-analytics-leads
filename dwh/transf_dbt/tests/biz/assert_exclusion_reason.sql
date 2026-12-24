-- Every lead the engine excluded (Excluded in …) or Rejected says why (lgn_v_lead.des_exclusion_reason; a Rejected one,
-- if Sales Ops gave a reason) and no lead in another state does. Rows returned = failures.
SELECT pk_business_id, pk_profile, des_status, des_exclusion_reason
FROM {{ ref('lgn_v_lead') }}
WHERE (des_status IN {{ lgn_engine_excluded() }} AND ifNull(des_exclusion_reason, '') = '')
   OR (des_status NOT IN {{ lgn_engine_excluded() }} AND des_status != 'Rejected' AND isNotNull(des_exclusion_reason))
