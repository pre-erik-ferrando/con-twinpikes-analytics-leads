# Configuración

Toda la configuración vive en tablas `biz_cfg_*` (en `fld_bizlgn`) que TWP y negocio editan desde
Intelek. Reglas comunes (DT.2.1):

- Columnas en todas: `country` (nulo = todos los países), `active`, `updated_by`, `inserted_at`.
- Una fila de un país gana a la de país nulo con la misma clave; una de un perfil, a la de perfil nulo.
- Un registro es una fila (`pk_row`). Intelek la modifica o la borra en su sitio; `active = 0` la apaga
  sin borrarla. Si una clave aparece en dos filas, vale la más reciente. Intelek lee las vistas
  `biz_cfg_<nombre>_current`.

## De dónde salen los valores

| Fuente | Tablas | Cómo se carga |
|---|---|---|
| Excel de inputs de TWP (DF.14) | `search_area`, `strategic_zone` (Admin divisions), `search_term` (Profiles & keywords; una fila por país de la columna Countries, nunca país vacío), `category_rule` (Google categories), `title_rule` (Name exclusions), `pool_signal` (Pool words), `brand` (Brands), `sales_owner` (Subregion → sales rep) | `leadgen.py load-config FICHERO.xlsx --version <v>` |
| Semillas del repositorio (valores del Word y [PROPUESTA]) | `profile`, `scoring_rule`, `rating_band`, `validation_reason`, `shared_domain`, `name_stopword`, `page_priority`, `legal_form`, `matching_rule`, `source_column`, `value_map`, `category_of_interest`, `export_column`, `run_parameter`, y unas pocas filas de `title_rule`, `pool_signal`, `brand` y `search_term` que cita el Word o que proponemos ([PROPUESTA], p. ej. la palabra de piscina `badeteich`) | `leadgen.py seed` ([`seeds/`](../../dwh/transf_py/leadgen/seeds)) |
| Conjunto de control (DF.12) | `control_set` | Semilla [PROPUESTA]: Austria, socios del ÖVS (directorio de la WKO, 20-11-2026); Alemania, la lista de constructores de piscinas del BSW (179); Suiza, los socios de aqua suisse en construcción de piscinas (60) y los distribuidores de Desjoyaux como competidor (7) (24-11-2026). «Debe excluir»: lo que excluyen las reglas de nombre de TWP y las delegaciones de competidores |

Una decisión de TWP que todavía no está en su Excel se inserta como fila nueva con `updated_by` =
`twp:<fecha>` (p. ej. `Generalunternehmer` → INCLUDE, 25-11-2026), y se apunta en [Decisiones](decisiones.md).

Cada carga es una versión (`seed_version`) y queda en `ops.seed_load`. Solo inserta las claves que no
existen: nunca pisa lo que se ha cambiado en Intelek salvo con `--overwrite`, que cambia la fila existente
en su sitio (no añade otra). Una semilla que desaparece del repositorio se apaga (`active = 0`) en su fila.

Los idiomas se guardan por su nombre en inglés (German, French, Italian, Dutch, English; un área bilingüe, German/French), no por su código: el motor los traduce a `de`, `fr`… al leer.

## Comprobación previa

`leadgen.py precheck` (y cada ejecución al arrancar) bloquea si: el perfil no está activo o no tiene
términos, categorías ni reglas de título; no hay área o término; un área no existe o una subregión no
tiene idioma; un factor de puntuación no tiene todos sus tramos; los umbrales del Rating no crecen; un
valor está fuera de su dominio; una regla SUBSTRING tiene menos de seis letras; falta uno de los
parámetros que gastan o protegen dinero (umbral y margen de aprobación, tope de Apify, precios, proveedor
y modelo, también los de la segunda comprobación (`llm_check_*`), antigüedad del extracto: `REQUIRED_PARAMETERS` en `config.py`), que el código no suple con un
valor propio. Avisa sin bloquear de
subregiones sin cuadrante, marcas sin grupo y países sin lista de marcas propia.

## Parámetros técnicos

`biz_cfg_run_parameter` (anexo B.22 con los cambios de la revisión): topes de gasto, límites del
rastreo, presupuesto de tokens, modelo y modelo de la segunda comprobación (`llm_check_model`), modos de envío, umbral de aprobación de coste (10 USD), coste y segundos por lead que se muestran a Sales Ops (`enrich_cost_per_lead_usd`, `enrich_seconds_per_lead`),
antigüedad del extracto (7 días, definición v3.3), cuánto tarda en liberarse el bloqueo de una pasada de `poll` que se cayó (`poll_lock_ttl_min`, 60 min [PROPUESTA]), referencia de reseñas provisional (34,8 y 10,5, Austria).
