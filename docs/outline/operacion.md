# Operación

Todo se lanza con `python leadgen.py <comando>` (la cabecera de [`leadgen.py`](../../leadgen.py) los
lista). Necesita la VPN y el `.env`.

## Cada semana, antes del día 1 de llamadas

1. **Captación**, con las zonas y el perfil del One2One:
   `capture-areas --country AT --areas AT-501,AT-502 --terms Poolbau,Poolshop [--max-places 50] [--subdivide]`.
   Cada zona se envía a Apify como su contorno oficial (cargado con `load-geo`); una zona sin contorno
   hace fallar la captación antes de gastar. Devuelve la tanda (`cb_…`), encontrados, excluidos y la estimación del enriquecimiento.
   Con un extracto de clientes de más de 7 días la captación sigue y lo avisa en su mensaje (`lgn_v_run_summary`): algún lead puede ser ya cliente.
   Si el país no tiene ningún extracto, o si la estimación de Apify (consultas ×
   tope × precio por ficha) supera `cost_approval_threshold_usd`, la captación queda en `NEEDS_APPROVAL`
   sin gastar nada: `approve-extract RUN` o `approve-cost RUN --amount USD` (al menos la estimación), y
   después `resume RUN`. También se puede aprobar al lanzarla, con `--approve-stale-extract` o
   `--approve-cost USD`. Mientras espera, sus zonas quedan ocupadas: si no se va a aprobar, `cancel RUN`.
   Igual en `import-list`.
   Si la captación falla a medias (Apify caído, Ctrl-C), `capture-areas --retry RUN` la repite con la misma
   petición y solo paga las búsquedas que no terminaron: las demás se leen de `gmaps_place`.
   **Desde Intelek** (DT.9.1): la petición se escribe en `biz_run_request` (`run_type` COMPLETE, país,
   perfil, términos, zonas, tope, subdividir, modo del modelo) y `poll()`, programado cada minuto (en Intelek, con `Credentials DWH`, `Apify Token` y la clave del modelo), la
   lanza como una ejecución COMPLETE: estima todo el coste (Apify y modelo, contando como lead cada
   resultado posible) y, por encima del umbral o sin extracto de clientes, espera en `NEEDS_APPROVAL` hasta
   que se aprueba y se continúa desde la línea de comandos (`approve-extract` o `approve-cost`, y `resume`, con el `run_…` de la COMPLETE). Después `PHASE_A_RUNNING`,
   `AWAITING_BATCHES` en modo lote, `PHASE_B_RUNNING` y `CLOSED`, todo con el mismo `run_…`; `poll()` la
   lleva de un estado al siguiente. A mano: `complete --country … --areas … --terms … [--mode …]`.
   **Tarea Capture de Intelek** (`leadgen.capture`, con `Credentials DWH` y `Apify Token`; como texto o en el campo `token` del secreto; la clave del modelo, como texto o en el campo `key`): solo pide país, región y subregión (una, por su nombre). Lo demás sale de la configuración: los
   términos activos marcados pre-seleccionados del país, `default_max_places_per_search`
   y `subdivide_default`, perfil POOL_SPECIALIST. Lanza una ejecución CAPTURE: busca, filtra, cruza con
   clientes y se para ahí. Deja una fila de la tanda en `biz_capture_batch`, con
   `val_enrich = No`, y los leads pendientes hasta que Sales Ops marca la tanda y lanza la tarea Enrich (paso 3). Con el extracto antiguo sigue, con un aviso. Por encima del umbral de coste (solo Apify) o sin ningún
   extracto espera en `NEEDS_APPROVAL` hasta que se aprueba y se continúa desde la línea de comandos: `approve-extract RUN` o `approve-cost RUN --amount USD`, y `resume RUN`. `poll()` no la continúa.
2. **Categorías nuevas**: revisar `lgn_v_category_pending` y clasificarlas en `biz_cfg_category_rule`;
   cuentan desde la siguiente ejecución (o `reprocess`, gratis).
3. **Enriquecimiento**: `enrich --capture-batch cb_… [--mode AUTO|BATCH|DIRECT] [--max-leads N] [--only-marked]`.
   - Desde Intelek, la tarea Enrich (`leadgen.enrich`, con `Credentials DWH` y la clave del modelo) enriquece
     las tandas con `val_enrich = Yes` en `biz_capture_batch`; una ejecución por país. Antes, Sales Ops excluye en
     `biz_lead_validation` los leads que no quiere (`des_decision = Rejected` y su motivo): no se enriquecen ni se pagan.
     Al terminar, el motor pone `Enriched` en la tanda (`Nothing to enrich` si no tiene ningún lead que enriquecer) y en cada lead que analizó, con la fecha del análisis y la
     puntuación. `biz_capture_batch` trae los leads por enriquecer, el coste y el tiempo estimados al captar la tanda
     (el máximo; el tiempo, hasta 50 leads). Después se acepta o excluye cada lead, ya con la puntuación.
   - O bien: con las tandas marcadas, Sales Ops pide una ejecución `ENRICH` con país y perfil, sin tanda, en `biz_run_request`;
     `poll` la lanza y enriquece las tandas marcadas (lo mismo que
     `enrich --only-marked --country AT`).
   - Por encima de 10 USD queda en `NEEDS_APPROVAL`: `approve-cost RUN --amount 25` y `resume RUN`.
     El importe es obligatorio: es lo máximo que la ejecución puede gastar.
   - En modo BATCH queda en `AWAITING_BATCHES`: `resume RUN` hasta que el proveedor termine (minutos u
     horas, hasta 24). Si el envío o la lectura de los lotes se corta, la ejecución sigue en
     `AWAITING_BATCHES` y `resume RUN` lo termina: busca en el proveedor los lotes ya enviados (por su
     etiqueta) y envía solo los que faltan.
   - Mientras una ejecución de enriquecimiento de la tanda no termine, no se puede lanzar otra sobre la
     misma tanda (pagaría dos veces los mismos leads): `resume` o `cancel`.
   - Una ejecución que se quedó a medias y no se va a retomar: `cancel RUN` (libera sus zonas y su
     tanda; avisa de los lotes que sigan en el proveedor, que se cancelan allí).
4. **Validación**. `des_decision` en `biz_lead_validation`: `Pending` (valor inicial); `Excluded in capture`, `Excluded in enrichment`
   y `Excluded in validation` (los pone el motor si excluye el lead, según la fase de la primera puerta que lo aparta: el filtro o
   un cliente encontrado al captar; un cliente encontrado al enriquecer o la web no válida; un cliente del cruce mensual o
   marcado a mano, un descarte de Salesforce o un rechazo anterior); `Approved` y `Rejected` (Sales Ops; Save Validation aprueba
   los `Pending` que quedan). Un lead excluido por el motor que se apruebe por error no se exporta. En Intelek (`lgn_v_validation_queue`) o por línea de comandos: `review`, `reject
   --business-id N --reason KA_CHAIN`, y `approve-rest --capture-batch cb_…` para aprobar el resto (con `--no` solo cuenta los que aprobaría). En Intelek, la tarea Save Validation (`leadgen.save_validation`, solo `Credentials DWH`) aprueba el resto de todas las tandas a la vez: no pide tanda. Deja una ejecución VALIDATION por país (CLOSED, «approved N leads: …») en `lgn_v_run_summary`, aunque no apruebe nada. También pone fecha a cada decisión nueva, rechazos incluidos, y la última de cada tanda sale en todos sus leads (`lgn_v_lead.dt_last_validated_at`): hasta que no se lanza, la fecha está vacía.
5. **Exportación**: `export --capture-batch cb_… --out exports/` genera
   `<país>_salesforce_upload_<fecha>.xlsx` y sus leads pasan a Published. Se carga en el cockpit (o en
   Salesforce, cuando lo sustituya). Si la carga falla: `confirm-export exp_… --status FAILED`; los leads
   dejan de estar Published y se pueden volver a exportar. `--status UPLOADED` solo deja constancia.
   Una exportación se confirma una sola vez: después no se puede cambiar de UPLOADED a FAILED ni al revés.

## Cada mes: estado en Salesforce

No se cargan resultados de llamada (definición v3.3, DF.10). Del lead solo vuelve su estado, en el
fichero de estados mensual de Salesforce. Mientras el paso 0 no lea solo la carpeta compartida:
`load-sf-status lgn_sf_status_AAAAMM.csv`. El mes del estado se lee en cualquiera de los formatos
habituales (`2026-11`, `11/2026`, `202611`, `01.11.2026`…) y se guarda como `AAAA-MM`; un fichero con un
mes vacío o ilegible se rechaza entero. Los descartados quedan excluidos para siempre (con motivo «ya
cliente», cuentan además como fallo del cruce); convertidos, en curso y en seguimiento siguen en
Published. Avisa de los lead codes que la herramienta no exportó (no se cargan) y de las zonas que no
coinciden con la del lead.

## Cada mes y antes de abrir una zona nueva

`load-customers EXTRACTO --country AT --source-system TWP_SHEET_AT --extract-date AAAA-MM-DD` (otro formato se
rechaza: la captación calcula con ella la antigüedad del listado) y después
`rematch --country AT`: los leads que ya son clientes pasan a Excluded in validation y no se vuelven a exportar; también los publicados, que dejan de estar Published. Un «ya cliente» que llega en el fichero de
estados de Salesforce no los saca de Published. Revisa los leads de
todos los perfiles a la vez, porque el cruce con clientes es por empresa, no por perfil.

## Cuando cambia la configuración

`reprocess --country AT [--capture-batch cb_…]` vuelve a cruzar con clientes lo que ahora pasa el filtro (el filtro
y la puntuación ya son en vivo, en SQL) sin captar, rastrear ni llamar
al modelo. Un cambio de puntos o de umbrales no necesita nada: la puntuación se calcula en vivo en SQL
(`lgn_f2_score`). Los leads ya exportados conservan la puntuación que tenían al exportarse.
Tras cambiar un modelo dbt (por ejemplo, la puntuación), `python leadgen.py dbt`: sin sus vistas,
`precheck`, `enrich` y `export` se detienen y lo piden.

Lo que `reprocess` deja dentro por primera vez (por ejemplo, tras pasar una categoría a INCLUDE) no tiene
web ni modelo: `enrich --capture-batch cb_…` lo enriquece. Un lead ya enriquecido no vuelve al modelo: tras
cambiar el prompt, `enrich --capture-batch cb_… --reread` (cuesta lo mismo que enriquecer la tanda otra vez).
Cada lead VALID, y cada REVIEW con contenido en la web, pasa por una segunda comprobación (modelo
`llm_check_model`; un SÍ no sube un REVIEW a VALID): si dice
que la empresa no encaja en el perfil ideal de TWP (ver «5. Modelo» en Decisiones), el lead queda
NOT_VALID («Second check: …»). Cambiar el texto de esa comprobación no vuelve a comprobar los leads ya
enriquecidos: hace falta `enrich --capture-batch cb_… --reread`.

## Seguimiento

`status [RUN]` en la terminal, o `lgn_v_run_summary` (estado, mensaje, coste estimado y real, y desde dónde se lanzó: `des_launched_from` INTELEK o CLI).

Para ver por qué cada empresa acabó como acabó: `python exploration/run_trace.py cb_…` (solo lee la base de datos). Deja
en `traces/<cb>/` las filas de cada paso y un `trace.md` (y su copia en español, `trace_es.md`, para los representantes de TWP, con los textos del modelo traducidos por el modelo de la segunda comprobación:
unos céntimos la primera vez, guardados en `traces/translations_es.json`) que empieza con los parámetros de la captación (país, área, términos, idioma,
opciones y snapshot de configuración), un resumen (embudo, ratings, coste por
lead VALID, cuántas de las empresas encontradas ya son clientes, qué dijo la segunda comprobación y cuántas
empresas nuevas aporta cada término)
y sigue con una sección por empresa: ficha de Google,
filtro, cliente de Fluidra según Google, rastreo de la web, cliente según la web, modelo, segunda
comprobación (leads VALID y REVIEW con contenido: SÍ o NO y el motivo) y puntuación.
`traces/` no se versiona porque tiene datos de clientes.

## Secretos

Ningún secreto sale en un error, en pantalla ni en la base de datos: `redact.py` lo cambia por `***` (desde el 17-12-2026,
cuando la contraseña de un secreto mal puesto salió en un error de Intelek y en `pipeline_run`). Los secretos van en
cabeceras, nunca en una URL. Las pruebas (`test_redact.py`, en cada push) fallan si el código pone uno en una URL o
si hay alguno escrito en el repositorio. En Intelek, cada secreto lleva una clave propia del proyecto, nunca el
usuario y la contraseña de una persona.
