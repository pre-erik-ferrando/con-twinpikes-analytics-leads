{#- A date on the users' clock, ddl.LOCAL_TZ (tests check they agree): the engine's tables keep the server's, UTC.
    {{ lgn_local('x.inserted_at') }} -> toTimeZone(x.inserted_at, 'Europe/Berlin'); the same instant, read as local. -#}
{% macro lgn_local(expr) %}toTimeZone({{ expr }}, '{{ lgn_local_tz() }}'){% endmacro %}
{% macro lgn_local_tz() %}Europe/Berlin{% endmacro %}
