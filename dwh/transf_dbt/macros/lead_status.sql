{#- The statuses the engine sets on a lead it excludes (domain.ENGINE_EXCLUDED; ours, 24-12-2026), as a SQL tuple:
    des_status IN {{ lgn_engine_excluded() }}. Keep equal to domain.py. -#}
{% macro lgn_engine_excluded() -%}
('Excluded in capture', 'Excluded in enrichment', 'Excluded in validation')
{%- endmacro %}
