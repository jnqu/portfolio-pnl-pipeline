{#
    By default, dbt names schemas <target schema>_<custom schema>,
    e.g. "dbt_dev_staging". This override uses just the custom
    schema name ("staging") when one is set.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}