-- Every lead has one of the seven states (lgn_v_lead.des_status, domain.LEAD_STATUSES). Rows returned = failures.
SELECT pk_business_id, pk_profile, des_status
FROM {{ ref('lgn_v_lead') }}
WHERE des_status NOT IN ('Pending', 'Approved', 'Rejected', 'Published') AND des_status NOT IN {{ lgn_engine_excluded() }}
