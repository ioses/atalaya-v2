{%- import "reports/_labels.html" as L -%}
{%- set r = doc.report -%}
{%- set s = doc.scenario_set -%}
{%- macro claim_line(item) -%}
{%- set c = item.claim -%}
- {% if c.kind.value == "judgment" %}**{{ _("Juicio") }} ({{ L.confidence_label(c.confidence.value if c.confidence else none) }}):** {% elif c.kind.value == "trend" %}*{{ _("Tendencia") }}:* {% endif %}{{ c.text }}{% if item.by_analyst %} {{ _("(analista)") }}{% endif %}{% for ref in item.references %} [^{{ ref.number }}]{% endfor %}
{%- endmacro -%}
{%- macro signpost_line(sc, g) -%}
- **{{ g["observable"] }}** — {{ _("umbral") }}: {{ g["threshold"] }} — {{ _("seguimiento") }}: {{ g["tracking_source"] }} ({{ sc["name"] }})
{%- endmacro -%}
# {{ _("Informe") }}: {{ r.topic.name }}

{{ _("Idioma") }}: {{ r.language }} · **{{ _("Fecha de corte de la evidencia") }}: {{ r.cutoff_at | utc }} UTC** · {{ _("Generado") }}: {{ r.created_at | utc }} UTC
{%- for section, items in doc.body_sections.items() %}

## {{ L.section_title(section.value) }}
{%- if section.value == "scenarios" and s %}

**{{ _("Pregunta focal") }}:** {{ s["focal_question"] }} ({{ _("horizonte") }} {{ s["horizon_year"] }})

| | A1 · {{ s["axis_a"]["pole_1"] }} | A2 · {{ s["axis_a"]["pole_2"] }} |
|---|---|---|
{%- for b in (1, 2) %}
| B{{ b }} · {{ s["axis_b"]["pole_" ~ b] }} |{% for a in (1, 2) %}{% for sc in s["scenarios"] if sc["pole_a"] == a and sc["pole_b"] == b %} {{ sc["name"] }} · {{ _("plausibilidad") }} {{ L.level_label(sc["plausibility"]) }} |{% endfor %}{% endfor %}
{%- endfor %}

{{ _("Eje A") }}: {{ s["axis_a"]["name"] }} · {{ _("Eje B") }}: {{ s["axis_b"]["name"] }}

*{{ _("Escenarios validados por el analista: son hipótesis, no previsiones. Narrativas, supuestos y justificaciones en el anexo A.") }}*
{%- endif %}
{%- if section.value == "signposts" and s %}
{% for sc, g in doc.key_signposts %}
{{ signpost_line(sc, g) }}
{%- endfor %}

*{{ _("Indicador clave de cada escenario; todos los indicadores en el anexo B.") }}*
{%- endif %}
{%- if items %}
{% for item in items %}
{{ claim_line(item) }}
{%- endfor %}
{%- endif %}
{%- endfor %}

# {{ _("Anexos") }}
{%- if s %}

## {{ _("A. Escenarios completos") }}
{%- for sc in s["scenarios"] %}

### {{ sc["name"] }} (A{{ sc["pole_a"] }} · B{{ sc["pole_b"] }})

*{{ _("Escenario validado por el analista; es una hipótesis, no una previsión.") }}*

{{ sc["narrative"] }}

**{{ _("Plausibilidad") }}:** {{ L.level_label(sc["plausibility"]) }} — {{ sc["plausibility_justification"] }}
{% for a in sc["assumptions"] %}
- {{ _("Supuesto") }} ({{ L.confidence_label(a["confidence"]) }}): {{ a["text"] }}
{%- endfor %}
{%- endfor %}

## {{ _("B. Todos los indicadores") }}
{% for sc in s["scenarios"] %}{% for g in sc["signposts"] %}
{{ signpost_line(sc, g) }}
{%- endfor %}{% endfor %}
{%- endif %}

## {{ _("C. Nota metodológica") }}
{% for line in L.methodology_notes(doc.snapshot, doc.model.model if doc.model else none, r.degraded_sources, r.dominance_warning).split("\n") %}
- {{ line }}
{%- endfor %}
{%- for item in doc.methodology_claims %}
{{ claim_line(item) }}
{%- endfor %}

## {{ _("D. Fuentes") }}
{% for d in doc.sources %}
- {{ d.source.name }} — {{ d.title or d.url }} — {{ d.url }} — {{ _("publicado") }}: {{ d.published_at | day if d.published_at else _("desconocida") }} — {{ _("recogido") }}: {{ d.retrieved_at | day }} — {{ _("licencia") }}: {{ d.license or _("desconocida") }} — {{ _("fiabilidad") }}: {{ doc.reliability_of(d) }}
{%- endfor %}

## {{ _("E. Notas con citas") }}
{% for ref in doc.references %}
[^{{ ref.number }}]: "{{ ref.quote }}" — {{ ref.document.source.name }} [{{ ref.rating }}], {{ ref.document.url }} ({{ _("recogido") }} {{ ref.document.retrieved_at | day }})
{%- endfor %}
