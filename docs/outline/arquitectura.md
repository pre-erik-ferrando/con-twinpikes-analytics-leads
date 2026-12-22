# Arquitectura

## Flujo

```
 Google Maps (Apify) ─┐
 Webs (crawler)       │                    motor Python                     dbt (vistas)
 Modelo (OpenAI)      ├─▶ fld_landinglgn ─▶ dwh/transf_py/leadgen ─▶ *_out ─▶ src → stg → crp → biz ─▶ Intelek
 Extractos clientes   │   (tal cual)        normaliza, identifica,          filtro, puntuación,
 Estados Salesforce   │                     cruza, rastrea, modelo          exclusiones (lgn_f_*)
 Límites oficiales  ──┘                       ▲         ▲                   consumo (lgn_v_*)
                                              │         └── lee el filtro y la puntuación ──┘
                                              └── biz_cfg_* y biz_lead_validation (los escribe Intelek)
                                                   fld_opslgn: ejecuciones, instantáneas, coste
```

- **El motor** (`dwh/transf_py/leadgen`, lanzado con `leadgen.py`) capta, normaliza, identifica las
  empresas, cruza con clientes, rastrea las webs, llama al modelo y exporta. Escribe en `fld_landinglgn`
  lo recibido tal cual, en `fld_opslgn` el control de cada ejecución y en `fld_bizlgn` sus resultados
  (`<paso>_out`).
- **dbt** son solo vistas, pero deciden las reglas que dependen de la configuración: el filtro
  (`lgn_f_rule_evaluation`), la puntuación (`lgn_f2_score`), las exclusiones (`lgn_f_exclusion`) y los
  estados de Salesforce (`lgn_d_sf_status`). Cada regla está solo ahí, y el motor lee su resultado durante
  la ejecución. Además tipan landing (src), dan la configuración vigente (stg), conforman empresas, fichas
  y clientes (crp) y publican lo que lee Intelek (biz, `lgn_v_*`).
- **Intelek** lee las vistas y escribe la configuración (`biz_cfg_*`) y las decisiones de validación
  (`biz_lead_validation`), aprobaciones y peticiones de supresión. El motor las lee al arrancar cada
  ejecución.

## Capas (DT.1.3)

| Capa | Base de datos | Qué contiene | Quién la escribe |
|---|---|---|---|
| landing | `fld_landinglgn` | Lo que llega de fuera, tal cual | Motor |
| src | `fld_srclgn` | Vistas tipadas sobre landing | dbt |
| stg | `fld_stglgn` | Configuración vigente | dbt |
| crp | `fld_crplgn` | Empresa, ficha, alias, cliente, extracto, enriquecimiento, resultado de llamada | dbt |
| biz | `fld_bizlgn` | Configuración y escritura de Intelek, resultados del motor, vistas de consumo | Intelek, motor, dbt |
| ops | `fld_opslgn` | Ejecuciones, instantáneas, consultas, envíos al modelo, coste, exportaciones | Motor |

## Principios

- **Solo inserción** (DT.1.2) en las tablas del motor: ninguna se actualiza; la fila vigente es la última
  por `(inserted_at, updated_by)`. Las tablas que edita Intelek (`biz_cfg_*`, validación, aprobaciones,
  peticiones) son la excepción: Intelek modifica y borra sus filas, así que cada `pk_row` es una fila y el
  motor también cambia un registro de configuración en su fila.
- **Instantánea**: cada ejecución copia la configuración al arrancar (`ops.config_snapshot_row`) y usa
  esa copia aunque se reanude días después.
- **No pagar dos veces**: el crudo de Apify y de las webs se guarda; cada petición al modelo se
  registra antes de enviarse; las respuestas se reutilizan si coinciden empresa, versión del prompt,
  marcas, candidatos, contenido, proveedor y modelo. Un lead ya enriquecido no vuelve al modelo salvo con `enrich --reread`.
  Cada lote lleva su id como etiqueta en el proveedor: si el envío se corta, `resume` encuentra los que
  llegaron y envía solo los que faltan. No puede haber dos enriquecimientos sin terminar sobre la misma
  tanda. Una captación fallida se repite con `capture-areas --retry`, que reutiliza las búsquedas ya pagadas.
- **Fallos**: un error o un Ctrl-C deja la ejecución en FAILED, nunca en RUNNING; `cancel` cierra una
  que se quedó a medias. Si el modelo no se puede usar (clave rechazada, sin crédito o fallan todas las peticiones), el
  enriquecimiento acaba en FAILED y sus leads siguen sin enriquecer: se arregla y se relanza Enrich, sin volver a pagar las
  respuestas recibidas. Un lead suelto que falla dos veces pasa a REVIEW técnico (DT.6.4). Un extracto de clientes cuenta
  como el último solo cuando se ha guardado entero: si la carga se corta, sigue en uso el anterior. Un enriquecimiento
  que falla al marcar sus leads como Enriched también acaba en FAILED (antes se quedaba en COLLECTING y bloqueaba la tanda).
  Dos `poll` en la misma máquina no corren a la vez (`.poll.lock`, el de Intelek y el de la línea de comandos); en
  máquinas distintas no hay bloqueo: no se deja un `poll --loop` en marcha mientras Intelek tiene el suyo programado.
- **Bloqueo por áreas**: una captación solo se rechaza si comparte áreas (la misma, una que la contiene
  o una contenida) con otra en marcha.
- **Trazabilidad**: cada dato de la web lleva la página de la que sale, comprobada sin modelo.
- **Webs**: el rastreo solo descarga direcciones de internet público; una web o una redirección que apunta a una
  dirección privada, local o interna se rechaza, también en el navegador. El fichero de Salesforce guarda como texto lo que
  empieza por «=» (nunca una fórmula) y quita los caracteres de control.
  Cada página se lee con la codificación que declara el servidor o, si no la declara, la de la propia página
  (`<meta charset>`); antes se leía como ISO-8859-1 y una web en UTF-8 daba «MÃ¼ller» en vez de «Müller», lo que estropeaba el cruce
  con clientes. Una web ya rastreada con el texto estropeado sigue en la caché hasta que se vuelve a leer (`--reread`, que paga de nuevo).

Tablas por capa: [Modelo de datos](modelo_datos.md). Configuración: [Configuración](configuracion.md).
