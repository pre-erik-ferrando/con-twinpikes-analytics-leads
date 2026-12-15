{#- Languages: the tables Intelek edits store the language's name (German), the SQL works with its code (de),
    as the engine does (domain.LANGUAGE_NAMES; tests/nodb/test_project_refs.py checks both lists match).
    Each language of a bilingual value ("German/French") is translated; anything else is left as it is. -#}

{% macro lgn_language_code(expr) -%}
if(isNull({{ expr }}), NULL, arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)),
    {{ ['german', 'french', 'italian', 'dutch', 'english'] }}, {{ ['de', 'fr', 'it', 'nl', 'en'] }}, trimBoth(x)),
    splitByRegexp('[/,]', assumeNotNull({{ expr }}))), '/'))
{%- endmacro %}

{% macro lgn_language_name(expr) -%}
if(isNull({{ expr }}), NULL, arrayStringConcat(arrayMap(x -> transform(lower(trimBoth(x)),
    {{ ['de', 'fr', 'it', 'nl', 'en'] }}, {{ ['German', 'French', 'Italian', 'Dutch', 'English'] }}, trimBoth(x)),
    splitByRegexp('[/,]', assumeNotNull({{ expr }}))), '/'))
{%- endmacro %}
