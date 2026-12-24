# Preguntas para TWP y Fluidra

Todo lo que les preguntamos, con su estado. Primera entrega: Pool specialist en Alemania, Austria y Suiza.

## Pendientes que bloquean

| Pregunta (enviada) | Estado |
|---|---|
| Pestaña Subregion → sales rep, y a quién van los leads de un distrito sin comercial (19-11) | Vacía en la v4 («Pending Fluidra», pedida a Marc). **Bloquea la exportación** |

## Pendientes que no bloquean

| Pregunta (enviada) | Estado |
|---|---|
| Pestaña de exportación: formato de Province y Country, valor de Lead Status, ¿correo obligatorio? (19-11) | Sin respuesta |
| IVA o registro de las sociedades de Fluidra (19-11) | Sin respuesta (los tres listados de clientes sí llegaron) |
| Ajustes del filtro (24-11), a su criterio: ver abajo | Sin respuesta; lo deciden ellos cuando quieran |

Ajustes del filtro enviados el 24-11:

1. **Categorías sin clasificar.** `Metallbauunternehmen` (constructor de piscinas de acero) y `Hersteller`
   (fabricante de cubiertas) quedan fuera. ¿Las añadimos como CONDITIONAL?
2. **Fichas sin categoría.** Quedan fuera aunque se llamen «…pool…». ¿Pasan a revisión? (regla 8, DT.4.4.1)
3. **«Therme» en el nombre.** La regla PUBLIC_POOL es HARD y saca a un `Schwimmbeckenbauer` de Estiria.
   ¿La pasamos a SOFT?
4. **Whirlpools y spas.** `Whirlpool-Fachhandel` pide palabra de piscina y «Whirl & Spa(ss)» quedó fuera.
   ¿INCLUDE, o añadimos «whirlpool» y «spa» a las palabras de piscina?

## Por enviar

- **Estado del lead excluido por el motor (24-12).** Hemos cambiado `Auto-Excluded` por tres estados según cuándo se apartó: Excluded in capture (filtro o cliente al captar), Excluded in enrichment (cliente al enriquecer o web no válida) y Excluded in validation (cliente del cruce mensual o marcado a mano, descarte de Salesforce, rechazo anterior). ¿Les valen los nombres y el reparto?
- **Segmento de industria (22-12).** Lo sacamos de la categoría principal de la ficha de Google (la primera). ¿O de cualquiera de sus categorías? En ese caso, si un negocio tiene varias, ¿qué segmento gana?
- **Criterio de foco del perfil ideal (01-12).** La facturación (≥30–50 %) no se ve en la web: usamos «la piscina
  es claramente una de sus actividades principales, no algo puntual». ¿Les vale?
- **Key accounts gestionados centralmente (01-12).** ¿Cuáles son? Necesitamos la lista para excluirlos; el modelo
  solo puede reconocer las grandes superficies.

- **Cliente por nombre contenido (30-11).** Si el nombre de un cliente tiene al menos dos palabras distintivas,
  todas están en el nombre del lead y coincide el código postal o la ciudad, lo tratamos como cliente sin
  preguntar al modelo («Max und Michi - Poolbau» era el cliente 500113022). ¿Les vale?
- **`badeteich` como palabra de piscina (25-11).** Se excluía a un constructor de Badeteiche en Rosenheim. ¿Lo
  dejamos?
- **Segunda comprobación también en los REVIEW (01-12).** Si la web tiene contenido, un NO los deja fuera antes
  de llegar a Sales Ops; un SÍ los deja en REVIEW. ¿Les vale, o prefieren que todos los REVIEW lleguen a Sales Ops?
- **Consejos en la web (25-11).** Una guía o consejos publicados no cuentan como servicio de piscina (el modelo
  los tomaba por limpieza). ¿Les vale?

- **Un lead por empresa o por empresa y perfil (02-12).** La definición (anexo A, DT.8.2) valida y puntúa por
  empresa; nosotros, por empresa y perfil, para que una empresa que sale en dos perfiles se analice y valide en
  cada uno. ¿Les vale? Si no, cambia el modelo entero (validación, puntuación y vistas).

- **Comercial por subregión o por área comercial (02-12).** El anexo A del Word asigna el comercial por
  `sales_area` (columna de `biz_cfg_strategic_zone` y clave de `biz_cfg_sales_owner`); la pestaña
  «Subregion → sales rep» del Excel v4 lo asigna por subregión, y así está hecho (manda el Excel, DF.14). ¿Se
  quita `sales_area` del Word, o hay áreas comerciales que agrupan subregiones?

- **Quitar las vistas `_current` (10-12).** DT.1 y DT.2.1 piden una vista `biz_<nombre>_current` por tabla
  editable, para leer la última versión de cada clave (tablas de solo inserción). Desde que Intelek edita y borra
  las filas en su sitio, cada `pk_row` es una fila: en las 5 tablas de escritura la vista devuelve lo mismo que la
  tabla, y en las 23 `biz_cfg_*` solo oculta las filas con `active = 0`, que la pantalla de edición necesita ver
  para reactivarlas. Proponemos quitar las 28 vistas e Intelek lee y edita la tabla. ¿Les vale?

- **Captación y enriquecimiento por separado (16-12).** La parte funcional los describe como dos pasos que lanza
  Sales Ops; la técnica (DT.9) los junta en una ejecución COMPLETE. Desde el 16-12 la captación se para antes de
  enriquecer, Sales Ops excluye los leads que no quiere y marca qué tandas se enriquecen. ¿Se corrige DT.9?
- **Guardar la validación aprueba lo no revisado (16-12).** Como pide DT.8, guardar aprueba los leads que siguen «To
  review», y ahora lo hace en todas las tandas a la vez: un lead enriquecido que nadie ha mirado queda aprobado.
  ¿Les vale, o se aprueba tanda a tanda?
- **Coste y tiempo estimados por lead (16-12).** Sales Ops ve 0,04 USD y 35 segundos por lead con web propia (0 sin
  ella), medias de las ejecuciones hasta el 16-12. Son valores nuestros, en la configuración. ¿Les valen?

## Por enviar (opcional)

- **Dirección de Max und Michi.** Cliente 500113022 de Alemania: el extracto dice Ulmenstraße 1, 83101
  Rohrdorf; Google, Wacholderstraße 26. ¿Cuál es la buena? El match ya funciona por el nombre; solo sirve para
  saber si el extracto está desactualizado, y probablemente solo lo sepa Fluidra.

## Decididas por TWP

- **Opciones del motivo de rechazo (21-12).** Se quedan nuestros textos [PROPUESTA] de `des_exclusion_reason`; si TWP no
  los quiere, lo dirá.
- **Perfil ideal del lead (01-12).** Descripción de TWP (Andrey) para la segunda comprobación: segmentos que
  entran, perfiles adyacentes solo con criterio de foco y exclusiones. Responde en parte al punto 4 del filtro:
  el spa es un perfil adyacente (entra solo si cumple el criterio de foco).

- **Reparadores: dentro (30-11).** Quien vende productos de piscina, instala, repara o mantiene piscinas es
  lead; sustituye a lo del 25-11, que los dejaba fuera. Reparar robots queda WEAK_UNVERIFIED. Añadida una
  segunda comprobación con el modelo para reducir falsos positivos.
- **Cubiertas: fuera (25-11).** Quien solo vende o instala cubiertas, cerramientos o techos de piscina no es lead.
- **`Generalunternehmer`: INCLUDE (25-11).** Sin pedir palabra de piscina (`updated_by` = `twp:2026-11-25`).
- **Excel de inputs v4 (19-11).** Recibido (261020).
- **Listados de clientes AT, CH, DE (19-11).** Recibidos.

## Más adelante

- Reglas de los otros cuatro perfiles.
- Listados de clientes de Bélgica y Países Bajos («está pedido», 19-11).
- Listados de Austria y Suiza más recientes: tienen más de 7 días (AT 29-09, CH 06-10).
- ¿Quién aprueba una ejecución que supera el umbral de coste?
- Fichero de estados de Salesforce: cabeceras, valores y quién lo deja cada mes (DT.8.4).
