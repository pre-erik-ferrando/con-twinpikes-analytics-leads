{#- The codes Intelek's maps "DACH, BE & NL Districts" and "… Regions" match a zone by (their key `hc-key`):
    district = country, a hyphen and the official district code (DE-09184, AT-207, CH-1901); region = its ISO 3166-2
    code, which the district code carries: AT's first digit is the state, DE's first two the Land, CH's code divided by
    100 the canton (BFS order). Checked against Intelek's code list on 22-12-2026: all 639 AT/DE/CH districts match.
    Empty without a district code, or for a country without the rule (BE and NL, not in use yet). -#}
{% macro lgn_subregion_map_code(country, code) -%}
if(notEmpty(ifNull({{ code }}, '')), concat(toString({{ country }}), '-', {{ code }}), NULL)
{%- endmacro %}

{% macro lgn_region_map_code(country, code) -%}
nullIf(multiIf(
    empty(ifNull({{ code }}, '')), '',
    toString({{ country }}) = 'AT', concat('AT-', substring({{ code }}, 1, 1)),
    toString({{ country }}) = 'DE', concat('DE-', arrayElement(
        ['SH', 'HH', 'NI', 'HB', 'NW', 'HE', 'RP', 'BW', 'BY', 'SL', 'BE', 'BB', 'MV', 'SN', 'ST', 'TH'],
        toUInt32OrZero(substring({{ code }}, 1, 2)))),
    toString({{ country }}) = 'CH', concat('CH-', arrayElement(
        ['ZH', 'BE', 'LU', 'UR', 'SZ', 'OW', 'NW', 'GL', 'ZG', 'FR', 'SO', 'BS', 'BL', 'SH', 'AR', 'AI', 'SG', 'GR',
         'AG', 'TG', 'TI', 'VD', 'VS', 'NE', 'GE', 'JU'],
        intDiv(toUInt32OrZero({{ code }}), 100))),
    ''), '')
{%- endmacro %}
