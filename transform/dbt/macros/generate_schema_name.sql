{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set target_schema = modules.re.sub('[^A-Za-z0-9_]+', '_', target.schema | trim).strip('_') | lower -%}
    {%- if custom_schema_name is none -%}
        {{ target_schema }}
    {%- else -%}
        {%- set layer_schema = modules.re.sub('[^A-Za-z0-9_]+', '_', custom_schema_name | trim).strip('_') | lower -%}
        {{ target_schema }}_{{ layer_schema }}
    {%- endif -%}
{%- endmacro %}
