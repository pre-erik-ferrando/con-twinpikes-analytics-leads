-- Every lead has one of the five states (lgn_v_lead.des_status). Rows returned = failures.
SELECT pk_business_id, pk_profile, des_status
FROM {{ ref('lgn_v_lead') }}
WHERE des_status NOT IN ('Pending', 'Auto-Excluded', 'Approved', 'Rejected', 'Published')
