# Decisiones

Dónde y por qué el código se aparta de la definición v3.3 y de la revisión técnica de la v3.2, y lo que queda
pendiente de TWP o Fluidra. Las marcas son las del Word: [PROPUESTA] valor nuestro que TWP valida,
[PENDIENTE TWP] dato que TWP enviará, [PENDIENTE] decisión abierta.

## Cambios sobre la idea de TWP, paso a paso

Todo lo que el proceso hace distinto de lo que TWP definió, o que creemos que debería cambiar, por paso.
Estado: **Hecho** (ya en el código o la configuración), **Propuesto** (nuestro, falta que TWP lo confirme),
**Preguntado** (esperando respuesta de TWP o Fluidra). El detalle técnico está en las tablas de más abajo.

### 1. Captación (Google Maps, Apify)

| Cambio | Estado | Por qué |
|---|---|---|
| La zona se envía como contorno del mapa, no por nombre | Hecho | Por nombre, el actor devuelve 0 fichas |
| Captación y enriquecimiento son dos ejecuciones separadas | Hecho | El modelo en lote puede tardar horas |
| Coste alto, o extracto de clientes antiguo o inexistente: además de aprobarse mientras la captación espera en `NEEDS_APPROVAL` (como dice la definición), se puede aprobar al lanzarla (`--approve-cost`, `--approve-stale-extract`) | Hecho (02-12) | Quien lanza la captación suele ser quien la aprueba: así no hace falta un `resume` |
| Un mismo idioma del actor para todas las búsquedas (Suiza francesa e italiana) | Por comprobar | Las categorías de TWP solo están en alemán |

### 2. Filtro de relevancia

| Cambio | Estado | Por qué |
|---|---|---|
| `Generalunternehmer` pasa de CONDITIONAL a INCLUDE | Hecho (decisión de TWP, 25-11) | Se excluía a GAD Bau (Carintia) sin motivo |
| Una exclusión por categoría CONDITIONAL sin palabra de piscina dice el motivo (`CATEGORY_CONDITIONAL_NO_POOL_SIGNAL`) | Hecho (25-11) | Antes salía `NO_RULE_FIRED`, sin motivo |
| `badeteich` como palabra de piscina | Hecho, propuesto (25-11): falta que TWP lo confirme | Se excluyó a un constructor de Badeteiche en Rosenheim |
| Categorías sin clasificar (`Metallbauunternehmen`, `Hersteller`), fichas sin categoría, «Therme» como regla dura, tiendas de whirlpools | Preguntado (24-11) | Negocios de piscinas que el filtro aparta |

### 3. Cruce con clientes de Fluidra

| Cambio | Estado | Por qué |
|---|---|---|
| El motivo del cruce está en inglés | Hecho | La DataApp y Salesforce están en inglés |
| Identificadores de las sociedades de Fluidra; extractos de AT y CH más recientes | Preguntado (19-11) | Sin ellos, falta una señal y hay que aprobar extractos antiguos |
| Nueva señal `NAME_CONTAINED` [PROPUESTA]: si el nombre del cliente tiene al menos dos palabras distintivas, todas están en el nombre del lead y coincide el código postal o la ciudad, es cliente sin pasar por el modelo. Si no, no hace nada (ni candidato) | Hecho (30-11) | La primera versión (una palabra bastaba y sin misma zona iba de candidato) marcó como clientes a jardineros por «Gartengestaltung» o «Landschaftsbau»: el recruce no llama al modelo y un candidato sin respuesta cuenta como cliente. «Max und Michi - Poolbau» (Rosenheim) salió como lead siendo el cliente 500113022 «MAX UND MICHI» (83101): la palabra «Poolbau» bajaba la similitud a 76, por debajo de 85, y no llegaba ni al modelo |

### 4. Rastreo de la web

Sin cambios sobre la definición.

### 5. Modelo (validación, tipo, marcas, datos)

| Cambio | Estado | Por qué |
|---|---|---|
| No es lead quien solo hace cubiertas o cerramientos | Hecho, a petición de TWP (25-11) | Salían como leads (SIGMA, cubiertas) |
| Quien repara piscinas vuelve a ser lead (el 25-11 se había excluido); reparar robots es WEAK_UNVERIFIED, como en la definición | Hecho, a petición de TWP (30-11) | TWP define el perfil ideal como quien «vende productos de piscina, instala, repara o mantiene piscinas» |
| Segunda comprobación con el modelo: una llamada aparte, para los leads VALID (y desde el 01-12 los REVIEW con contenido, ver más abajo), con su propio modelo (`llm_check_model`; de momento el mismo, `gpt-6.2-sol`: un modelo pequeño se equivoca más en los casos dudosos, y lo que descarta no lo ve nadie; se cambiará solo si acierta en los leads que Sales Ops ya decidió), que pregunta si la empresa encaja en el perfil ideal de TWP (ver la fila siguiente). Un NO deja el lead NOT_VALID con el motivo «Second check: …». Siempre DIRECT, un reintento; si falla, el lead queda como dijo el primer análisis, con aviso. Su respuesta se reutiliza mientras no cambien su prompt, el modelo ni el contenido | Hecho, a petición de TWP (30-11) | Reducir falsos positivos con una segunda opinión independiente |
| La segunda comprobación usa el perfil ideal que describió TWP: empresa profesional B2B cuya actividad principal, o una línea relevante, es la piscina y el wellness acuático, y que compra producto de forma recurrente para revenderlo o instalarlo. Entran constructores, instaladores y reformistas, mantenimiento y tiendas especializadas (independientes, franquicia o central de compras). Paisajistas, construcción, multiservicios, riego, climatización y spa solo entran si cumplen el criterio de foco. Fuera: particulares, clientes finales institucionales (hoteles, municipios, comunidades de vecinos), grandes superficies y quien hace piscinas de forma puntual o subcontratada. Cambia `check_version`: los leads ya enriquecidos se vuelven a comprobar con `--reread` | Hecho, a petición de TWP (01-12) | El texto de TWP va literal, en castellano, dentro del prompt (`CHECK_PROFILE` en `prompt.py`); las reglas de alrededor, en inglés |
| Criterio de foco: «la piscina supone ≥30–50 % de la facturación» pasa a «la piscina es claramente una de sus actividades principales, no algo puntual» (una regla del prompt, después del texto de TWP, que no se toca); los otros tres (personal técnico de piscinas, sección de piscina en tienda o web, cartera de mantenimiento) quedan como los dio TWP | Hecho (01-12): falta que TWP lo confirme | La facturación no se ve en la web |
| «Key accounts ya gestionados centralmente»: el modelo no sabe cuáles son; de momento solo se excluyen las grandes superficies | Pendiente de la lista de TWP | Una lista de cuentas es configuración, no algo que el modelo deba adivinar |
| La segunda comprobación también cubre los leads REVIEW con contenido en la web: un NO los deja NOT_VALID y un SÍ los deja en REVIEW (nunca los sube a VALID). Los REVIEW sin contenido (sin web o rastreo sin páginas) no se comprueban y siguen para Sales Ops, como dice la definición. Una web que solo devuelve un aviso (marcos, navegador no compatible) sí tiene una página: se comprueba y el NO la deja NOT_VALID (Sax, Viena, 01-12); aceptado, sin una tercera respuesta «no se sabe» | Hecho (01-12), decisión nuestra a partir de lo que pidió TWP | TWP: «la comprobación servirá para minimizar falsos positivos», y un REVIEW también llega a Sales Ops. Sin contenido, el modelo no tiene nada que juzgar y siempre diría NO |
| Las cubiertas y cerramientos siguen fuera en la segunda comprobación, aunque el texto de TWP no los nombra | Hecho (01-12) | Decisión de TWP del 25-11 |
| Consejos o guías publicados en la web no cuentan como servicio | Hecho, propuesto (25-11): falta que TWP lo confirme | El modelo los tomaba por limpieza de piscinas |
| OpenAI `gpt-6.2-sol`, sin temperatura, esfuerzo `low` | Hecho (20-11) | La clave disponible es de OpenAI; los modelos actuales no aceptan temperatura 0 |
| Caso conocido: el taller de robots de Klagenfurt sigue saliendo como lead (WARM 21) | Lo rechaza Sales Ops | Tres versiones del prompt no lo corrigen; seguir cambiándolo arriesga a otros leads |

### 6. Puntuación

| Cambio | Estado | Por qué |
|---|---|---|
| Un lead en revisión sin pasar por el modelo (sin web ni candidatos de cliente) también se puntúa | Hecho | Para que aparezca en la cola de validación |

### 7. Validación de Sales Ops

| Cambio | Estado | Por qué |
|---|---|---|
| Sales Ops elige en Intelek qué leads se enriquecen: la captación deja una fila PENDING por lead en `biz_lead_validation` con `val_enrich = 0`; quien marca `1` decide. Una petición `ENRICH` en `biz_run_request` (una por tanda, `des_capture_batch_id`) enriquece solo los marcados; lo que no se marca, aunque un filtro lo oculte, no se enriquece ni se paga. Un lead con decisión (rechazado o aprobado) la conserva | Hecho (15-12-2026) | Lo pide el cliente: rechazar antes de pagar el análisis. DF.4 pone la validación después del enriquecimiento y no describe elegir antes; tampoco lo impide. Migración `2026-12-15_enrich_marks.sql` |
| Sales Ops puede corregir una exclusión suya (la definición la hace permanente); las de Salesforce sí son permanentes | Hecho | Una corrección no se podía deshacer |
| Un aprobado vuelve a revisión con `reopen` mientras no se exporta | Hecho | Revisión técnica |
| `reopen` de un rechazo `ALREADY_CUSTOMER` retira también la corrección del cruce que creó | Hecho (26-11) | Si no, el lead quedaba como cliente para siempre y no volvía a la cola |
| Un rechazo `DUPLICATE` fusiona la empresa con la que queda sin excluir a esta; `reopen` deshace la fusión | Hecho (26-11) | Antes, la exclusión pasaba a la empresa que queda y la absorbida volvía a la cola |

### 8. Exportación a Salesforce

| Cambio | Estado | Por qué |
|---|---|---|
| Si la carga del fichero falla, `confirm-export --status FAILED` saca sus leads de Published para volver a exportarlos | Hecho (02-12) | La definición no prevé que falle la carga; sin esto, un lead de una carga fallida no llegaría nunca a Salesforce |
| Propietario por defecto por país mientras Fluidra no rellene la tabla de comerciales | Preparado: falta el nombre | La pestaña está vacía en el Excel v4. El código lo admite (fila sin subregión en `biz_cfg_sales_owner`), pero nadie ha dado ese propietario: hasta entonces la exportación se bloquea |
| Sin destino COCKPIT; el cockpit carga el fichero de Salesforce | Hecho | Definición v3.3 |

## Desviaciones de la definición

| Tema | La definición dice | El código hace | Por qué |
|---|---|---|---|
| Reparto Python / dbt (DT.1.6) | Tres pasos en Python; normalización, filtro, cruce y puntuación en dbt | Python: normalización, identidad, cruce con clientes, rastreo y modelo. dbt: el filtro (`lgn_f_rule_evaluation`), la puntuación (`lgn_f2_score`), las exclusiones y los estados de Salesforce, cada uno con una sola implementación, que el motor lee. La puntuación se congela al exportar (`export_lead_out`). Sin las vistas, `precheck`, `enrich` y `export` se detienen y piden `python leadgen.py dbt`. Si se cumplen varias categorías o reglas de título, se informa la primera por orden alfabético. `run_db_tests.sh` compara cada vista con una copia en Python que solo usan las pruebas (`tests/sql_reference.py`) | Libphonenumber, la similitud de nombres y la identidad estable no existen en el SQL de ClickHouse. El filtro y la puntuación son reglas sobre `biz_cfg_*` que TWP irá ajustando: en SQL se leen junto a los demás modelos, y aplicar un cambio de reglas es volver a lanzar dbt. Decidido el 19-11-2026, aplicado el 23-11-2026 |
| Tablas (DT.2) | Por fichero subido, una tabla de fichero y otra de filas; `gmaps_run`, `landing_meta`, `suppression_list`; una tabla por lista de configuración | 51 tablas (eran 64). Un solo par `upload_file` / `upload_row` con `kind`; la llamada a Apify son columnas de `search_query_log`; alias y posibles duplicados en `business_identity_out`. Las cinco listas simples de configuración se unieron en `biz_cfg_word_list` el 23-11-2026 y vuelven a ser las cinco tablas del anexo A desde el 02-12-2026. Lo que es una regla sobre otras tablas (exclusiones, estados de Salesforce, categorías sin clasificar) es una vista, no una tabla | Tablas con la misma forma, o que nada leía, son más tablas sin más información. Intelek no leía ninguna de las quitadas. Migraciones del 23-11-2026 y del 02-12-2026 en `dwh/governance/migrations/` |
| Exclusiones (DT.8.1, DT.8.4) | Una exclusión es permanente | Salesforce: un lead DISCARDED en algún mes queda excluido para siempre, aunque un mes posterior diga otra cosa. Sales Ops: cuenta su decisión vigente; si corrige un EXCLUDED, el lead deja de estar excluido. `apply-sf-status` ya solo registra los «ya cliente» como corrección del cruce; la exclusión se ve en cuanto se carga el fichero | Antes se copiaban a `exclusion_out` al sincronizar, y una corrección de Sales Ops no se podía deshacer. Ahora se leen de su origen |
| Zona de búsqueda en Apify (DT.3.2) | Campos estructurados (`countryCode`, `state`, `county`, `city`), nunca texto libre | Se envía el contorno oficial de la zona (`customGeolocation`), simplificado a unos 100 m (`apify_outline_tolerance_deg`, [PROPUESTA]); un Land es la unión de sus distritos. Sin contorno cargado, la captación falla antes de gastar. El listado propio (IMPORT_LIST) busca una empresa concreta y no tiene contorno: manda «ciudad, país» como texto libre (`locationQuery`) y luego comprueba nombre, teléfono o web | Con los campos por nombre, el actor (versiones 0.14.792 y 0.14.793) descarta todas las fichas por fuera de zona y devuelve 0; con el contorno devuelve las de Graz (pruebas del 18-11-2026, `exploration/findings.md`). Sigue sin texto libre. Avisar a TWP |
| Importación automática (paso 0, DT.1.6) | El paso de carga lee solo la carpeta compartida del SharePoint: ficheros de clientes y fichero de estados de Salesforce | Por ahora por comando: `load-customers` y `load-sf-status`. El fichero de estados ya va a sus tablas (`upload_file`, `upload_row` → `lgn_d_sf_status`) con sus efectos | La carpeta, sus permisos y cada cuánto se lee están [PENDIENTE] en la propia definición; el Insight Generator, que cita como modelo, no tiene esa importación |
| Captación y enriquecimiento (DT.9) | La parte II describe una sola ejecución con fases A y B | Dos ejecuciones separadas (CAPTURE y ENRICH), como las pantallas de la parte I | El enriquecimiento va al modelo en modo BATCH, más barato, y puede tardar horas; la captación no tiene que esperarlo |
| Cruce espacial (DT.1.2) | Diccionario polygon de ClickHouse | Punto en polígono en Python (`geo.py`) contra los GeoJSON oficiales de `reference_geo` | Mismo resultado sin depender de un diccionario que hay que pedir al administrador; probado sin base de datos |
| Tablas creadas en un hook de dbt (DT.2.1) | `CREATE TABLE IF NOT EXISTS` en el arranque de dbt | `leadgen.py init` (desde `ddl.py`), y dbt las declara como fuentes | El motor escribe en landing y ops antes de que dbt corra; un único contrato de tablas genera DDL, vistas `_current` y fuentes de dbt |
| Instantánea de configuración en stg (DT.2.6) | stg resuelve la configuración con `snapshot_id` | El motor copia la configuración al arrancar cada ejecución (`ops.config_snapshot_row`) y usa esa copia en Python (cruce, rastreo, prompt, costes), también al reanudarla. El filtro y la puntuación son vistas de dbt y usan la configuración vigente al leerlas, también dentro de una ejecución | Intelek modifica las filas en su sitio (10-12-2026): filtrar por fecha de inserción ya no reconstruye la configuración de un momento. Filtrar cada vista por instantánea complicaría todas las vistas de configuración |
| Tipo nullable de baja cardinalidad (anexo A) | `Nullable(LowCardinality(String))` | `LowCardinality(Nullable(String))` | ClickHouse solo admite ese anidamiento |
| Temperatura 0 y sin razonamiento extendido (DT.10.1) | Temperatura 0; sin razonamiento | Sin temperatura; `effort = low` | Los modelos actuales rechazan los parámetros de muestreo y no permiten desactivar el razonamiento; `llm_max_tokens_out` (2.000) tiene que dejarle sitio: vigilar las respuestas cortadas en el piloto |
| Modelo (DT.10.1, [PENDIENTE]) | Configurable, Anthropic u OpenAI | Los dos implementados (`llm_provider`). Elegido OpenAI, `gpt-6.2-sol` (gama media: 2 USD / 10 USD por millón de tokens de entrada / salida, la mitad en lote), con esfuerzo `low` y salida JSON estricta; las respuestas no se guardan en OpenAI (`store: false`) | Decisión del 20-11-2026 [PROPUESTA]: la clave disponible es de OpenAI. Cambiar de proveedor o de modelo es configuración (`llm_provider`, `llm_model`, `llm_price_*`) |
| Pantallas de Intelek (DF.13) | Lanzar, validar, exportar y cargar ficheros desde la DataApp | Vistas `lgn_v_*` listas; el lanzamiento y la carga de ficheros por línea de comandos | Revisión DT.9: spike con Intelek antes de comprometer pantallas |
| Prefijos de fecha | Estilo A: pk_, des_, imp_, val_ | Las fechas de las vistas llevan `dt_` | Convención del repositorio de TWP (`dt_target_month`); [PENDIENTE] confirmarlo (DT.1.1.3) |
| Motivo legible del cruce (DT.5.7) | Ejemplo en castellano | En inglés ("VAT matches customer 12345 (subsidiary AT), …") | La DataApp y Salesforce de Central Europe están en inglés |
| Cubiertas en el prompt (DT.10) | Es lead quien «mantiene, limpia o repara» piscinas; la reparación de robots y las cubiertas o cerramientos son WEAK_UNVERIFIED | No es lead (NOT_VALID) quien solo vende, fabrica o instala cubiertas, cerramientos o techos de piscina. La reparación vuelve a ser como en la definición (TWP, 30-11-2026). Cambia `prompt_version`, así que el modelo vuelve a analizar todas las empresas | Pedido por TWP, aplicado el 25-11-2026 (del 25-11 al 30-11 también se excluyeron los reparadores) |
| Segunda comprobación (DT.10) | Una sola llamada al modelo por empresa | Una segunda llamada para cada lead VALID y cada REVIEW con contenido en la web, con el perfil ideal que describió TWP el 01-12-2026 (ver «5. Modelo»); la facturación del criterio de foco se sustituye por lo que se ve en la web | Pedido por TWP el 30-11-2026 para reducir falsos positivos |
| Palabras de piscina del filtro | `pool`, `schwimmbad`, `schwimmbecken`, `schwimmteich`, `naturpool` | Se añade `badeteich` (sinónimo de Schwimmteich) | En Rosenheim (DE, 25-11-2026) se excluyó a un constructor de Badeteiche, que el prompt da por válido. [PROPUESTA] decidido el 25-11-2026 |
| Ejecución COMPLETE (DT.9.2, DT.9.4, DT.9.5) | Una ejecución: estimación de todo el coste y una aprobación al arrancar, fase A (captación, filtrado, primer cruce, rastreo, preparación y envío al modelo), `AWAITING_BATCHES`, fase B (recogida, segundo cruce, puntuación), `CLOSED`; otra aprobación solo si los tokens contados superan lo aprobado en más de `cost_overrun_ratio` | Igual para la ejecución COMPLETE, la que ve Intelek (`steps/complete.py`, estados `PHASE_A_RUNNING` y `PHASE_B_RUNNING`). Por dentro hace su trabajo con una captación y un enriquecimiento propios (`parent_run_id` en su petición), que reciben sus aprobaciones y no se paran solos; su coste real se suma a la COMPLETE en `lgn_v_run_summary`. La estimación al arrancar cuenta como lead cada resultado de cada búsqueda (consultas × tope), porque aún no se sabe cuántos pasarán el filtro: es el máximo. `capture` y `enrich` siguen sueltos, con sus estados `RUNNING`, `AWAITING_BATCHES` y `COLLECTING` | Revisión técnica: las dos fases eran dos ejecuciones; desde el 09-12-2026 la COMPLETE las junta como pide la definición. Las ejecuciones anteriores al 02-12-2026 pueden tener `AWAITING_COST_APPROVAL`, el nombre anterior de `NEEDS_APPROVAL` |
| Tablas de configuración (anexo A) | Claves, columnas y tipos del anexo A | Como el anexo desde el 02-12-2026 (las cinco listas en sus tablas; claves de `shared_domain`, `page_priority`, `validation_reason` y `source_column` sin país; sin `applies_to_profiles`), salvo: (1) por el Excel de inputs v4, que manda (DF.14): `profile` y `preselected` en `search_term`, nivel SUBREGION, `region_name` y `default_language` en `search_area`, `sales_owner` por subregión y no por `sales_area` (sin `sales_area` en `strategic_zone`), entidad IMPORT_LIST en `source_column`; (2) por la propia definición: `profile` en `category_rule`, `title_rule` y `pool_signal` (DF.14: «llevarán una columna de perfil»), `coordinate_precision` en `source_column` (DT.5.1); (3) nuestro, pendiente de TWP: `profile` en `scoring_rule` y `biz_lead_validation` (un lead por empresa y perfil, no por empresa), `biz_cfg_profile`, `capture_batch_id`, `approval_scope` y `active_filter` en `biz_lead_validation`; (4) valores de más en dominios cerrados: SUBREGION en vez de DISTRICT (Excel), NAME_CONTAINED (pendiente de TWP), IMPORT_LIST; sin COCKPIT en `export_column` (la v3.3 quita el cockpit); (5) `LowCardinality(Nullable(String))` en vez de `Nullable(LowCardinality(String))`, el único anidamiento que admite ClickHouse. Desde el 02-12-2026 los dominios cerrados son Enum8, `run_parameter.value` no es nulo y las claves siguen el orden del anexo | DT.2: «El contrato de cada tabla (clave natural, columnas, tipos y valores permitidos) está en el anexo A». Revisado columna a columna el 02-12-2026; migración `2026-12-02_annex_a_tables.sql` |
| Idiomas en las tablas de configuración (anexo A) | `language` y `default_language` valen `de`, `fr`, `it` | Las tablas que edita Intelek guardan el nombre en inglés: German, French, Italian (y Dutch, English para `nl` y `en`); un área bilingüe, German/French. El motor sigue trabajando con los códigos: traduce `store.py` al escribir y leer, y la macro `lgn_language_code` en las vistas de staging; `lgn_v_search_area` y `lgn_v_category_pending` muestran el nombre. Migración `2026-12-15_language_names.sql` | Lo pide el cliente (15-12-2026): en Intelek se lee mejor el nombre que el código |
| País de los términos de búsqueda (`biz_cfg_search_term`) | «country nulo vale para todos los países» | Cada término lleva su país; ninguno vale para todos. La carga del Excel lee la columna Countries de Profiles & keywords («AT, DE, CH») y escribe una fila por país; un término sin países para la carga, y la comprobación previa bloquea la ejecución si queda alguno con país vacío. Las semillas también llevan su país. Las otras tablas de configuración siguen admitiendo el nulo | Lo pide el cliente (15-12-2026). Se cargaba con país nulo porque la carga no leía Countries. Migración `2026-12-15_search_term_countries.sql` (German AT, DE, CH; French CH, BE; Dutch NL, BE; Italian CH, como el Excel) |
| Hechos de decisión (DT.1) | `lgn_f_rule_evaluation`, `lgn_f_customer_match`, `lgn_f_web_validation`, `lgn_f_score`, `lgn_f_exclusion` | Sin `lgn_f_web_validation`: el veredicto del modelo lo escribe Python en `web_validation_out` y se lee con `lgn_d_enrichment`. Además `lgn_f_validation` (decisión vigente de Sales Ops, siguiendo los alias), `lgn_f_export_lead` (estado vigente de cada exportación) y `lgn_f2_score_component` / `lgn_f2_score` (la puntuación) | Consecuencia del reparto Python / dbt: el modelo se llama desde Python y la puntuación y las decisiones vigentes son vistas que el motor lee |
| Mapas e indicadores (DF.13, DT.8.2) | Las pantallas muestran tres mapas e indicadores de validación; DT.8.2 pide seis vistas: `lgn_v_lead`, `lgn_v_lead_discarded`, `lgn_v_validation_queue`, `lgn_v_category_pending`, `lgn_v_run_summary`, `lgn_v_coverage` | Las seis vistas de DT.8.2 y ninguna más: los mapas y los indicadores los construye Intelek sobre `lgn_v_lead` (coordenadas, estado, subregión, cuadrante, estado en Salesforce y su mes). Quitadas el 02-12-2026 las que se habían añadido sin estar en la definición: `lgn_v_map_zones`, `lgn_v_map_zones_month`, `lgn_v_map_leads`, `lgn_v_kpi_validation`, `lgn_v_published_customer_conflict`. `lgn_v_salesforce_export` se recuperó el 03-12-2026: no está en DT.8.2, pero DT.1.5.5 la pone entre las vistas de consumo y como origen del fichero de exportación. Añadida el 15-12-2026 `lgn_v_run_lead`, que no está en DT.8.2: ejecuciones y sus leads en una sola vista (una fila por lead de una ejecución; una sin columnas de lead para una ejecución sin leads, como la que espera aprobación; una sin columnas de ejecución para un lead cuyo lote no tiene ejecución). Cada lote pertenece a una sola ejecución (la que lo captó o su COMPLETE), así que ningún lead se repite y todos los de `lgn_v_lead` están (tests `assert_run_lead_*`). Añadida también `lgn_v_search_area`: una fila por subregión activa con país, región y cuadrante, para que Intelek ofrezca país, región y subregiones (DF.4). Desde el 15-12-2026 `lgn_v_run_lead` lleva también esas subregiones como filas AREA (`des_row_type`: RUN, LEAD, AREA; `pk_area_id`), en las mismas columnas de geografía que los leads, porque el panel de ejecuciones y leads es donde se eligen las áreas y solo lee una vista; los recuentos del panel filtran por `des_row_type` (test `assert_run_lead_areas`) | Se seguía la revisión técnica y no la definición. Si Intelek no puede agrupar o pintar mapas, se vuelven a pedir. `lgn_v_run_lead`: cada panel de Intelek lee una sola vista, y la aprobación de DT.9.5 se hace en Intelek antes de que la ejecución tenga leads |
| Recogida de los lotes del modelo y continuación tras una aprobación (DT.6, DT.9.1, DT.9.4) | Webhook del proveedor o consulta cada `batch_poll_interval_min` (15 min); una ejecución aprobada en Intelek sigue sola | Consulta: `poll` continúa las ejecuciones aprobadas desde que se pararon en cada pasada y recoge los lotes cada `batch_poll_interval_min`. Sin webhook | El webhook pediría un servicio expuesto |
| Edición de las tablas de Intelek (DT.2.1, DT.1.2) | Solo inserción: un cambio es una fila nueva y borrar es insertarla con `active = 0`; la fila vigente es la última | Intelek modifica y borra las filas de `biz_cfg_*`, `biz_lead_validation`, `biz_run_approval`, `biz_suppression_request` y `biz_run_request` en su sitio; un `pk_row` es una fila. `seed --overwrite`, `load-config --overwrite` y la retirada de una semilla cambian la fila existente (`store.update`). La validación y las aprobaciones del motor siguen siendo una fila por decisión. Las tablas del motor siguen siendo de solo inserción | Así edita Intelek (10-12-2026): modificar una fila la modifica en la base. Se pierde el histórico de la configuración. Permisos `ALTER UPDATE` y `ALTER DELETE` para Intelek en `grant_roles.sql` |
| Peticiones de ejecución desde Intelek (DT.9.1, anexo A) | Intelek escribe la petición en `biz_run_request` (COMPLETE, REPROCESS_RULES, SCORE_ONLY) y el orquestador la recoge cada `run_request_poll_interval_s` | Igual: `poll()` (programado cada minuto) lanza cada petición nueva una sola vez. SCORE_ONLY solo deja constancia: la puntuación ya es en vivo (`lgn_f2_score`). Además de las columnas del anexo: `pk_row` (Intelek) y `profile`, que DT.9.1 pide al lanzar y el anexo no recoge; desde el 15-12-2026, el tipo `ENRICH` y `capture_batch_id` (la tanda que enriquece, solo los leads marcados: ver 7. Validación) | Intelek ejecuta funciones sin parámetros (09-12-2026): los parámetros le llegan por la tabla. `biz_run_request` se quitó el 07-12-2026 y se recupera el 09-12-2026 según el anexo A. [PENDIENTE TWP] confirmar `profile` |
| Clave primaria de las tablas editables (anexo A) | Cada tabla se identifica por su clave natural | `pk_row` (`UInt32`), primera columna de las 27 tablas que edita Intelek, es su clave primaria: un número por fila, el máximo + 1 al crearla (lo pone Intelek o `leadgen.py`). Las tablas se ordenan por `pk_row`. La clave natural (`pk_country`, `pk_brand`…) sigue diciendo de qué es el registro; si una clave aparece en dos filas, vale la más reciente | Pedido el 09-12-2026: Intelek identifica cada fila por un número. El 10-12-2026 deja de repetirse entre versiones: Intelek modifica la fila con ese número. Migraciones `2026-12-09_pk_row.sql`, `2026-12-09_natural_key_names.sql` (deshecha), `2026-12-09_pk_row_primary_key.sql` y `2026-12-10_one_row_per_pk_row.sql` |
| Retención (DT.9.8) | Borrar el HTML y las respuestas del modelo según `html_retention_days` y `llm_response_retention_days` (365) | No implementada: los parámetros existen, nada los lee | Nada que borrar antes de un año (primera captación: 23-11-2026). Además, borrar choca con la regla de solo insertar: hará falta una tarea de mantenimiento pedida al administrador |
| Tope de gasto del modelo (DT.10.1) | `llm_max_charge_usd` [PENDIENTE] | No se lee: el gasto lo limita la aprobación de coste (`cost_approval_threshold_usd`, `approve-cost --amount`, margen `cost_overrun_ratio`) | El valor sigue [PENDIENTE] |

## Decisiones de la revisión técnica aplicadas

- "Lote de captación" es `capture_batch`; "lote" del proveedor es el envío en modo BATCH (`llm_batch`).
- El Excel de inputs es la entrada versionada de cada carga (`seed_version`); después manda Intelek. Una
  semilla nunca pisa una clave editada; pisar exige `--overwrite` y queda en `ops.seed_load`.
- Extracto de clientes (definición v3.3, DT.5.1.3): sin extracto del país, o con más de 7 días, la captación
  espera en `NEEDS_APPROVAL` hasta una aprobación `STALE_CUSTOMER_EXTRACT` (`approve-extract RUN` y
  `resume RUN`, o `--approve-stale-extract` al lanzarla). Sin extracto, el cruce se omite con aviso.
- Validación: como en DT.8.1, `approve-rest` (guardar) aprueba el resto del lote; con `--no` solo muestra el recuento (desde el 09-12-2026; antes exigía `--yes`). Un aprobado
  vuelve a To review con `reopen` mientras no se exporta (o su exportación se confirmó FAILED).
- Un lead que pasa a revisión sin el modelo (sin web y sin candidatos de cliente) también se puntúa, para
  que aparezca en la cola de validación.
- La captación estima el coste de Apify antes de llamar; por encima del umbral espera en `NEEDS_APPROVAL`
  hasta `approve-cost RUN --amount USD` y `resume RUN` (o `--approve-cost` al lanzarla).
- La estimación del coste del modelo es la misma en la captación y en el enriquecimiento (`cost.enrich_estimate`).
- Una exportación se confirma una sola vez (UPLOADED o FAILED); cambiarla después podría duplicar leads en
  Salesforce.
- Comprobación del IVA (DT.5.6) al enriquecer, desde el 24-11-2026: VIES para los números de la UE y el
  servicio público del registro UID para los suizos (no Zefix), con `vies_max_retries` y
  `vies_max_requests_per_second`. Los leads enriquecidos antes siguen con `NOT_CHECKED` hasta que se vuelvan
  a enriquecer.
- Exportación con `export_id` y estado. Los leads pasan a Published al exportarse (DF.4, DT.8.5); una
  exportación confirmada FAILED los saca de Published.
- Recruce mensual (DF.6): los leads aprobados o publicados que resultan ser clientes pasan a Excluded by
  engine y no se vuelven a exportar. Un «ya cliente» del fichero de estados de Salesforce no los saca de
  Published (DT.8.4).
- El destino COCKPIT y `lgn_v_cockpit_feed` no se construyen; el cockpit carga el fichero de Salesforce.
- `max_leads` obligatorio en cualquier perfil distinto de Pool specialist.
- Filtro: una empresa con una categoría CONDITIONAL (p. ej. `Generalunternehmer`) sin palabra de piscina en el
  nombre ni en la descripción sigue excluida, pero con la regla `CATEGORY_CONDITIONAL_NO_POOL_SIGNAL` y la
  categoría como disparador, en vez de `NO_RULE_FIRED` sin motivo (25-11-2026, a raíz de la queja de TWP).
- `Generalunternehmer` pasa de CONDITIONAL a INCLUDE (TWP, 25-11-2026): Google solo los devuelve en búsquedas de
  piscinas, y el modelo descarta los que no hacen piscinas. Es una fila nueva de `biz_cfg_category_rule`, no del Excel v4.
- Propietario por defecto por país (`subregion_code` nulo en `biz_cfg_sales_owner`); sin él, la
  exportación se bloquea con la lista de leads sin Owner.

## Pendiente

| Qué | De quién | Qué bloquea | Valor provisional en el código |
|---|---|---|---|
| Reglas del filtro: categorías sin clasificar (`Metallbauunternehmen`, `Hersteller`), fichas sin categoría, «Therme» como regla HARD, tiendas de whirlpools (preguntado el 24-11-2026) | TWP | Negocios de piscina que el filtro aparta hoy | Las reglas del Excel v4, sin cambios |
| Reglas, términos y tipología de Pool & Spa, HVAC, Mass market y Pond | TWP | Activar esos perfiles | Inactivos en `biz_cfg_profile` |
| Tabla subregión → comercial | Fluidra | Columna Owner | Propietario por defecto por país |
| Fichero de estados de Salesforce: cabeceras y valores exactos (`SF_STATUS_IN`, `SF_REASON_IN` [PROPUESTA]) y quién lo deja cada mes | Fluidra, quien lleve el Salesforce nuevo | Lectura correcta del fichero | Columnas y valores de la pestaña Salesforce status file del Excel v4 |
| Valores de Salesforce: Lead Status, país, provincia, correo obligatorio | Fluidra | Formato final del fichero | `SF_LEAD_STATUS` NEW → New, `SF_COUNTRY` en inglés |
| Extractos de clientes de BE y NL; de AT y CH, uno más reciente (los recibidos tienen más de 7 días) | Fluidra | Cruce en BE/NL; captar en AT y CH sin `--approve-stale-extract` | BE/NL: la captación necesita `approve-extract` y se hace sin cruce. AT, CH y DE: listados de TWP (`TWP_SHEET_*`) recibidos el 19-11 |
| Build del actor de Apify y prueba de idioma | Prenomics | Fijar `apify_actor_build`, `apify_language` | `0.14.793` [PROPUESTA], la build contra la que se comprobaron los campos de entrada; idioma por subregión |
| Identificadores de las sociedades de Fluidra | Fluidra | Señal FLUIDRA_ENTITY | `fluidra_entity_ids` vacío |
| Intelek: escribir el usuario conectado en `requested_by`, `approved_by` y `reviewed_by` (en el Insight Generator no escribe `reviewed_at`); descarga de ficheros; mapas. Enviado el 10-12-2026 | Intelek | Quién pide, aprueba y valida | Línea de comandos |
| Base legal del tratamiento | Asesor legal de Fluidra | Arranque en producción | — |
