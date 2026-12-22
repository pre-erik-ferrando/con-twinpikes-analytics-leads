{#- lgn_v_lead's Auto-Excluded reason in a few words: biz_cfg_value_map AUTO_EXCLUSION_REASON of the lead's country
    (`cw.words`, joined by the view) before the common one (`auto_exclusion_words`), as config.scoped; NULL if neither
    has the key. Only for lgn_v_lead, which defines both. -#}
{% macro lgn_exclusion_words(key) -%}
coalesce(nullIf(cw.words[{{ key }}], ''), nullIf(auto_exclusion_words[{{ key }}], ''))
{%- endmacro %}
