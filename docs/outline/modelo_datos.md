# Modelo de datos

El contrato de cada tabla que escriben el motor o Intelek está en un solo sitio,
[`ddl.py`](../../dwh/transf_py/leadgen/ddl.py); las fuentes de dbt se generan de él. Nombres lógicos en el
código; en las tablas que lee o escribe Intelek (`biz_cfg_*`, `biz_lead_validation`, `lgn_v_*`), nombres
físicos de estilo A: clave `pk_`, texto `des_`, importe `imp_`, resto `val_`, fechas `dt_`. El país es siempre `des_country`, también donde es parte de la clave (desde el 15-12-2026).

## fld_landinglgn (tal cual)

`gmaps_place` (cada ficha, JSON íntegro), `upload_file` / `upload_row` (cada fichero subido y sus filas
tal cual: extracto de clientes, fichero de estados de Salesforce o listado propio, según `kind`),
`web_crawl`, `web_page` (HTML comprimido), `llm_request` (la petición exacta), `llm_response`,
`reference_geo` (límites oficiales en GeoJSON).

## fld_opslgn (control)

`pipeline_run` (una fila por cambio de estado), `config_snapshot` y `config_snapshot_row` (la copia de la configuración al arrancar cada ejecución), `search_query_log` (cada llamada al actor: la consulta, la entrada completa enviada, su
coste y lo que devolvió), `llm_batch`
(PREPARING antes de llamar al proveedor; el lote lleva este id como etiqueta, para encontrarlo si se pierde la respuesta del envío), `cost_ledger` (estimado y real; el real suma solo las llamadas pagadas de la ejecución, reintentos
incluidos, con el descuento de lote y los precios de lectura y escritura de caché, y no cuenta las respuestas reutilizadas),
`seed_load`, `export_log`, `capture_batch` y `capture_batch_lead` (una empresa puede estar en varias tandas).

## fld_bizlgn

| Grupo | Tablas |
|---|---|
| Configuración (Intelek) | 23 `biz_cfg_*` (las del anexo A) y sus vistas `biz_cfg_*_current` ([Configuración](configuracion.md)) |
| Escritas por Intelek | `biz_lead_validation` (una fila por lead: la decisión), `biz_capture_batch` (una fila por tanda, creada por el motor: qué tandas se enriquecen; `des_launched_from` dice si la captación se lanzó desde Intelek o desde la línea de comandos), `biz_run_approval`, `biz_suppression_request`, `biz_run_request` (peticiones de ejecución, DT.9.1), cada una con su vista `_current` (DT.1) |
| Clave primaria | Las 28 tablas que edita Intelek empiezan por `pk_row` (`UInt32`), su clave primaria: un número por fila, el máximo + 1 al crearla. Intelek modifica y borra esas filas en su sitio, y el motor también cambia un registro de configuración en su fila. Las tablas se ordenan por `pk_row`. La clave natural (`pk_country`, `pk_brand`…) dice de qué es el registro; si aparece en dos filas, vale la más reciente (vistas `lgn_a_*`) |
| Resultados del motor | `place_norm_out`, `business_link_out`, `business_identity_out` (empresas absorbidas y posibles duplicados), `customer_norm_out`, `customer_match_out`, `web_validation_out`, `export_lead_out` (con la puntuación congelada al exportar), `lead_validated_out` (cuándo Save Validation vio cada decisión de Sales Ops). Lo que es una regla sobre otras tablas no se guarda: las exclusiones (`lgn_f_exclusion`), los estados de Salesforce (`lgn_d_sf_status_row` con cada fila del fichero y sus avisos, `lgn_d_sf_status` por mes) y las categorías sin clasificar (`lgn_v_category_pending`) son vistas, y el motor las lee (`store.read_view`) |
| Hechos vigentes (dbt) | `lgn_f_rule_evaluation` (el filtro de relevancia: la única implementación, en SQL, con la configuración vigente, sobre los textos que el motor normaliza en `place_norm_out`), `lgn_f_customer_match`, `lgn_f_score` (la congelada al exportar, si no la viva), `lgn_f_exclusion`, `lgn_f_export_lead`, `lgn_f_validation` |
| Puntuación (dbt) | `lgn_f2_score_component` (un tramo por factor) y `lgn_f2_score` (total, rating, desglose): la única implementación de la puntuación, en SQL y con la configuración vigente (`lgn_a_scoring_rule`, `lgn_a_rating_band`, `lgn_a_brand`, `lgn_a_shared_domain`, `lgn_a_run_parameter`). El motor la lee (`store.lead_scores`) y la congela al exportar. `run_db_tests.sh` la comprueba contra lo que daba el motor en Python y contra los ejemplos de la definición |
| Consumo (dbt, lo que lee Intelek, DT.8.2) | `lgn_v_lead`, `lgn_v_lead_discarded`, `lgn_v_validation_queue`, `lgn_v_category_pending`, `lgn_v_run_summary`, `lgn_v_coverage`, `lgn_v_run_lead` (ejecuciones, sus leads y las subregiones en una vista, distinguidos por `des_row_type`: cada panel de Intelek lee una sola; ver decisiones) y `lgn_v_search_area` (una fila por subregión activa con su país y región, para elegir las áreas al lanzar, y la última tanda de búsqueda que la cubrió: `des_last_capture_batch_id`, `dt_last_captured_at`). `lgn_v_lead` tiene las columnas que enumera DT.8.2, con cada marca y la página donde se encontró (`des_competitor_brand_pages`, `des_fluidra_brand_pages`; vacía en los análisis anteriores al 07-12-2026); `pk_profile` nunca es nulo; `des_exclusion_reason` dice por qué se apartó el lead: el motivo de Sales Ops en un `Rejected`, unas palabras sobre la puerta del motor en un `Excluded in …` (textos en `biz_cfg_value_map` `AUTO_EXCLUSION_REASON`), vacía en los demás; los seis `val_points_*` son nulos, como `val_score`, si el lead no tiene puntuación; `des_language` es el idioma de su subregión, como en `lgn_v_search_area`; `des_industry_segment` (Pool Builder, Retailer, Architect u Other) sale de la categoría principal de Google con `biz_cfg_value_map` `INDUSTRY_SEGMENT` (también en `lgn_v_run_lead` y `lgn_v_validation_queue`); `dt_captured_at`, `dt_enriched_at` y `dt_last_validated_at` dicen cuándo se captó, cuándo se enriqueció y cuándo se validó por última vez su tanda |
| Exportación (dbt, DT.1.5.5) | `lgn_v_salesforce_export`: los leads Approved con los campos del fichero de Salesforce (propietario, Category of Interest, provincia, móvil…). `leadgen.py export` escribe los mismos valores; `run_db_tests.sh` comprueba que coinciden |

## Identidad

- `place_id`: una ficha de Google.
- `business_id`: una empresa, `cityHash64(place_id)` de su primera ficha, fijo para siempre. Una ficha
  nueva con un teléfono ya registrado hereda la empresa si el nombre se parece (≥ 30) o está a 500 m o
  menos; si no, quedan separadas y marcadas `is_merge_suspect`. Si una ficha une dos empresas, sobrevive
  la más antigua y la otra queda como alias. Todo lo de la absorbida (validaciones, exportaciones, análisis
  de la web, cruce con clientes, estados de Salesforce, puntuación congelada) pasa a la que sobrevive, también
  en cadena (A → B → C, hasta cuatro saltos en SQL): un lead exportado antes de la fusión no se exporta otra
  vez, y aparece una sola vez en `lgn_v_lead`.
- `lead_code`: `<país>-<business_id>`, el que viaja a Salesforce y vuelve en el fichero de estados de Salesforce.
- Grano de un lead: empresa × perfil (la misma empresa con dos perfiles se analiza y puntúa dos veces).
