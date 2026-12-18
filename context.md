# Context

Last updated: 2026-12-18

## Current Session

### Lectura gerencial, etapa 2: varias sucursales, efectivo consolidado, composiciones y libro (2026-12-16)

- Completa el pedido de la administracion (PDF 12/2026). Todo es lectura: no hay migraciones ni
  reglas nuevas de escritura. En `main` desde el 18/12/2026 (las dos etapas juntas).
- Varias sucursales: `build_financial_period_snapshot`, `build_economic_period_snapshot`,
  `build_economic_rubro_detail`, `scope_central_cash_movements`, `_central_cash_balance_until` e
  `_internal_sales` aceptan `sucursales=` (lista) ademas de `sucursal=`. El filtro compartido
  (`templates/treasury/partials/filtro_periodo.html`, `_filtro_de_periodo` en views) manda el
  parametro `sucursal` repetido. Regla: ninguna tildada o varias que son todas = consolidado
  (`None`); UNA sola tildada es siempre ese local. Objetivos por local y creditos bancarios solo
  con una / sin sucursales. El listado de Movimientos bancarios acepta 2+ sucursales cuando se
  llega con el parametro repetido; Egresos en efectivo sigue filtrando una sola.
- Efectivo consolidado (`treasury/efectivo_consolidado.py`): "Caja ingresos / egresos / neto" de
  Percibido = cajas de sucursales + Tesoreria (caja fuerte), sin duplicar. Quedan afuera:
  APERTURA y traspasos entre cajas del mismo local; del lado de la boveda, INGRESO_CAJA y todo
  movimiento con `caja_cierre` (ya esta contado en la caja). Sin sucursales elegidas tampoco
  cuentan las transferencias entre locales. Depositos y retiros de banco van APARTE (definicion
  de la administracion, 16/12): no estan en "Caja ingresos" ni en "Caja egresos" (los inflaban)
  y si en "Caja neto", para que coincida con el arqueo: neto = ingresos - egresos - depositos +
  retiros (`depositos_banco`, `retiros_banco`, `hay_banco`). En la composicion figuran solo en
  la lista completa (la de Caja neto), con su renglon al pie. El libro de Tesoreria NO cambio:
  ahi el deposito sigue siendo un egreso de la caja fuerte. Por sucursal, el pago de una
  factura va al local de la factura. Composicion: `treasury:composicion_efectivo`
  (`?sentido=ingreso|egreso`), con subtotales por origen y por rubro o clase de movimiento.
  `cash_income/cash_expense/cash_net` del snapshot financiero NO cambiaron (los usa Analisis).
- Ventas internas al consolidar: claves nuevas del snapshot economico
  `internal_eliminated_total`, `sales_consolidated`, `expense_consolidated`,
  `margin_pct_consolidated`, `expense_pct_consolidated`. Se elimina la venta interna cuando el
  local que vende y el que compra estan los dos en la consulta (sin sucursales: siempre). El
  resultado en pesos no cambia; el % se calcula sobre ventas consolidadas. Las usa SOLO la
  pantalla gerencial; Analisis sigue con `sales_total`/`expense_total` (rubro por rubro la venta
  interna sigue de los dos lados, con su leyenda). La deuda pendiente NO elimina las internas.
- Composiciones de Devengado (`treasury/composicion_devengado.py`): `treasury:composicion_ventas`
  (por caja y medio de cobro) y `treasury:composicion_gastos` (`?pendientes=1` = Deuda pendiente
  sin pagar). Columnas del pedido: fecha, sucursal, concepto, rubro, proveedor, importe, estado y
  fecha de pago, origen de los fondos, medio de pago, comprobante; subtotales por rubro y origen.
  REPITEN las consultas de la lectura economica: si cambia una regla alla hay que cambiarla aca.
  Lo cuidan los tests que comparan lista vs cuadro en cuatro alcances
  (`ComposicionDevengadoTests`, `EliminacionAlConsolidarTests`). "Margen" sigue yendo a Analisis.
- Libro en Tesoreria (`treasury/libro_tesoreria.py`, dentro de `treasury:dashboard`, ancla
  `#libro`): fecha, sucursal, concepto, rubro, proveedor/beneficiario, ingresos, egresos y saldo
  acumulado; totales de ingresos, egresos y neto. Sin sucursales el acumulado arranca del saldo
  real anterior y cierra en el saldo real; con sucursales arranca en cero. Muestra el saldo REAL
  (puede ser negativo). El filtro no toca el saldo de arriba. Tope 500 renglones (los ultimos).
  Altas y anulaciones siguen en Efectivo central.
- Repaso contra el PDF (16/12): "rubro y subrubro" = grupo de rubros y rubro (la composicion de
  gastos muestra el grupo sobre el rubro y un subtotal por grupo cuando hay rubros agrupados); el
  origen de los fondos se llama "Banco", "Tesoreria" o "Caja de sucursal", como en el pedido; el
  libro cierra con el neto al pie. NO cubierto: con sucursales elegidas Percibido muestra 4
  cuadros y no 6 (Creditos y Banco neto no se separan por sucursal, regla previa
  `show_bank_credit_cards`); "Ver composicion" del Margen va a Analisis por rubro, no a una lista
  con las columnas del pedido; los egresos de Tesoreria sin factura no tienen beneficiario cargado.
- Topes de pantalla: composiciones 1500 filas (ventas de un mes de varios locales lo supera: se
  avisa y los totales son del periodo completo). Sin exportar a Excel (no se pidio).
- Supuestos CERRADOS con la administracion (16/12): el descubierto resta del Total de
  disponibilidades; el pendiente de acreditacion es el del mes en curso, al momento de la
  consulta; los depositos y retiros de banco van aparte (ver Efectivo consolidado).
- Manual (18/12): la guia de tesoreria (`/docs/`, seccion 3 "El Inicio, Devengado y Percibido")
  tiene capturas de Inicio, Devengado, Percibido, composicion de gastos, Analisis y libro de
  Tesoreria. Salen de `C:/tmp/gerayse-demo/shots-gerencial.json` (apunta al puerto 8772, octubre
  2026 de la demo) y se pasan a WebP como las demas. La portada de `/docs/` muestra Devengado
  en lugar del tablero viejo. Dos novedades en `ayuda/novedades.py`. "Lectura gerencial" es
  nombre interno: en pantalla y en la guia se dice "Devengado y Percibido".
- No se probo con un mes real antes de subir a main: se verifico con la demo.
- Tests: `treasury.tests_lectura_gerencial` (60) y `treasury.tests_venta_interna` (+6).

### Lectura gerencial, etapa 1: Inicio, Devengado/Percibido y Tesoreria (2026-12-16)

- Pedido de la administracion (PDF "Modificaciones solicitadas", 12/2026, aprobado y presupuestado):
  simplificar la lectura para los socios sin perder el detalle. Etapa 1 = reordenar lo que ya se
  calculaba; etapa 2 (aparte) = varias sucursales, efectivo consolidado, composiciones nuevas y
  libro de Tesoreria en pantalla.
- Pantallas (todas con permiso de lectura de tesoreria, ninguna regla de dinero nueva):
  - `treasury:inicio` (`/tesoreria/inicio/`) "Disponibilidades a la fecha": caja fuerte, banco,
    total de disponibilidades y pendiente de acreditacion. Sin fechas ni sucursales: sale de
    `build_financial_period_snapshot` del dia 1 del mes a hoy, con las empresas del selector.
  - `treasury:gerencial` (`/tesoreria/gerencial/`, `?vista=devengado|percibido`): 4 cuadros de
    Devengado (ventas, gastos, deuda pendiente, margen en $ y %) o 6 de Percibido (caja
    ingresos/egresos/neto y banco creditos/debitos/neto). Cada vista arma un solo snapshot.
    "Ver composicion": banco -> Movimientos con tipo y fechas (los totales coinciden);
    caja egresos -> Egresos en efectivo; gastos/deuda/margen -> analisis.
  - `treasury:analisis` (`/tesoreria/analisis/`): el dashboard viejo completo, como segundo
    nivel ("Analisis administrativo"), sin la lista de vencimientos (vive solo en Deudas, lo
    confirmo la administracion) ni los accesos rapidos. Conserva los 3 totales por urgencia.
  - `treasury:dashboard` ahora es Tesoreria: saldo de caja fuerte de HOY y accesos rapidos, sin
    contadores (varios eran globales, no por empresa).
- Entrada: `home` y `LOGIN_REDIRECT_URL = 'home'`. Quien tiene lectura de tesoreria entra a
  `treasury:inicio`; el resto sigue yendo a `cashops:dashboard`. `treasury:index` -> inicio.
- Nombres: "Situacion financiera" -> "Percibido (Situacion financiera)"; "Situacion economica y
  rentabilidad" -> "Devengado (Rentabilidad)".
- Caja fuerte sin negativo (pedido del 15/12): `separar_descubierto_de_caja_fuerte()` en
  `treasury/services.py`. Con saldo negativo se muestra "Caja fuerte $ 0" y aparte "Efectivo
  erogado descubierto" con el importe. ES SOLO PRESENTACION: el saldo real sigue negativo (saldo
  inicial del mes siguiente, cierre mensual, libro). Claves nuevas del snapshot financiero:
  `central_cash_shown` y `central_cash_uncovered` (<= 0; suman `central_cash_total`). Por
  sucursal no se aplica (ahi el numero es el neto imputado, no un saldo). Con las dos empresas
  elegidas el prestamo se compensa solo. Se usa en Inicio, Tesoreria y Analisis; el libro, el
  informe de Disponibilidades y los PDF siguen mostrando el saldo real.
- SUPUESTO a confirmar con la administracion: el descubierto RESTA del total de disponibilidades
  (`total_consolidated` no cambio). Si piden lo contrario, es una linea en el snapshot.
- SUPUESTO: "Pendiente de acreditacion" del Inicio = mes en curso (misma formula de siempre).
- Riesgo conocido (resuelto en la etapa 2 con el efectivo consolidado): "Caja egresos" de las
  cajas de locales no coincidia con el total de "Egresos en efectivo".
- Tests: `treasury.tests_lectura_gerencial` (22). Los tests que miraban el dashboard viejo ahora
  miran `treasury:analisis`. Sin migraciones.

### Modificar rubro desde la composicion del rubro (2026-12-11)

- Pedido de Tais (11/12, wpp, con fotos de "Composicion de MANTENIMIENTO"): "un boton que diga
  modificar rubro" en cada registro de Ver composicion.
- Contrato (ACEPTABLE tirando a OPTIMA: no mueve plata y queda rastro): boton "Modificar rubro" en
  cada fila de `economic_rubro_detail` -> pantalla con un desplegable de rubros (activos, no de
  sistema, sin el actual) -> `cambiar_rubro_de_registro()` -> vuelve a la composicion con los
  mismos filtros. Solo cambia la clasificacion: importe, fecha, sucursal, periodo, estado y pagos
  quedan igual. Ruta `economica/rubros/<rubro>/modificar-rubro/<origen>/<id>/`, permiso de
  escritura de tesoreria (el boton no se muestra sin el).
- Por origen: deuda -> se le pone una categoria del rubro nuevo
  (`get_or_create_payable_category_for_rubro`, la del alta de deuda del cajero; si el rubro no
  tiene categoria activa, crea una con su nombre). NO se edita la categoria vieja (moveria todas
  sus deudas). Vale con pagos y pagada: los pagos no guardan rubro y el gasto economico es el
  importe total. Egreso de caja -> `update_box_movement` con el mismo monto (pide el permiso de
  corregir movimientos y deja `MovimientoCajaCorreccion`). Caja fuerte -> solo el rubro del
  EGRESO_ADMIN. Banco -> `complete_bank_movement_imputation` con la misma sucursal y periodo.
- Resguardos: si el registro ya no esta en el rubro de la pantalla (otra pestaña lo movio), error
  y no pisa. Alcance por empresa igual al de la composicion (ajeno = 404). Bloqueos
  `select_for_update()` sin joins (compilados contra Postgres: FOR UPDATE de una sola tabla).
- Rastro: modelo nuevo `CambioRubro` (origen, registro, descripcion, importe, rubro anterior y
  nuevo, quien, cuando). Migracion `treasury/0041`: tabla nueva, sin datos. Se consulta en
  /admin/ -> Cambio rubros (solo lectura); en la app no hay pantalla para verlo.
- Ayuda: la pantalla va a la guia de tesoreria (Inicio) y la guia suma un parrafo.
- Tests: `treasury.tests_cambio_rubro` (16). Suite completa 1.668 OK. Probado en la copia de la
  base de demo: deuda pagada, egreso de caja, caja fuerte y banco; los totales cierran.
- En `main` desde el 11/12/2026 (OK de Mateo), con su novedad en `ayuda/novedades.py`.

### Servicio vencido solo desde el 10, hasta registrar el mes pagado (2026-12-10)

- Pedido de Mateo (10/12): "el 10 deberia decir servicio vencido hasta que yo lo saque". Antes,
  pasado el 9 el aviso desaparecia y el vencido dependia de tildarlo a mano.
- Contrato: OPTIMA = campo `ConfiguracionSistema.mes_pagado` (ultimo mes cobrado, se guarda como
  dia 1) y el vencido se calcula: si el mes del ultimo vencimiento pasado no esta cubierto,
  `build_overdue_notice()`. Se saca eligiendo el mes en `/admin/`. NO OPTIMA = tildar
  `servicio_vencido` solo el 10 (escribe en un GET y, si pagan antes del 9, igual saldria el
  10 frente al cliente).
- Regla (`core/service_notice.py`): `ultimo_vencimiento_pasado` (el dia del vencimiento todavia
  esta en plazo), `mes_cubierto` (vale el mes, no el dia), `servicio_impago`. Un mes ya pagado
  tampoco muestra el aviso del 2 al 9. Sin mes registrado = impago. El vencido automatico
  depende del aviso mensual (`aviso_vencimiento_activo` y `SERVICE_NOTICE_DUE_DAY`); el tilde
  manual `servicio_vencido` sigue forzando el rojo siempre. Mismo publico que el tilde:
  `is_admin_role` o `can_read_treasury()`; cajeros no. Sigue siendo 1 consulta por pedido.
- Admin: desplegable "Ultimo mes pagado" (4 meses atras, 2 adelante, y el guardado si quedo
  afuera). Migracion `core/0003`: columna nueva vacia + help_text; sin datos.
- OJO al desplegar: sin mes registrado sale vencido a administracion y tesoreria desde el
  primer pedido. Si el mes ya esta pagado, registrarlo enseguida. En la base de demo,
  destildar el aviso o registrar un mes. Si produccion sigue con `SERVICE_NOTICE_DUE_DAY=0`
  (hallazgo del 02/10), no sale nada automatico.
- Tests: `ReglaDelMesImpagoTests` (4) y `VencidoPorMesImpagoTests` (12) en
  `core/tests_service_notice.py`; los tests viejos registran el mes anterior como pagado.

### Permisos: se leen una vez por pedido (2026-12-07)

- Visto al medir Seguimiento: cada pantalla hacia entre 22 y 31 consultas de permisos para quien
  no es superusuario. El menu y las vistas preguntan modulo por modulo y
  `User.configured_permission_values` iba a la base en cada pregunta (permiso propio y del rol).
- Arreglo (OPTIMA, sin migracion ni cambio de reglas): `User.recordar_permisos()` hace que ESE
  objeto lea sus permisos una vez (2 consultas) y los recuerde. Lo activa
  `users.middleware.PermisosDelPedidoMiddleware` (despues de `AuthenticationMiddleware`) sobre
  `request.user`, que vive lo que dura el pedido. La regla de quien manda (propio > rol >
  compatibilidad) no se toco.
- Fuera de un pedido (servicios, comandos, tests que llaman al modelo) nada cambia: cada pregunta
  lee la base. Por eso un permiso que se da o se quita vale desde el pedido siguiente, igual que
  antes. Las vistas que editan permisos trabajan sobre otro objeto (`target_user`) y redirigen.
- OJO: no llamar `recordar_permisos()` sobre un usuario al que se le van a cambiar los permisos
  y volver a preguntarle con el mismo objeto.
- Con la base de demo, por pantalla: tesoreria de 38 a 18 consultas, encargado de 40 a 11,
  cajero de 34 a 10. El superusuario no cambia (nunca consulto permisos).
- Tests: `users.tests_permisos_del_pedido` (8). Suite completa 1.637 OK.

### Seguimiento de cajas lento: paginado y consultas fijas (2026-12-07)

- Aviso de Tais (07/12, wpp): el sistema anda lento "en validacion de cajas y la de seguimiento".
- Causa: `box_tracking_view` mostraba TODAS las cajas de la historia, sin paginar, y hacia unas
  4 consultas por caja: 2 de `Caja.saldo_esperado` (desde el template), 1 de
  `get_income_channel_map()` dentro de `build_box_sales_breakdown` y 1 del `validada_por`. Con la
  base de demo (464 cajas): 1.800 consultas, 1,6 s y 1,4 MB de HTML. Produccion tenia 1.605 cajas
  el 16/10. La cola de validacion en si es liviana (7 consultas): se trababa porque produccion
  corre gunicorn con un solo worker y esperaba a Seguimiento.
- Arreglo (OPTIMA, sin migracion ni cambio de datos): paginado de a 50 (`CAJAS_POR_PAGINA`), mas
  nuevas primero, con Anterior/Siguiente que conservan los filtros; la cuenta "N cajas
  encontradas" es del total filtrado. Consultas fijas: canales una vez por pedido
  (`build_box_sales_breakdown(..., channel_map=)`), saldo sobre los movimientos ya leidos
  (`Caja.saldo_esperado_segun(movimientos)`), `select_related("validada_por")` y un prefetch
  liviano propio del listado (sin correcciones ni quien cargo; eso es del detalle).
  Despues: 10 consultas, 32 ms y 188 KB con la misma base.
- `Caja.saldo_esperado_segun` repite en memoria la regla de `saldo_esperado` (que suma en la
  base). Estan juntas en el modelo y `cashops.tests_seguimiento` exige que den lo mismo: si
  cambia una, cambia la otra. `saldo_esperado` no se toco (cierres y validaciones siguen igual).
- El paginado es compartido: `core/pagination.py` + `templates/partials/pagination.html`.
  Pagos de tesoreria (que ya paginaba) pasa a usarlos, sin cambio de comportamiento.
- Guias de caja (cajeros) y de tesoreria: una linea sobre "de a 50" y Siguiente. La captura
  `caja-seguimiento` no se rehizo: con menos de 50 cajas la pantalla se ve igual que antes.
- Tests: `cashops.tests_seguimiento` (15). Suite completa 1.629 OK.
- En `main` desde el 07/12/2026 (OK de Mateo), con su novedad en `ayuda/novedades.py`.
- Pendiente, en el chat de servidor: `--workers 2` en el start command de produccion
  (traspaso 10.10) como red de seguridad.

### Horarios: los encargados cargan dias pasados desde una fecha (2026-11-30)

- Pedido de Tais (30/11, wpp): que los encargados carguen los horarios desde el 1/11, porque la
  grilla no los deja cargar para atras. D18 lo cierra a proposito (hoy y lo pasado, solo quien
  administra). Mateo le ofrecio habilitarlo y ella pidio "dale acceso y despues que todos carguen
  lo volvemos a restringir".
- Produccion al 30/11: 6 cajeros con el permiso de horarios (uno por local: Vivre, Centro,
  Belgrano 1 y 2, Terminal, Yo Helados; Oveja Negra sin nadie); 256 horarios, todos desde el
  30/11 (Vivre y Centro).
- Decision (OPTIMA, sin tocar a quien no la usa): `ReglasAsistencia.horarios_pasados_desde`
  (migracion `asistencia/0011`, nullable). La pone y la borra quien administra en Asistencia ->
  Reglas; no puede ser futura. `dia_editable(..., desde=)`: el encargado edita `dia > hoy` o
  `dia >= desde`. La fecha se lee en el servicio (`carga_para_atras_desde(sucursal)`, de la
  empresa del local) al guardar y al copiar, no solo en la vista. `guardar_reglas` recibe la
  fecha con un centinela `SIN_CAMBIOS`: llamarlo sin ella no la borra.
- La grilla muestra el aviso: al encargado, desde que fecha puede; a administracion, que esta
  abierto y el enlace a Reglas para cerrarlo. Lo cargado queda en `HorarioCambio`.
- Riesgo dicho en la guia: con la ventana abierta el encargado puede cargar un horario despues de
  ver la marca. Abrirla solo el tiempo necesario.
- Guias de asistencia (administracion y encargados) actualizadas, con pregunta frecuente nueva.
- Tests: `asistencia.tests_horarios.CargaParaAtrasTests` (7) y
  `asistencia.tests_reglas.CargaParaAtrasEnReglasTests` (3).

### /docs/: recorrido con pantallas, novedades y ayuda de cada pantalla (2026-11-27)

- Pedido de Mateo ("mandarle mecha a la pagina de docs"), sobre lo publicado ese mismo dia. La
  fase 2 (guias de caja y tesoreria) corre en otra sesion y otra rama.
- Portada: entrada por rol (`ROLES` en `ayuda/views.py`, agrupa las guias por su `para`; hay un
  test que exige que el `para` de cada guia sea uno de esos roles) y recorrido por modulo
  (`<article class="modulo" id="caja|tesoreria|asistencia">`) con pantallas reales.
- Capturas de /docs/: pantallas del sistema con datos inventados, en
  `ayuda/static/ayuda/capturas/*.webp`, registradas en `ayuda/capturas.py` (alt y tamaño) y
  puestas con `{% captura "nombre" "leyenda" %}` (agrega "Datos inventados."). Tambien sirven
  dentro de una guia. OJO: el tamaño va con `|unlocalize`; sin eso sale `width="1.600"` y el
  navegador reserva un alto de cientos de miles de pixeles hasta que carga la imagen.
- Como se regeneran (fuera del repo, kit en `C:/tmp/gerayse-demo/`, base SQLite de demo con las
  empresas ficticias Cafe Bruma y Panaderia Trigal): `bash rebuild.sh` (unos 3 min) ->
  `seed_asistencia.py` (empleados, marcas, reglas y horarios) -> servidor `gerayse-demo` de
  `.claude/launch.json` (puerto 8010, auto-login) -> `node shot.mjs shots-docs.json` -> pasar
  los PNG de `shots/` a WebP (1600 px de ancho en PC, 640 en celular, calidad 82). Nunca desde
  una base con datos de un cliente. Si cambia una pantalla con captura, se vuelve a sacar.
- Las 8 capturas de las guias de caja y tesoreria (abrir, cerrar, rechazada, seguimiento, pagar
  con una transferencia, pago por proveedor, bancos, caja fuerte) salen de `shots-guias.json`,
  despues de correr `seed_capturas_guias.py` (rechaza una caja pendiente y carga una transferencia
  sin asignar y un debito sin imputar). Ese archivo tiene ids y una fecha fijos de la base armada
  el 27/11/2026 (caja 460 y 461, movimiento 447, 26/11): con una base nueva hay que ajustarlos.
  El usuario se cambia con una captura previa `?demo_as=<usuario>`, porque el parametro en la
  misma URL deja atados los formularios que leen `request.GET`.
- Novedades (`ayuda/novedades.py`, `/docs/novedades/` y las 3 ultimas en la portada): que cambio
  y cuando, contado para quien usa el sistema. La fecha es la del deploy a produccion
  (`gh api .../deployments`), no la del commit. Al pasar un cambio visible a `main`, se suma su
  novedad. Sin nombres de clientes (lo cubre el test de paginas publicas).
- Ayuda de cada pantalla (`ayuda/pantallas.py`, tag `{% ayuda_de_esta_pantalla %}` en los dos
  layouts): el chip "Ayuda" del menu lleva a la seccion de la guia de la pantalla abierta, segun
  quien mira (administracion, encargado o cajero). Sin mapeo, a la portada. Cubre asistencia,
  caja y tesoreria: en Caja, el cajero va a `caja-cajeros` y quien ve tesoreria o valida efectivo
  a `tesoreria-administracion#cajas`. Las pantallas de configuracion de Caja (rubros, limites,
  sucursales, turnos, medios de ingreso) no tienen guia y estan en `SIN_AYUDA`. Un test exige
  que toda URL de `asistencia`, `cashops` y `treasury` este en el mapa o en `SIN_AYUDA`. El
  texto del chip no cambia (en PC el menu queda igual).
- En las guias, cada seccion y cada pregunta tiene "Copiar enlace" (lo agrega el script de
  `base.html`; sirve para mandar por WhatsApp el enlace exacto a una respuesta).
- Vista previa del enlace: etiquetas `og:*` con titulo y descripcion por pagina e imagen
  `ayuda/static/ayuda/vista-previa.png` (1200x630).
- La hoja de la marca suma `.modulo`, `.modulo__fila`, `.pantalla`, `.novedades` y `.enlace`.
- Tests: `ayuda.tests` (19) + `ayuda.tests_sitio` (16).

### Guias de caja (cajeros) y de tesoreria (administracion) en /docs/ (2026-11-27)

- Fase 2 de `/docs/`: dos guias nuevas, escritas contra el codigo actual pantalla por pantalla
  (vistas, forms, servicios, permisos y templates), no contra los manuales viejos.
  `ayuda/templates/ayuda/guias/caja-cajeros.html` (16 secciones, 12 preguntas) y
  `tesoreria-administracion.html` (16 secciones, 16 preguntas). Registradas en `GUIAS` (orden:
  caja, tesoreria, asistencia) y descripciones de `MODULOS` de caja y tesoreria ajustadas.
- Solo documentacion: ninguna pantalla ni regla de negocio cambio. Sin modelos ni migraciones.
- Decisiones de redaccion: los textos de pantalla se citan TAL CUAL (sin tildes donde el sistema
  no las tiene: "Semaforo operativo", "Completar imputacion"), para que el usuario los encuentre.
  La boveda se llama "caja fuerte" y se aclara que en el menu es "Efectivo central". Usan las
  capturas reales (`{% captura %}`), 13 en total. Tesoreria: tablero, validaciones, deudas,
  pago por proveedor, pagar con una transferencia, bancos, caja fuerte, disponibilidades y
  reportes. Cajeros: abrir, caja en celular, cerrar, rechazada y seguimiento. Si cambia una de
  esas pantallas, se vuelve a sacar su captura. Queda una sola captura armada a mano (la caja
  abierta, en cajeros), con `.kpis`. OJO: en 375 px un `.kpi` corta las cifras de millones;
  en una captura armada a mano, importes asi van en una tabla.
- Lo que las guias dicen porque el codigo es asi (revisar si cambia alguna pantalla):
  - En la caja NO existe la carga de "retiro": el efectivo sale por egreso, traspaso o cierre.
  - "Acreditaciones de Tarjeta" (`/tesoreria/acreditaciones/`) y "Arqueos" (`/tesoreria/arqueos/`)
    no tienen enlace en ningun menu: la guia da la direccion.
  - "Conciliacion" es solo de tarjetas (venta -> lote POS -> acreditado) y solo totales; no hay
    importacion del extracto en pantalla (es el comando `importar_planillas_tesoreria`).
  - Proveedor interno, local propio, claves de reparto y reabrir un mes: sin pantalla (sistemas).
  - El cierre de mes bloquea cajas y anulaciones de caja fuerte, pero tesoreria deja cargar
    banco, caja fuerte y pagos con fecha de un mes cerrado (la foto no se recalcula).
- Posibles bugs vistos al relevar, NO tocados (los dos primeros confirmados leyendo el codigo;
  el resto sale del relevamiento y falta verlo en la app):
  - Detalle de proveedor: "Activar/Desactivar" es un link GET a una vista solo POST (405).
  - Pago por proveedor: el tilde "Son facturas distintas" esta fuera del `<form>`
    (`supplier_payment_batch.html`), asi que no viaja y el aviso se repite.
  - "Editar" se ofrece en deudas Parciales y guardar siempre falla (tiene pagos).
  - Saldo inicial bancario: "corrige" no funciona con la misma cuenta y fecha (lo frena el form).
  - Conciliacion: las ventas con tarjeta no se filtran por cuenta, empresa ni sucursal.
  - Dashboard: el texto chico de "Pendiente de acreditacion" dice lo contrario del calculo.
  - Egreso de tesoreria con origen banco: no se puede anular desde ninguna pantalla.
  - El boton de alta de las listas genericas siempre dice "Nuevo" (ignora el texto de la vista).
  - Nombres distintos para lo mismo: "Registrar venta" abre "Registrar ingreso operativo";
    "Egreso operativo" -> "Egreso por rubro"; "Traspaso de fondos" -> "Arrastre entre cajas".
- Tests: `ayuda.tests` (20; 1 nuevo: las dos guias y sus preguntas estan en el buscador). Suite
  completa 1604 OK (9 skipped). Revisado en navegador a 1366 px y 375 px, sin scroll horizontal.
- En `main` desde el 27/11/2026 (`20f85f3`, con el OK de Mateo), junto con todo lo de /docs/
  que habia en `staging`: recorrido, novedades, capturas y ayuda de cada pantalla. Las dos
  novedades de las guias (`ayuda/novedades.py`) y el chip "Ayuda" de las pantallas de caja y
  tesoreria (`ayuda/pantallas.py`) los sumo la otra sesion. No queda nada pendiente de las guias.

### Guias de uso publicas en /docs/ (2026-11-27)

- Pedido de Mateo: juntar los manuales en una pagina de docs "para que se saquen dudas" y que sirva
  tambien a quien quiera ver que hace Gerayse. Sale de que Tais no encontraba los horarios en el
  manual (tenia uno anterior a D18) y preguntaba por horas extra y llegadas tarde.
- App nueva `ayuda` (no `docs`: chocaria con la carpeta `docs/`). Rutas publicas, sin login y sin
  leer datos: `/docs/` (que hace Gerayse por modulo, guias y todas las preguntas frecuentes),
  `/docs/<guia>/` y `/docs/buscar/?q=`. Sin modelos ni migraciones.
- Las guias son templates de `ayuda/templates/ayuda/guias/` y son la UNICA copia: los
  `docs/manual-asistencia-*.html` se borraron (se pasaron tal cual, con "Guia de uso" en vez de
  "Manual de uso" y un id `p-...` en cada pregunta). Registro en `ayuda/guias.py` (`GUIAS`,
  `MODULOS`). Cuando cambie una pantalla, se actualiza su guia en el mismo cambio. PDF: imprimir la
  pagina desde el navegador (la hoja trae el modo impresion; la barra del sitio no sale).
- La hoja de la marca (`docs/marca/gerayse-documento.css`) es una sola: la pagina la mete inline
  (`hoja_de_la_marca`, cacheada por proceso). Piezas nuevas en la hoja, seccion "Sitio de
  documentacion": `.sitio`, `.buscador`, `.docs`, `.tres`, `a.tarjeta`, `.resultados`, `mark`.
- Buscador (`ayuda/busqueda.py`): indice por proceso renderizando cada guia y leyendo su `<main>`;
  cada `<section id>` y cada pregunta con id es un resultado. Sin acentos, palabra entera con
  plural ("hora" encuentra "horas", no "horarios"), frase entera suma. Fragmento escapado y
  resaltado con `<mark>`. Un enlace `#p-...` abre la pregunta.
- Asistencia para la administracion suma 3 preguntas: horas del mes vs. horas extra, por que no
  marca llegadas tarde ni faltas (sin horario) y cargar horarios de dias pasados (administracion si).
- Enlaces: chip "Ayuda" (abre en otra pestaña) en los menus de `cashops/layout.html` y
  `treasury/layout.html`, y "Guias de uso" en la landing.
- Publico: ejemplos con datos inventados. `ayuda/tests.py` falla si una pagina nombra a un cliente.
- Fase 2 (guias de caja para cajeros y de tesoreria para administracion): hecha el mismo dia, ver
  la entrada de arriba. `MANUAL_USUARIO.md` (mayo) y el manual de julio del traspaso siguen
  desactualizados: no usarlos como fuente.
- Tests: `ayuda.tests` (19).

### Venta interna: las facturas del proveedor interno son ventas de su local (2026-11-16)

- Pedido de tesoreria (16/11): lo que los locales cargan como deuda de la panaderia propia
  (proveedor interno, US-3.20) tiene que contar como venta de la panaderia, sin efectivo. Hasta
  ahora contaba solo como gasto del local que compra; el local de la panaderia mostraba solo las
  ventas de caja que tesoreria carga a mano (lo que le cobra a la otra empresa).
- Decision: lectura DERIVADA, sin cajas ni movimientos. `Proveedor.sucursal_vendedora` (FK a
  Sucursal, null, "Local propio que vende") une al proveedor interno con su local.
  `services._internal_sales`: facturas del proveedor interno con local propio cargadas a un local
  de la MISMA empresa, con las reglas con que esa factura cuenta como gasto (no anulada, con
  rubro, importe total, `periodo_referencia`). `build_economic_period_snapshot` las suma a
  `sales_total` y las informa aparte en `internal_sales_total`. Van sin rubro de venta (fila "Sin
  rubro"): no activan objetivos.
- Efectos: el local propio las ve como ventas; al local que compra no le cambia nada; en el total
  de la empresa suben las ventas y el resultado deja de contar dos veces el costo (la venta
  compensa el gasto), y el general vuelve a ser la suma de sus locales. Es RETROACTIVO: cambia la
  lectura de todos los meses con facturas del proveedor interno. Anular o editar la factura
  corrige la venta sola. Queda afuera la factura a un local de otra empresa (se cobra de verdad y
  entra por caja) y la que no tiene sucursal.
- Pantalla: "Ventas base" del dashboard de tesoreria aclara "Incluye $ X de ventas internas a
  locales propios, sin efectivo"; el PDF Situacion economica suma una nota con el importe. El
  detalle por rubro y por grupo no cambia (lista egresos).
- Configuracion: ninguna pantalla de la app edita el local propio; se define en el admin
  (`ProveedorAdmin`) o con `services.set_supplier_selling_branch`. Solo un proveedor interno
  puede tenerlo (`Proveedor.clean`); `set_supplier_internal(es_interno=False)` lo limpia.
  En produccion hay que definirlo despues del deploy: OVEJA NEGRA ARMADI SRL -> su sucursal.
- Lo que NO hace: no crea ventas de caja ni toca la caja fuerte. Lo que la otra empresa paga en
  efectivo se sigue cargando a mano como caja del local de la panaderia.
- Migracion `treasury/0040_proveedor_sucursal_vendedora` (AddField nullable, no toca datos).
- Tests: `treasury/tests_venta_interna.py` (19) y 1 en `cashops/tests_proveedor_interno.py`;
  suite 1470 OK (6 skipped); `makemigrations --check` sin cambios.

### Cajero fijo en mas de un local: abre caja y ficha (2026-11-13)

- Pedido de tesoreria (13/11): un cajero pasa de un local a otro y el lunes tiene que poder abrir
  caja en el nuevo. El usuario fijo solo abria caja en su sucursal base (una sola); fichar ya
  aceptaba "Otros locales donde ficha asistencia" (D14).
- Decision: el MISMO campo (`User.sucursales_asistencia`, sin cambiar el nombre interno) pasa a
  ser "Otros locales donde trabaja (abre caja y ficha)" y vale tambien para abrir caja.
  `User.locales_de_trabajo()` = base + esos; `locales_de_fichaje()` lo llama. En produccion nadie
  lo tenia cargado: no cambia nada a ningun usuario hasta que se tilde un local.
- `open_box`, `CajaAperturaForm` (selector con sus locales, arranca en la base, filtrado por las
  empresas del alcance) y `BoxEditForm` aceptan base u otros locales; un local no tildado se
  sigue rechazando. La deuda cargada desde la caja ofrece siempre el local de la caja (antes
  ofrecia solo base + "Sucursales adicionales para cargar deuda") y arranca en el.
- Migracion `users/0022` solo cambia el nombre visible. Manual de administracion actualizado.
  Tests: `cashops/tests_otros_locales.py` (9); suite 1450 OK (6 skipped). Sin cargo (Mateo).

### Interruptor "Servicio vencido" (2026-11-09)

- Pedido de Mateo (09/11): vencio el mantenimiento y no pagaron; el cartel mensual no hizo
  efecto y sacarles permisos es demasiado. Por que no llego: lo ve solo `is_admin_role`
  (tesoreria nunca lo vio) y pasado el 9 desaparece solo, porque el sistema no sabe si pagaron.
- Contrato de cambio: OPTIMA = un tilde en `/admin/` que mantiene el cartel en rojo todos
  los dias hasta destildarlo y que tambien ve quien lee tesoreria; ACEPTABLE = ampliar el
  aviso mensual a tesoreria; NO OPTIMA = sacar permisos o bloquear (pega en los cajeros,
  dificil de volver atras). Se hizo la OPTIMA. Solo lectura/bloqueo queda como paso aparte.
- `core.ConfiguracionSistema.servicio_vencido` (default False, migracion `core/0002`, sin
  datos) y `estado_de_avisos()` (los dos tildes en una consulta, sin crear la fila).
  `service_notice_for`: con el tilde, `build_overdue_notice()` (danger, sin fecha a
  proposito) para `is_admin_role` o `can_read_treasury()`; le gana al aviso mensual y no
  depende de `SERVICE_NOTICE_DUE_DAY`. Sin el tilde todo sigue igual (tesoreria no ve el
  mensual). Costo: ahora es 1 consulta por pk en cada pedido autenticado (antes 0 fuera de
  la ventana); los permisos de tesoreria se miran solo con el tilde puesto.
- Copy: "El servicio de alojamiento de Gerayse se encuentra vencido." y nada mas (Mateo,
  10/11: "dejalo al cartel hasta vencido nomas"; se saco "Para evitar la interrupcion del
  sistema, regularice el saldo pendiente a la brevedad."). Sin nombres, sin hablar de datos.
  No bloquea nada.
- Riesgo conocido: cualquier superusuario (incluida la cuenta `admin` compartida) puede
  destildarlo; se resuelve rotando esa contrasena.
- Tests: `ServicioVencidoTests` (11) en `core/tests_service_notice.py`; el test de 0
  consultas fuera de la ventana pasa a 1. Suite 1441 OK (6 skipped), `makemigrations
  --check` sin cambios. PRODUCCION.md explica como usarlo.

### Eliminar caja trabada por una deuda con pagos: link a la deuda (2026-11-05)

- Pedido (05/11): al eliminar una caja, el aviso "La deuda #N originada en esta caja tiene pagos
  registrados" nombraba la deuda pero no llevaba a ella, y decia "anula esa deuda", cuando una
  deuda con pagos no tiene el boton Anular en tesoreria. Tesoreria no encontraba como seguir.
- Ahora el numero es un link a la deuda en otra pestana (solo para quien puede leer tesoreria;
  al resto le queda el texto) y el aviso dice lo que hay que hacer: anular esos pagos y volver a
  eliminar la caja, la deuda se anula junto con ella. El servicio `annul_box` manda el error con
  `code=CODIGO_DEUDA_CAJA_CON_PAGOS` y `params={"deuda_id"}`; la vista arma el link. Los links
  dentro de `.error`/`.errors` se ven subrayados (el reset global de `a` los dejaba como texto).
- No cambia ninguna regla: la caja sigue sin poder eliminarse con pagos vivos. Tests: 2 nuevos en
  `EP13BoxExpenseDebtTests` (link para tesoreria, texto sin link para la cajera); suite 1430 OK.

### Egresos en efectivo, uno por uno (2026-11-05)

- Pedido de Tais (05/11, audio): ver todo lo que salio en efectivo, de la caja fuerte y de los
  locales, por sucursal y rubro, operacion por operacion, para ir tildando y conciliar. No habia
  una pantalla asi: el libro de efectivo central no tiene los gastos de los locales ni filtra por
  rubro, y "Ver composicion" del informe muestra la factura como deuda y no el pago en efectivo.
- Pantalla nueva, solo lectura: Tesoreria -> Reportes -> "Egresos en efectivo"
  (`treasury:egresos_efectivo`, `/tesoreria/egresos-en-efectivo/`) + descarga a Excel con columna
  "Conciliado" y total SUBTOTAL que acompana el filtro (`treasury:egresos_efectivo_excel`).
  Filtros: fechas (por defecto el mes en curso), sucursal, rubro, origen. Permiso: lectura de
  tesoreria. Respeta las empresas seleccionadas siempre, aunque venga una sucursal por URL.
- `treasury/egresos_efectivo.py` (`leer_egresos_efectivo`, `excel_egresos_efectivo`). Entran:
  EGRESO_PAGO y EGRESO_ADMIN de la caja fuerte por `fecha`, y los GASTO de las cajas por
  `fecha_operativa` (sin cajas anuladas). No entran depositos al banco, ajustes de saldo
  (arqueos, cierres negativos), aportes ni anulados. El pago de factura toma sucursal, rubro y
  proveedor de la factura, y el filtro por sucursal/rubro tambien la mira.
- Decision: los gastos de cajas SIN VALIDAR entran marcados (la plata ya salio del local); por eso
  el total de locales puede ser mayor que "Gasto caja" del informe economico, que los suma recien
  al validar. Se aclara en pantalla.
- Bug conocido NO tocado en este slice: en el libro de efectivo central, filtrar por sucursal
  pierde los pagos de facturas (EGRESO_PAGO no guarda `sucursal_gasto`; `scope_central_cash_movements`
  filtra por `sucursal_gasto`/`sucursal_origen`). Cambiar el scope afecta saldos por sucursal y
  disponibilidades: va aparte.
- Tests: `treasury/tests_egresos_efectivo.py` (18). Suite 1428 OK (6 skipped). Probado en local
  con datos ficticios, 1366 px y celular (la tabla scrollea adentro, la pagina no).

### Reparto de egresos entre sucursales (2026-11-06)

- Pedido de Tais (04/11, confirmado 06/11): impuestos de ARMADI con la clave Terminal 27,
  Yo Helados 4, Centro 25, EB1 34, EB2 10; sueldos de estructura (Maria, Nacho, Ariel, Rafael,
  Macarena) en partes iguales entre todos los locales, con la heladeria.
- Decision: repartir = registrar UN egreso POR SUCURSAL con su parte (convencion que tesoreria
  ya usaba a mano, p. ej. "Sueldos (Ariel)" 4 x 750 mil, y el importador de planillas). Ninguna
  lectura cambia (resultado por sucursal, libro de efectivo, banco). Opcion OPTIMA para el
  pedido; no se toca el modelo de egreso.
- Modelos `ClaveReparto` (empresa, nombre, activa) + `ClaveRepartoSucursal` (sucursal,
  porcentaje), migracion 0038. Semilla 0039: crea "Impuestos" y "Sueldos de estructura" solo si
  existen TERM-01, YH-05, CENT-02, EB1-03, EB2-04 de una misma empresa (prod/staging); la
  panaderia PP-OV-06 queda afuera (no es un local; supuesto, editable). Admin con inline que
  exige 100 % y sucursales de la empresa; sin borrado (se desactivan).
- `treasury/reparto.py`: `repartir_importe` (centavos, la ultima parte se lleva el redondeo,
  ninguna parte negativa ni de $ 0), `validar_clave` (activa, suma 100, empresa, sucursales
  activas, se valida al usar), token por parte = uuid5(token del form, sucursal) -> reenviar
  no duplica.
- Servicios `register_egreso_tesoreria_repartido` y `create_bank_movement_repartido` (atomicos,
  todo o nada). El debito repartido: solo DEBITO, no RETIRO, cuenta de la misma empresa.
- UI: campo "Repartir entre sucursales" en Egreso de tesoreria y en el ALTA de movimiento
  bancario (no en editar); en banco se oculta con la sucursal en creditos. El selector muestra
  los porcentajes. Sin claves en la empresa, el campo no aparece (Vivre).
- No cubierto: repartir un movimiento ya cargado; facturas (CuentaPorPagar).
- Tests: `treasury/tests_reparto.py` (26). Suite 1410 OK (6 skipped). Probado en local con
  datos ficticios (egreso de caja fuerte y debito de banco).

### Pedidos de Tais del 04/11: validaciones y PDF economico (2026-11-04)

- Rama `fix/pedidos-tais-2026-11-04` desde `main`. Dos slices, un commit cada uno.
- Validaciones: la cola ordena primero las pendientes y despues las rechazadas, cada grupo por
  fecha (`box_validation_queue`, `Case/When` sobre `validacion_estado`). Las 11 rechazadas de
  Vivre de junio/julio quedaban arriba y Tais tenia que bajar para validar las del dia. Solo
  orden, sin datos.
- PDF "Situacion economica": a pedido de Tais ("que en reportes solamente salga ventas,
  egresos, resultado"; "en el gerayse que siga apareciendo asi porque me sirve") el PDF muestra
  solo Ventas, Egresos y Resultado (margen como aclaracion), y la tabla pasa a "Egresos por
  rubro" con una sola cifra y el %. Sin caja/tesoreria/deuda separados, sin objetivos ni
  desvio, sin la palabra "deuda" (las facturas sin rubro se avisan como "facturas"). Nota:
  Egresos = caja + tesoreria + facturas del periodo, pagadas o no; lo que falta pagar va en el
  Desglose de deudas. La pantalla del dashboard NO cambia.
- `build_economic_period_snapshot` suma la clave `expense_total` (caja + tesoreria + facturas
  del periodo) y `economic_result = sales_total - expense_total`: mismo valor que antes, pero el
  reporte lee la clave y no calcula plata.
- Contexto de datos (lectura de produccion del 04/11, solo lectura; cifras fuera del repo):
  siguen abiertas cientos de facturas del 24/09 al 26/10 que Tais dice pagadas; todas las de
  octubre las cargan las cajeras desde la caja y el pago se carga despues en tesoreria. La
  regularizacion NO se hizo todavia: el comando pagaba en EFECTIVO desde la boveda (la de Vivre
  ya coincide con el conteo de Tais).
- D3 retomado (pedido de Mateo, mismo dia): la REGULARIZACION se reemplaza sola.
  - `_register_payment`: con la deuda bloqueada, un pago con fondos anula las REGULARIZACION
    vivas (motivo "Reemplazada por el pago real") y registra el real; si cubre menos, vuelve a
    regularizar solo la diferencia (misma fecha, referencia "<lote> (resto)") y la deuda sigue
    PAGADA. Todo en la misma transaccion: si el pago falla, no se anula nada. Re-chequeo del
    token despues del lock (dos envios del mismo form no reemplazan dos veces). INTERNO sigue
    sin reemplazarse (`_ensure_not_settled_without_funds` ahora solo mira INTERNO).
  - `saldo_para_pago_real` (saldo + regularizado) en `pay_debt_from_bank_movement`.
  - `forms.open_payables_queryset` (lo usan todos los selectores de pago: transferencia,
    cheque, ECHEQ, efectivo, pago por proveedor y repartir/pagar desde un debito) trae tambien
    las regularizadas, despues de las abiertas, con `saldo_a_pagar` y `es_regularizada`; las
    pantallas las rotulan "regularizada". El detalle de la deuda regularizada explica y ofrece
    los botones de pago. Las lecturas de deuda (dashboard, reportes, listado) no cambian: la
    regularizada sigue PAGADA.
  - Comando `regularizar_deudas --sin-movimiento` (modo general): cancela con REGULARIZACION,
    sin caja fuerte ni banco y sin atar debitos (los posibles pagos quedan para revisar).
    `MEDIOS_DEL_COMANDO` suma REGULARIZACION para que `--revertir` funcione. Los restos
    "(resto)" no llevan el token del lote: revertir el lote no los toca.
  - No cubierto: las candidatas del importador de planillas (herramienta de una vez).
  - Tests: `treasury/tests_reemplazo_regularizacion.py` (nuevo, 18) + `SinMovimientoTests`
    (6) en `tests_regularizar_deudas.py`; ajustados 2 de `tests_pago_sin_movimiento.py`.
    Suite completa 1376 OK (6 skipped).
- 05/11: regularizacion REG3 aplicada en produccion con `--sin-movimiento` (OK de Mateo): cajas
  fuertes y bancos sin cambios, resultado economico igual. Detalle y cifras fuera del repo.
  Mismo dia, REG4 con el 27/10 inclusive (Mateo: "27/10 inclusive deben ir pagadas"): queda
  abierta la mercaderia desde el 28/10.
- Flujo de disponibilidades, saldo inicial sin cierre previo (05/11): `build_disponibilidades_snapshot`
  arrancaba en 0 (efectivo y bancos) cuando no habia ningun cierre anterior en el alcance, y en
  produccion nunca se cerro un mes: octubre de Vivre mostraba 0 con la caja fuerte negativa al
  30/09. Ahora, sin cierre previo, el efectivo sale de `_central_cash_balance_until(dia anterior)`
  y cada banco de `_bank_balance_until(dia anterior)` (respeta el saldo inicial cargado). Con un
  cierre todo sigue igual (foto congelada). Consecuencia: el primer cierre guarda el saldo real y
  no 0 + flujos del mes. La pantalla aclara de donde sale el saldo inicial. No cubierto: con
  cierres de UNA empresa en el consolidado, o un hueco entre el ultimo cierre y el mes mirado, se
  sigue usando solo la foto del ultimo cierre (como antes). Tests: `SaldoInicialSinCierreTests`
  (8) en `tests_cierre_por_empresa.py`. Suite 1384 OK (6 skipped).

### Celular usable, S1 layout comun (2026-10-23)

- Pedido de Mateo (captura de la ficha de usuario en staging): Gerayse se usa incomodo en el
  celular en todas las pantallas. Relevamiento a 375 px con Edge headless: menu de 273 px
  (289 en tesoreria), 35 de 41 objetivos tactiles menores a 44 px, botones principales de
  36 px sueltos a la izquierda, margenes de escritorio (el `@media (max-width: 640px)` de las
  dos shells estaba ANTES del bloque "Prolijidad" y nunca se aplicaba: 283 px utiles de 375).
- S1 en `feat/movil-usable` (desde `main`, para no mezclarse con EP-14): el menu entero vive en
  un `<details class="nav-drawer">` que en escritorio esta siempre abierto con el summary oculto
  (render identico: topbar de 55 px) y en celular arranca plegado (script inline; sin JS queda
  abierto, como antes) y se abre como lista en flujo; Config y empresas tambien se despliegan en
  flujo y no tapan nada. Bloque "Celular (hasta 640 px)" al final de cada `<style>`, despues de
  "Prolijidad": 44 px en chips, botones, campos e items de menu; boton principal a todo el
  ancho; `.list-actions` en grilla de dos columnas; margenes de 12/14 px. `[hidden] { display:
  none !important }` en las dos shells: `.button-secondary` le ganaba al atributo y en Fichar se
  veian "Usar la camara" y "Apagar la camara" a la vez.
- Resultado a 375 px: topbar 273 -> 75 px; objetivos < 44 px: 35/41 -> 3/41 (la marca y los dos
  checkboxes de empresas); alto del dashboard 4079 -> 3446 px; ficha de usuario 5379 -> 3825 px.
  Escritorio (1366 px): mismas alturas y posiciones que antes.
- Tests: suite completa 1109 OK (6 skipped) sobre main + S1; `makemigrations --check` sin
  cambios. Capturas antes/despues fuera del repo (scratchpad de la sesion).
- S2 a S6 hechos el mismo dia con el OK de Mateo ("segui con S2 a S6 y subi cada uno a
  staging"); cada slice es un commit propio mergeado a staging por separado, con la suite
  completa en verde (1295 OK, 6 skipped) antes de cada push. Todo dentro de
  `@media (max-width: 640px)`: en PC no cambia nada (verificado con capturas a 1366 px, mismas
  alturas y posiciones). Bloque generico `.plegable-movil` en las dos shells: un
  `<details open>` cuyo summary no se ve en escritorio y que un script al pie del body pliega
  en celular (sin JS queda abierto).
  - S2 `users/user_detail.html`: toggles Lectura/Escritura de 44 px a lo ancho (siguen siendo
    los `button.badge` de siempre) y la descripcion de cada modulo plegada en "Que permite".
  - S3 `cashops/dashboard.html`: envoltorio `.dashboard-flow` en flex column con `order`: con
    caja elegida la tarjeta de la caja va primero y adentro suben las acciones (Registrar
    venta, Cerrar caja...); sin caja, la lista de cajas abiertas; los filtros de "Vista actual"
    quedan plegados en "Cambiar vista". Registrar venta pasa de 2633 px de scroll a la primera
    pantalla.
  - S4 Usuarios, Personal, Roles y Sucursales: el buscador tenia `style="align-items:end"`
    inline y en celular quedaba corrido a la derecha; pasa a `.row--filtros` (mismo valor en
    escritorio, a lo ancho en celular).
  - S5 `treasury/layout.html`: `.summary-grid` en una columna y cada `.summary` con el rotulo a
    la izquierda y el importe a la derecha, como un extracto; los filtros, a lo ancho.
  - S6 `asistencia/fichar.html` (rama `feat/movil-asistencia` desde staging, porque la app
    asistencia todavia no esta en main): la explicacion larga se pliega en "Como funciona" y la
    camara entra en la primera pantalla.
- Queda sin tocar, a proposito: la barra lateral de `base.html` (login) ya estaba bien; los
  checkboxes del selector de empresas miden 14 px pero su fila mide 44 px.

### EP-14 asistencia del personal con QR (aprobada 2026-10-21)

- Pedido de Tais: fichar con QR a 85 empleados (ARMADI y Vivre) en 6 locales; hoy anotan en un
  cuaderno y el cajero lo pasa a una planilla de Google.
- 20/10 version 1 rechazada por precio. 21/10 version simple aprobada: QR que marca entrada y
  salida + Excel por mes con una hoja por empleado. Sin horarios, tardanzas ni avisos.
- 21/10 Mateo decidio hacerlo DENTRO de Gerayse (app `asistencia`, mismo deploy, base y login); el
  PDF, que dice servidor y base propios, queda como esta. Backlog en
  `docs/epics/EP-14-asistencia-con-qr.md`: US-14.1 a US-14.9, en orden.
- **US-14.1 hecha** (21/10, `feat/asistencia-qr` -> `staging`): permisos por accion
  `ASISTENCIA_FICHAR` ("asistencia_fichar") y `ASISTENCIA_ADMIN` ("asistencia_admin") en
  `users.PermissionModule`, wrappers `can_fichar_asistencia` / `can_administrar_asistencia` /
  `can_access_asistencia`, entradas en `PERMISSION_MODULE_META` y migracion
  `users/0020_permisos_asistencia` (solo AlterField de choices: los roles no admin quedan en False
  por legacy y por `ensure_permission_rows`). App `asistencia` con `permissions.py` (can_/ensure_),
  `/asistencia/` (403 sin permiso) y chip "Asistencia" en los layouts de caja y de tesoreria. El
  CI suma `asistencia` a compileall y test.
- FIX incluido: `users/views.py` `_permission_rows_for_role` leia `role.permissions.all()` con el
  prefetch de `role_detail` y no veia las filas que `ensure_permission_rows` acaba de crear: tras
  sumar un modulo al enum, la primera apertura de cada rol existente daba KeyError (500). Ahora
  lee `RolePermission.objects.filter(role=role)`. Regresion en `users/tests.py`.
- Tests: `asistencia/tests.py` (21) + la regresion; suite 1131 OK (6 skipped);
  `makemigrations --check` sin cambios. Revision adversarial (4 dimensiones): sin hallazgos
  confirmados.
- Riesgo conocido, preexistente: un usuario con asistencia y sin Caja cae en 403 al loguearse
  (`LOGIN_REDIRECT_URL` va a `cashops:dashboard`). No afecta a cajeros ni a administracion;
  tenerlo en cuenta si se crea un usuario solo para fichar.
- 21/10 la cliente va a fichar con el celular: la camara pasa a ser US-14.4 y el lector USB
  US-14.8 (epica reordenada).
- **US-14.2 hecha** (21/10): modelo `asistencia.Empleado` (migracion `asistencia/0001_initial`:
  DNI normalizado y unico entre activos con UniqueConstraint condicional, empresa y local de esa
  empresa, baja logica con quien/cuando), alcance estricto en `asistencia/alcance.py` (activa +
  permitida + seleccionada; no se importa el `_get_empresa_ids` privado de cashops/treasury),
  servicios en `asistencia/services.py`, listado/alta/edicion/baja/reactivacion y carga CSV/XLSX
  en dos pasos (`asistencia/importacion.py`). Empleado ajeno por URL -> 404.
- `treasury/lectura_xlsx.leer_xlsx` suma topes opcionales `max_hojas`, `max_columnas` y
  `max_filas` (levantan `LibroDemasiadoGrande`); sin topes se comporta igual que antes, y las
  llamadas de treasury no cambian. Hacian falta porque una celda en una columna absurda le pedia
  gigas de memoria al armar la fila.
- Revision adversarial (5 dimensiones + 2 rondas sobre los arreglos): se corrigieron nombres de
  empleados de otra empresa en los mensajes de DNI repetido, la baja trabada si el local cambia de
  empresa, el tope del xlsx que se salteaba, 500 con CSV/XLSX raros, DNI con formato fecha o con
  digitos Unicode, apellido en columna aparte, NUL en Postgres y el token de confirmacion.
- **US-14.3 hecha** (21/10): `Empleado.codigo_carnet` (`GA1` + 24 base32 al azar, unico, nunca datos
  personales) y `CarnetAnulado` (codigo viejo, motivo, quien, cuando). Migraciones asistencia
  0002-0004 separadas a proposito: campo null, RunPython que da un codigo a cada empleado ya
  cargado, y recien despues unico (en Postgres no se altera la tabla en la misma transaccion que
  actualiza filas). `anular_carnet` rechaza un doble envio (cuenta de anulaciones que vio la
  pantalla). PDF en `asistencia/carnets.py`: 10 por A4, el texto se achica antes de cortar y un
  recorte impide que pise el QR (un nombre largo lo volvia ilegible); verificado decodificando los
  QR renderizados con zxing.
- US-14.4 (21/10, en staging, falta solo probar en celulares reales): modelo `Marca` (migracion
  asistencia 0005), `asistencia/fichaje.py` (`fichar`: hora del servidor, local = sucursal base del
  cajero, entrada abierta < 16 h -> salida, doble escaneo < 2 min sin marca, rechazos por carnet
  anulado/desconocido/empleado de baja/sin local; lock por empleado), pantalla `/asistencia/fichar/`
  con codigo tipeado + Enter y camara (`static/asistencia/fichar-camara.js` + jsQR 1.4.0 vendorizado
  en `static/asistencia/vendor/`, licencia al lado). Prueba de punta a punta con camara simulada en
  el navegador: lee, registra una marca, no duplica y avisa sin permiso.
- **US-14.5 hecha** (21/10): `Marca` suma `motivo` (manual) y anulacion (`anulada`, `anulada_en`,
  `anulada_por`, `motivo_anulacion`; migracion asistencia 0006). Servicios `agregar_marca` (motivo
  obligatorio, local activo de una empresa permitida, nada a futuro, sin duplicar por doble envio)
  y `anular_marca` (no borra). El fichaje ignora las anuladas. Pantalla `/asistencia/marcas/`.
- OJO al escribir codigo desde la terminal: un heredoc de bash pasado a python convirtio `\x00` en
  bytes reales dentro de `services.py`. Para texto con escapes usar las herramientas de archivos.
- **US-14.6 hecha** (21/10): Excel del mes en `/asistencia/excel/` (`asistencia/excel.py`, dependencia
  nueva `openpyxl==3.1.5`). Una hoja por empleado, todos los dias, pares entrada/salida, horas del
  dia, observacion y total. Entran los activos del alcance y los de baja con marcas en el mes.
- 22/10 revision a fondo del Excel y del respaldo (dos revisores, hallazgos reproducidos):
  - Excel: horas a minuto (08:00:50-16:00:05 daba 7:59), nombre de hoja por largo UTF-16 y sin
    apostrofo al final (si no, Excel no abria el libro entero), mes solo ASCII, y un dado de baja
    cuya unica marca cierra el mes anterior no lleva hoja.
  - Respaldo: destino mal escrito da error; nombre `asistencia-<entorno>-...` con
    `RAILWAY_ENVIRONMENT_NAME`; limpieza por 30 dias y minimo 30 archivos, solo del entorno;
    latido `RESPALDO_OK_URL`; la restauracion verifica empresas/locales, deja vacios usuarios
    borrados, chequea las FK antes de reiniciar ids y no hace UPDATE previo; generar lee de a
    tandas (60.000 marcas: 3 MB de memoria).
  - `.gitattributes` nuevo: PDF/xlsx/imagenes binarios (reportlab escribe PDF en ASCII y el
    autocrlf de Windows los rompia al hacer checkout).
- 22-23/10: staging no desplego nada de EP-14 por la caida e incidente de seguridad de Railway del
  21/10 (builds pausados; Hobby volvio el 23/10). Railway indica reconectar la integracion con
  GitHub si los deploys no arrancan. Antes de probar en staging, confirmar que el deploy de
  `Gerayse / staging` tenga el ultimo sha (`gh api repos/Froaky/gerayse1.0/deployments`).
- Lo que queda de EP-14 no es del chat de desarrollo:
  - US-14.7 respaldo: codigo y tests hechos. Falta el chat de servidor: bucket, variables, cron y
    prueba real segun `docs/asistencia-respaldo.md`; despues se marca [x].
  - US-14.8 lector USB: tests hechos (`asistencia/tests_lector.py`); solo falta probar con un
    lector 2D real (Mateo) para marcarla [x].
  - US-14.9: manuales (ver la nota del 26/10 sobre el formato). Falta el arranque real (carga,
    permisos y sucursal base de los cajeros, carnets impresos), que hacen Mateo y Tais, sin piloto.
  - 26/10 llego el listado del personal: 75 empleados en las 7 sucursales (EB1-03 11, PP-OV-06 3,
    EB2-04 6, TERM-01 11, YH-05 4, CENT-02 11, VIV-01 29), SIN DNI. Se armo el archivo en el
    formato de "Cargar desde un listado" con la columna DNI vacia para que la complete el cliente
    (fuera del repo: datos personales, en el escritorio de Mateo). Probado con la carga real y DNI
    inventados: 75 de 75 listas. Una persona figura en ARMADI y en MAPOGO: como el DNI no se repite
    entre activos, lleva un solo carnet y ficha en los dos locales; falta saber en que empresa va.
  - 26/10 Mateo decidio arrancar sin DNI (EP-14 D10): DNI opcional, migracion
    `asistencia/0007_dni_opcional`. Sin DNI no se repite el nombre en la empresa. El listado real
    sin DNI pasa la carga real: 75 de 75 listas. Archivo final: `Personal para cargar en
    Gerayse.xlsx` en el escritorio de Mateo.
  - 26/10 en staging: cargados los 75 (0 rechazos) y el PDF de carnets sale con 75 en 8 hojas.
    Mateo como admin no podia fichar (sin sucursal base): EP-14 D11, quien administra elige el
    local en Fichar; el cajero sigue fijo en su sucursal base.
  - 26/10 codigo de carnet de 6 digitos (D12) y aviso encima del video al escanear (D13). Mateo
    lo probo en staging con el celular.
  - **26/10 12:05 EP-14 + celular en PRODUCCION** (main = bf1e73a, OK explicito de Mateo; deploy
    de production y demo OK a las 12:06). Falta el arranque: permisos (Administrar a Mateo,
    Fichar + sucursal base a los cajeros), subir el listado de 75 (preguntar a Tais por los 10
    que faltan para 85 y la empresa de Rodrigo Correa), imprimir carnets y mandar el manual. Del
    chat de servidor: respaldo diario (`docs/asistencia-respaldo.md`) y rotar secretos.
  - 26/10 (en staging, no en main): pantalla "Por local" (D15), cajero fijo en su local salvo
    "Otros locales donde ficha asistencia" en su ficha (D14, migracion users/0021). En main desde
    el 26/10 12:30 (285d438).
  - 26/10 boton "Carnet celular" en el padron (EP-14 D16): PDF vertical de un empleado para
    mandarlo por WhatsApp y mostrarlo en la pantalla. Los carnets se bajan de a uno con "Carnet"
    (impreso) o "Carnet celular"; "Imprimir carnets" baja todos juntos. En main desde el 26/10
    15:43 (7abf33d, OK de Mateo), junto con el manual de marca.
  - **26/10 (16:30 aprox.) listado cargado en PRODUCCION** (pedido de Mateo, logueado el en el panel): 75
    cargadas, 0 rechazadas (VIV-01 29, TERM-01 11, CENT-02 11, EB1-03 11, EB2-04 6, YH-05 4,
    PP-OV-06 3); el PDF de carnets sale con 8 hojas. Los codigos de produccion son otros que los de
    staging: los carnets de staging no sirven. El manual de administracion dice ahora que la
    primera carga la hizo sistemas y que Tais agrega a los nuevos. Siguen pendientes los 10 que
    faltan para 85 y la empresa de Rodrigo Correa.
  - 27/10 carnets celular de varios juntos (EP-14 D17, pedido de Mateo): casillas en el padron +
    "Marcar todos" y "Bajar carnets celular", que baja un ZIP con un PDF por persona
    (`carnet-celular-<nombre>.pdf`) para adjuntar en WhatsApp. En main desde el 27/10 11:55
    (39965a3, OK de Mateo; deploy de production y demo OK, CI OK).
    Manual de administracion actualizado (seccion "A varios juntos", artefacto v7 y Escritorio).
  - **30/10 horarios, resumen, tardanzas y faltas (EP-14 D18, US-14.10 a US-14.15)**, pedido de
    Tais via Mateo. En staging; a main con OK de Mateo.
    - Asistencia -> Reglas: jornada diaria (8:30) y tolerancia de llegadas tarde del mes (30 min)
      por empresa, editables. Nada de eso queda fijo en el codigo.
    - Asistencia -> Horarios: grilla semanal por local. Cada casilla: "8", "8:30", "8 17" (turno
      cortado), "F" o vacio. El encargado carga hasta el dia anterior; hoy y lo pasado, solo
      administracion. Historial de cambios (`HorarioCambio`).
    - Permiso nuevo "Cargar horarios de asistencia" (users/0022). Los grupos ya existen: Usuarios ->
      Roles. Al pasar a produccion hay que crear el rol "Encargado de local" (fichar + cargar
      horarios) y asignarlo a cada encargado con su sucursal base: eso lo hace sistemas.
    - Excel: primera hoja "Resumen" (por local, con filtro) y, por dia, Horario, Horas extra,
      Tarde (min) y Falta/Franco/Sin horario. La cuenta esta en `asistencia/resumen.py`; los tramos
      se movieron sin cambios a `asistencia/jornadas.py`.
    - Feriados: no (decision de Mateo, los calcula el cliente). El manual dice poner F.
    - Reglas, horarios e historial entran al respaldo diario.
    - Manuales: el de administracion (artefacto v8) y uno nuevo para encargados
      (claude.ai/artifact/7NJBHqPXz9rCB3fVzAJtr5). Desde el 27/11 viven en `/docs/` (app `ayuda`).
      HTML y PDF de los dos en el Escritorio.
    - Pendiente de Tais: quien es el encargado de cada local y si ya tiene usuario.
    - Revision independiente del 30/10 (4 miradas + verificadores; 22 hallazgos confirmados,
      todos arreglados, detalle en la epica D18). Lo principal: la tardanza va por ventanas de
      turno (antes, quien venia solo a la tarde daba 545 min tarde); la grilla guarda solo lo
      cambiado y avisa si otro cambio la misma casilla (antes una pantalla vieja pisaba en
      silencio); candado de Postgres por local para el doble envio. Probado en Postgres 16 local
      (`asistencia/tests_horarios_postgres.py`, se saltea en SQLite/CI).
    - Segunda revision (verificar los arreglos): 20 de 22 cerrados y 10 regresiones del primer
      arreglo, todas arregladas. La franja de cada turno quedo en 2 h antes y 8 h despues
      (`ANTES_DE_HORA`/`DESPUES_DE_HORA` en resumen.py: si Mateo quiere otros numeros, se cambian
      ahi); la baja no toca la grilla y reactivar limpia los dias de baja; los originales de la
      grilla van en un campo por fila.
    - Tercera revision: 7 hallazgos nuevos de severidad baja, arreglados. La franja de un turno de
      noche no pasa de las 5 de la mañana del dia siguiente al de su horario (`FIN_DE_LA_NOCHE`):
      faltar a las 22 y entrar 5:30 al otro dia es falta. "8,15hs" se rechaza como "8,15". La hoja explica en las dos filas la
      entrada que es del turno de otro dia. Quien llego mas de 2 h antes y se quedo no se senala.
      Al reactivar se sacan tambien los turnos de hoy que ya empezaron. Limites anotados en la
      epica (Excel bajado de madrugada, dias de baja como "sin horario").
    - Cuarta revision: sin regresiones en los numeros (8580 escenarios al azar); 9 hallazgos,
      arreglados. El dia de la baja cuentan solo los turnos de antes de la baja, y reactivar saca
      los que empezaban estando de baja (tambien con baja y vuelta el mismo dia). "Llego antes y
      se quedo" vale aunque el tramo venga del dia anterior, pero no si empezo con la entrada de
      otro turno (doble turno de corrido = mismas marcas que una salida olvidada: se senala y se
      arregla partiendo el tramo en Marcas). La vuelta de un corte despues de medianoche es del
      turno de noche (ya no tapa la falta de la noche siguiente). Salida y entrada a mano en el
      mismo instante: primero la salida, en tramos y fichaje. Grilla: escribir en un dia cerrado
      lo que ya esta no frena.
  - **Manuales (26/10, corregido a pedido de Mateo):** van con el formato del "Manual para la
    administracion" de julio (traspaso, `anexos/documentos-de-la-cuenta-claude/`): pagina HTML con
    encabezado, indice, secciones numeradas, pasos, notas Tip/Ojo, antes/ahora, checklist,
    preguntas frecuentes, dia de ejemplo y problemas; **de vos y en tono calido**. Publicados como
    Artifact (administracion: claude.ai/artifact/BCc1i1Ss5NpusFY1RXgqgi; cajeros:
    claude.ai/artifact/HAz4ZLjfVFfDQ3CLqRJM6V; desde el 27/11 la version viva esta en `/docs/`,
    app `ayuda`, y los Artifacts quedaron viejos); HTML + PDF en el escritorio de Mateo
    (`gerayse/manuales`). El PDF se imprime de la pagina con Edge headless (`--print-to-pdf`).
  - **Manual de marca (26/10):** todo documento (informe, manual, presupuesto) sale de
    `docs/marca/` (hoja `gerayse-documento.css`, plantillas, `armar.py` para HTML + PDF + Artifact)
    siguiendo la skill `documentos-gerayse`. Los dos manuales de asistencia ya estan con esa hoja.
  - Copy: las pantallas de asistencia hablan de vos ("Escaneá", "Elegí un mes"), igual que caja y
    tesoreria ("No tenés permiso..."), y los manuales tambien. El "usted" queda para avisos
    formales al cliente en pantalla (cartel de vencimiento). No pasar las pantallas a usted.
- Pendiente de Mateo/Tais: probar la camara en un Android y un iPhone en staging; cual de las 7
  sucursales no ficha. Importes y PDF fuera del repo.

### Treasury Arqueo de caja fuerte cargado en produccion 2026-10-16

- Cajas fuertes = planilla de tesoreria al 15/10: ARMADI 16.074.171,00 y MAPOGO -12.675.174,00
  (incluye el prestamo de 12 M de ARMADI a Vivre). Se validaron 96 cajas hasta los cortes del arqueo,
  se pago en efectivo el pollo (CRASH POLLO, 18 deudas hasta el 14/10), se cargaron los sueldos del
  14/10 (16 egresos, PERSONAL, 25% en TERM/CENT/EB1/EB2), se pasaron al 15/10 los 18 pagos de Vivre
  cargados con fecha 13/09 y se cargo el ajuste por arqueo (AJUSTE_NEGATIVO 36.691.702,40 y
  7.872.625,70, fecha 15/10). Sin cambios de codigo. Detalle en la bitacora de US-3.20 (estado al 16/10).

### Treasury Regularizacion REG2-2026-09-23 en produccion (US-3.20) 2026-10-15

- Pedido de Mateo: todo pagado hasta el 23/09. `regularizar_deudas` modo general con las cuatro
  inclusiones (`--incluir-posibles-pagos`, `-posibles-duplicadas`, `-posibles-pagos-en-efectivo`,
  `-sin-sucursal`) y `--atar-con-sobrante`, lote `REG2-2026-09-23`: 215 facturas atadas a su debito
  (29.101.196,70) y 265 pagadas en efectivo (33.264.666,80), 0 errores, resimulacion en 0.
- Quedan abiertas hasta el 23/09 solo 13 de impuestos y 3 de sindicato (44.442.863,01). Caja fuerte
  MAPOGO queda en -4.792.548,30 (falta arqueo o prestamo ARMADI -> MAPOGO). Sobrante de debitos que
  deja de contar como gasto: 10.145.120,20. Detalle en la bitacora de US-3.20 (estado al 15/10).
- Sin cambios de codigo.

### Treasury Libro de efectivo: pagos de factura con la sucursal de la factura 2026-10-15

- Caso real: tesoreria pago en efectivo facturas de verduras y en Efectivo central todos
  los pagos salian "sin sucursal imputada"; como no se pueden editar, creia que tenia que
  anularlos para imputarlos.
- Causa: el EGRESO_PAGO que crea un pago en efectivo no guarda sucursal, rubro ni periodo
  (los tiene la factura). El libro solo miraba `sucursal_gasto` / `sucursal_origen`.
- FIX (solo pantalla, `central_cash_movements`): si el movimiento es el pago de una factura,
  muestra la sucursal y el rubro (via categoria) de la factura y su periodo ("05/2026 de la
  factura"). El movimiento NO cambia: saldo por sucursal de la boveda, filtros y lecturas
  quedan iguales. Limite conocido: al filtrar el libro por sucursal estos pagos siguen sin
  aparecer (el alcance por sucursal de la boveda es otra decision).
- Tests: `treasury/tests_libro_efectivo_alcance.py` (`PagoDeFacturaEnElLibroTests`). Suite
  1109 OK, sin migraciones.

### Treasury Reportes PDF (presupuesto aceptado 2026-10-13) — en main desde 2026-10-14

- Tesoreria > Reportes > Reportes PDF: situacion economica, situacion financiera y
  desglose de deudas en PDF (ReportLab, `reportlab==5.0.0`), por empresa (razon social =
  `Empresa.nombre`, CUIT = `Empresa.identificador_fiscal`), por sucursal, general o
  general + cada sucursal en un PDF. Presupuesto: 7 reportes, 3 hechos, 4 a cuenta.
- Capas: snapshot existente -> builder (`treasury/reportes/<reporte>.py`) ->
  `ReportDocument` -> `render_report_pdf`. Sin formulas nuevas de dinero. Lectura nueva:
  `build_open_payables_breakdown` (mismo alcance que pending_payables; concilia).
- Seguridad: permiso treasury read; empresas = activas ∩ sesion ∩ permitidas; alcance
  ajeno por URL -> 404. Los snapshots ignoran empresa_ids con sucursal: la pertenencia
  la valida `ReportFilterForm`.
- FIX incluido: egresos de boveda sin imputar acotados por empresa en la lectura
  economica (antes aparecian los de la otra empresa).
- Limite conocido: deuda sin sucursal suma en el general de todas las empresas.
- Bitacora completa: docs/bitacora-reportes-pdf.md.

### Treasury Regularizar deudas viejas y proveedor interno (US-3.20) 2026-10-13

- Pedido de Tais (2026-10-13): todas las facturas de proveedores de todas las sucursales,
  salvo ARCA/AFIP/impuestos y sueldos, estan pagadas hasta el 23/09/2026 inclusive y las
  quiere ver pagadas en Gerayse. OVEJA NEGRA ARMADI SRL (panaderia propia) nunca se paga
  pero cuenta como materia prima. Se hace por slices en la rama `feat/regularizar-deudas`.
- SLICE 1 (medios sin movimiento, lecturas):
  - `PagoTesoreria.MedioPago` suma REGULARIZACION ("Regularizacion sin movimiento", pagada
    fuera de Gerayse) e INTERNO ("Proveedor interno (sin pago)"); `EstadoBancario.NO_APLICA`.
    `PagoTesoreria.MEDIOS_SIN_MOVIMIENTO` y la property `mueve_fondos`.
  - Excepcion documentada a "todo pago mueve una disponibilidad": estos medios cancelan la
    deuda con un PagoTesoreria real (saldo derivado, sobrepago, token y anulacion de siempre)
    pero no llevan cuenta, movimiento ni fecha diferida, quedan NO_APLICA y NUNCA crean
    MovimientoBancario ni MovimientoCajaCentral. Lo garantizan `PagoTesoreria.clean`, una
    guarda al inicio de `register_payment` (antes del token), `MovimientoCajaCentral.clean`
    y `link_payment_to_bank_movement` (rechazo con mensaje propio). `register_payment`
    tambien rechaza estos medios sobre deudas con compromiso especial (si no, el compromiso
    quedaria EJECUTADO sin pagarse). No estan en ningun formulario de alta ni en
    `CLASE_POR_MEDIO_DE_PAGO`.
  - `Proveedor.es_interno` (default False). En el admin: list_display, list_filter y SOLO
    LECTURA (lo marca el comando, que deja informe y lote; tildarlo a mano haria que las
    facturas se den por pagadas sin rastro). Ninguna pantalla de la app lo edita.
  - Migracion `treasury/0037_medios_sin_movimiento_y_proveedor_interno` (AlterField de
    choices, sin SQL en Postgres, + AddField). ROLLBACK: anular antes, con el codigo nuevo,
    todos los pagos REGULARIZACION/INTERNO; con el codigo viejo esas filas no se pueden ni
    guardar (full_clean) y las deudas quedan congeladas.
  - REGLA PARA INFORMES: `PagoTesoreria.objects.con_movimiento_de_fondos()` /
    `.sin_movimiento_de_fondos()` son el punto unico. Todo informe nuevo que sume
    `PagoTesoreria.monto` como plata que salio parte de `con_movimiento_de_fondos()`.
  - Lecturas ajustadas: pagos recientes y contador "Pagos" del dashboard (solo con fondos);
    historial del proveedor ("Pagado historico" solo con fondos + "Cancelado sin
    movimiento"); detalle de la deuda ("Pagado" y "Cancelado sin movimiento" por separado,
    estado "Pagada (sin movimiento)" si no salio plata, via
    `build_payable_settlement_breakdown`); rotulo "Sin movimiento de fondos" en lugar de
    "Caja central"/"Efectivo central"; listado de Pagos: por defecto solo medios con fondos
    (las cancelaciones se ven eligiendo su medio en el filtro), subtitulo "Pagos y
    cancelaciones de deudas" y paginado de a 100 (Anterior/Siguiente conservando filtros,
    bloque opcional en `list_page.html`).
  - SIN CAMBIOS, con tests de regresion: saldo de banco, caja fuerte, disponibilidades,
    snapshot financiero (saldos y flujos) y resultado economico (`debt_period_total`,
    `treasury_expense_total`, `economic_result`); solo baja "De eso, falta pagar" y la deuda
    viva. El importador no toma estos medios como "efectivo ya cargado".
  - Archivos: `treasury/models.py`, `treasury/services.py`, `treasury/views.py`,
    `treasury/forms.py`, `treasury/admin.py`, `templates/treasury/list_page.html`,
    `templates/treasury/dashboard.html`, migracion 0037,
    `treasury/tests_pago_sin_movimiento.py` (nuevo, 44 tests).
  - Los slices siguientes (comando `regularizar_deudas`, alta automatica de INTERNO) estan
    mas abajo.
- CAMBIO 2026-10-13 (Tais): Maria ya cargo el banco de todos esos meses atando pagos a
  facturas; lo que no se pago por banco se pago en EFECTIVO desde la caja fuerte (por eso
  la boveda da de mas). El modo general del comando registra pagos EFECTIVO reales (con su
  EGRESO_PAGO), no REGULARIZACION. REGULARIZACION queda DEFINIDO en el modelo pero SIN USO;
  el reemplazo automatico de la regularizacion por el pago real (D3) quedo cancelado.
- SLICE 4 reducido (pago real sobre deuda cancelada sin movimiento):
  - `services._ensure_not_settled_without_funds`: un pago con fondos sobre una deuda PAGADA
    con algun pago REGISTRADO sin movimiento se rechaza con "La deuda ya esta cancelada sin
    movimiento de fondos (proveedor interno) y no admite un pago real. Si corresponde
    pagarla, anule primero esa cancelacion desde el detalle del pago." Corre en
    `register_payment` con la deuda bloqueada (cubre transferencia, cheque, ECHEQ,
    efectivo, pago por proveedor y deudas leidas antes de la cancelacion) y al inicio de
    `pay_debt_from_bank_movement` (antes decia "le quedan $ 0,00"). El reparto y el pago
    por proveedor siguen todo o nada. No hay reemplazo automatico: se anula a mano y se paga.
  - Filtro del listado de pagos: ofrece INTERNO; REGULARIZACION solo si existe alguno
    cargado (para no esconder nada). Ningun formulario de alta lo ofrece; un test barre las
    opciones fijas de todos los formularios de `treasury` y `cashops`.
  - Tests: 15 nuevos en `treasury/tests_pago_sin_movimiento.py` (59 en el modulo).
    `manage.py test treasury cashops core`: 733 OK (4 skipped); suite completa 783 OK.
- SLICE 2 (comando `regularizar_deudas`, logica en `treasury/regularizacion.py`):
  - Modo general (`--hasta`): registra PAGOS EN EFECTIVO reales con `register_payment`
    (medio EFECTIVO), cada uno con su EGRESO_PAGO en la boveda de la empresa de la deuda
    (sucursal, o la caja de origen si se pide `--incluir-sin-sucursal`). La caja fuerte baja a
    la realidad y el gasto no se duplica (lo cuenta la factura; EGRESO_PAGO no es gasto).
    fecha_pago = fecha de cada factura (o `--fecha-pago`). Referencia = lote (`--lote`, por
    defecto `REG-<hasta>`), token `uuid5(NS, "<lote>|<medio>|<deuda>")`, observaciones "Pago
    en efectivo segun tesoreria, regularizacion <lote> (corte <hasta>)". NUNCA usa
    REGULARIZACION (test).
  - Modo interno (`--proveedor-interno NOMBRE|id`): todas las abiertas del proveedor, sin
    corte, con INTERNO (sin plata) y fecha_pago = fecha de la factura; con `--apply` marca
    `Proveedor.es_interno` (`services.set_supplier_internal`, sin full_clean a proposito). El
    informe lista ademas los pagos con plata ya hechos al proveedor (AVISO_PAGO_REAL) y otros
    proveedores con OVEJA en la razon social (AVISO_OTRO_PROVEEDOR).
  - Excluidas por defecto, con motivo en el CSV: cargadas despues de `--cargadas-hasta` (hoy),
    proveedor interno u OVEJA NEGRA (modo general), compromiso especial, impuestos/tasas/
    juicios, sueldos y cargas sociales, tarjeta de credito (por razon social normalizada y por
    rubro de la categoria), `--excluir-proveedor`, sin sucursal (o sin boveda deducible), mes
    cerrado en tesoreria para esa empresa, POSIBLE_DUPLICADA (misma clave que el aviso de
    carga contra toda deuda no anulada, incluidas las pagadas; columna `gemelos`) y
    POSIBLE_PAGO_EN_GERAYSE (debito REGISTRADO del mismo proveedor y empresa con importe sin
    asignar entre emision-30 y emision+75 dias; columna `posibles_pagos`). Las dos ultimas se
    incluyen con `--incluir-posibles-duplicadas` / `--incluir-posibles-pagos`.
  - Aplicacion: deuda por deuda, una transaccion cada una, con la deuda bloqueada. Monto =
    importe - pagos REGISTRADO; si no coincide con saldo_pendiente, ERROR_SALDO_INCONSISTENTE.
    Con la deuda bloqueada se vuelve a mirar compromiso, proveedor interno, empresa de la boveda
    y mes cerrado. Token del lote ANULADO o de otra deuda: ERROR explicito (no se rehace solo;
    se usa otro `--lote`). YA_PROCESADA si el pago del lote sigue vivo o si la deuda ya tiene
    una cancelacion sin movimiento.
  - `--apply` EXIGE `--plan` (el informe de la simulacion revisado por tesoreria; desde las
    correcciones de la revision, tambien en el modo interno): aplica solo sus filas
    A_REGULARIZAR que hoy siguen igual (ver "Correcciones de la revision" mas abajo); lo demas
    queda FUERA_DEL_PLAN / DISTINTA_AL_PLAN / NO_DISPONIBLE / YA_PROCESADA. El plan acepta CSV
    guardado por Excel (`;` o `,`, UTF-8 o ANSI) y tiene que ser del mismo medio que la corrida.
  - Consola: resumen por accion, caja fuerte por empresa (saldo hoy, efectivo a registrar y
    saldo que quedaria; despues de aplicar, el saldo real) para comparar con el arqueo, aviso
    por empresa y mes con debitos sin pago atado y EGRESO_ADMIN del mes, y los 30 proveedores
    con mas importe.
  - `--revertir LOTE [--motivo] [--desmarcar-interno]`: anula con `annul_payment` los pagos
    del lote que creo el comando (referencia + token; uno cargado a mano con la misma
    referencia no se toca). El EGRESO_PAGO se anula y el efectivo vuelve a la boveda. No
    revierte pagos cuyo egreso cae en un mes cerrado. Tambien simula salvo `--apply`.
  - Uso: simular en staging con copia de prod, Tais revisa el CSV, aplicar con `--plan`. Correr
    primero el modo interno (Oveja Negra). Antes de un rollback de la 0037, `--revertir` del
    lote interno con `--desmarcar-interno` y el codigo nuevo (ver slice 3).
  - Tests: `treasury/tests_regularizar_deudas.py` (60). `manage.py test treasury cashops core`:
    793 OK (4 skipped).
- SLICE 3 (alta automatica de INTERNO, atomicidad y anulaciones de caja):
  - Una factura de un proveedor `es_interno` nace saldada: `register_payable` y
    `cashops.register_box_expense_debt` llaman a `services._saldar_si_proveedor_interno`, que la
    cancela con INTERNO por el saldo derivado (importe - pagos REGISTRADO), fecha_pago = fecha de
    la factura, observaciones "Proveedor interno: se da por pagada sin mover fondos (alta
    automatica).", sin referencia. Misma transaccion que el alta: si el saldado falla, la deuda
    no queda creada. No salda si la deuda tiene compromiso especial. En la caja corre con la
    cajera como actor: usa `_register_payment`, el cuerpo de `register_payment` SIN
    `_require_actor` (idem `_annul_payment`). Ninguna vista, formulario ni url las nombra (test
    que barre los fuentes). El reenvio del mismo formulario (token repetido) no vuelve a saldar.
  - Token del saldado automatico: `token_interno_automatico(deuda, n)` = uuid5 de un namespace
    PROPIO (distinto del del comando, no pueden chocar) con `"<deuda>|<n>"`, n = cantidad de
    INTERNO de la deuda (vivos y anulados) contada con la deuda bloqueada. Si el token ya
    existe, error (nunca se devuelve un pago viejo como si fuera el nuevo).
  - `register_payable`, `update_payable` y `annul_payable` son atomicos y bloquean la deuda.
    La cancelacion INTERNO no bloquea editar ni anular: se valida todo (incluido el full_clean
    de los datos nuevos), se anula ("Edicion de deuda de proveedor interno" / "Anulacion de la
    deuda: <motivo>") y, al editar, se vuelve a saldar si el proveedor (el mismo o el nuevo) es
    interno. Cualquier otro pago (plata o REGULARIZACION) sigue bloqueando. Nuevo: no se edita
    ni se anula de nuevo una deuda ANULADA (antes editarla por URL la revivia).
  - `annul_box` bloquea las deudas de la caja (`select_for_update(of=("self",))`, orden por pk)
    y `annul_box_originated_debt` ya lo hacia; los dos anulan la cancelacion INTERNO antes de
    `_apply_debt_annulment`. Con un pago con plata siguen bloqueando.
  - Pantallas: el detalle de la deuda ofrece Editar y Anular (no los botones de pago) cuando sus
    unicos pagos vivos son INTERNO (`services.payable_blocked_by_payments`); las paginas de
    editar y anular lo explican. La linea de tiempo y el mensaje de alta de la caja dicen
    "Proveedor interno: se da por pagada sin mover fondos" en lugar de "tesoreria paga despues".
    El detalle del proveedor muestra "Proveedor interno".
  - Lo que NO hace: marcar al proveedor no salda sus deudas abiertas viejas (eso es el modo
    interno del comando, o editarlas). Anular a mano la cancelacion desde el detalle del pago deja
    la deuda abierta y no se vuelve a saldar sola (es el camino para pagarla de verdad; el
    mensaje del slice 4 "anule primero esa cancelacion" sigue siendo correcto).
  - `--revertir LOTE --desmarcar-interno` anula ademas las cancelaciones automaticas vivas de
    los proveedores del lote (accion A_REVERTIR_AUTOMATICA, se reconocen por el token); las de
    otros lotes no se tocan. Un pago con la referencia del lote que no creo el comando
    (NO_ES_DEL_LOTE) ya no lleva a desmarcar a su proveedor. Es el paso previo a un rollback de
    la 0037 (despues, si quedara algun INTERNO vivo, se ve en Pagos filtrando por ese medio).
  - Orden operativo: correr el modo interno con `--apply` y despues volver a simularlo: lo que se
    cargo entre el plan y la marca queda abierto y aparece ahi. Frente al importador de
    planillas: solo ve deudas abiertas, asi que cualquier importacion de banco o efectivo de esos
    meses va ANTES del comando; una fila importada despues sobre una factura ya saldada entra como
    gasto suelto (doble conteo).
  - Numeros del ensayo en staging: pendientes (todavia no se corrio).
  - Tests: `treasury/tests_proveedor_interno.py` (36) y `cashops/tests_proveedor_interno.py` (10 +
    2 solo Postgres). `manage.py test treasury cashops core`: 841 OK (6 skipped); suite completa
    891 OK (6 skipped); makemigrations --check sin cambios (no se tocaron modelos).
  - Pendiente: verificacion visual en el navegador (detalle de deuda interna, editar/anular, caja)
    sobre una base con la 0037 aplicada; los tests de bloqueo en Postgres solo corren alla.
- CORRECCIONES DE LA REVISION (comando `regularizar_deudas`, sin cambios de modelo):
  - El plan revisado ata lo que tesoreria vio, no solo el saldo. El informe suma las columnas
    `posibles_pagos_efectivo`, `empresa_id` y `proveedor_id` (al final). `leer_plan` exige
    `importe_total`, `sucursal`, `fecha_pago`, `empresa_id` y `proveedor_id` (un plan viejo, sin
    ellas, se rechaza: hay que volver a simular) y devuelve `{deuda_id: FilaDelPlan}`.
    `restringir_a_plan` deja DISTINTA_AL_PLAN, con el detalle de que cambio, si cambio el saldo,
    el importe, el proveedor, la empresa (de que boveda sale el efectivo), la sucursal o la fecha
    de pago (otra fecha de factura, o se simulo con un `--fecha-pago` y se aplica con otro). Con la
    deuda bloqueada, `_aplicar_fila` compara contra lo del plan revisado (proveedor, empresa,
    sucursal y fecha), no contra lo recalculado en la misma corrida.
  - POSIBLE_PAGO_EN_EFECTIVO (excluida por defecto, se incluye con
    `--incluir-posibles-pagos-en-efectivo`, que deja un aviso en la fila): un EGRESO_ADMIN
    REGISTRADO en la boveda de la empresa de la deuda, de la misma sucursal (o sin sucursal), por
    el saldo o algo mas (hasta 1% o $ 100), entre emision-5 y emision+60 dias. Cada egreso se
    asigna a una sola factura (la mas vieja primero; el de importe y fecha mas parecidos) y va a
    la columna `posibles_pagos_efectivo`. Caso real: la planilla PP de Oveja Negra y las filas sin
    proveedor reconocido entraron como EGRESO_ADMIN; la revision cruzo la simulacion de staging
    con el efectivo cargado en prod el 07/10 y encontro 5 deudas por $ 286.650 (PARE CARRITO y
    GUILLO MANTENIMIENTO). Lo correcto ahi es anular el EGRESO_ADMIN y registrar el pago, no
    sumar otro.
  - Modo interno mas seguro: `--apply` exige `--plan`; no acepta `--hasta`, `--fecha-pago`,
    `--cargadas-hasta`, `--sucursal`, `--excluir-proveedor` ni `--incluir-*` salvo
    `--incluir-posibles-duplicadas` (lo filtrado quedaria abierto para siempre con el proveedor ya
    marcado); si la razon social no dice OVEJA NEGRA pide `--confirmar "<razon social>"`. Marca al
    proveedor solo si esta corrida o una anterior del mismo lote le cancelo al menos una deuda y
    ninguna dio error; si no, lo dice y no marca. Despues imprime cuantas deudas del proveedor
    siguen abiertas (duplicadas, fuera del plan, errores), que no se cancelan solas.
  - Re-corrida con el mismo plan (corte de conexion, corridas por sucursal): una aprobada que ya
    pago ESTE lote sale YA_PROCESADA "Ya pagada por este lote: pago #N" (y cuenta para marcar al
    proveedor interno); NO_DISPONIBLE dice si se pago por otro camino, se anulo o sigue abierta
    pero quedo fuera del filtro. Con `--apply`, las filas registradas pasan a APLICADA (el informe
    aplicado ya no sirve como plan: no tiene A_REGULARIZAR).
  - Mes cerrado: se excluye tambien un pago fechado ANTES de un mes cerrado de esa empresa (o de
    un cierre legacy global), no solo en el mismo mes: Disponibilidades arranca del ultimo cierre
    y ese pago no llegaria nunca a los meses siguientes. El motivo sugiere `--fecha-pago` en un
    mes abierto posterior al ultimo cierre. Igual al aplicar y en `--revertir`. Hoy no hay meses
    cerrados en produccion.
  - `_register_payment`: el concepto del EGRESO_PAGO se recorta a 160 (igual que el debito del
    pago bancario); antes una razon social y un concepto largos dejaban el pago en efectivo en
    ERROR, tambien desde la pantalla.
  - Consola: las empresas cuya caja fuerte quedaria negativa salen en rojo con la consecuencia
    (con la boveda negativa no se puede revertir la validacion de ninguna caja de esa empresa).
    Decidir con Tais, antes del apply en prod, si se registra el prestamo ARMADI -> MAPOGO (egreso
    en una boveda y aporte en la otra) para que ninguna quede negativa.
  - Caja (`cashops`): la linea de tiempo dice "Proveedor interno: se da por pagada sin mover
    fondos" solo si la deuda esta PAGADA y todos sus pagos vivos son INTERNO; una deuda abierta o
    pagada con plata del proveedor interno sigue diciendo "tesoreria paga despues".
  - Tests: 28 nuevos en `treasury/tests_regularizar_deudas.py` (88) y 1 en
    `cashops/tests_proveedor_interno.py`. Suite completa 920 OK (6 skipped); makemigrations
    --check sin cambios.
  - Impacto operativo: los CSV simulados antes de esta correccion no sirven como plan (faltan
    columnas): volver a simular. El modo interno ya no se corre por sucursal (el script de
    staging `aplicar_paralelo.sh` lo hacia): una sola corrida, con plan.
- SLICE 2b (atadura al banco, 2026-10-13): el ensayo en staging (copia de prod del 13/10)
  dejo 661 facturas ($103,7 M) como POSIBLE_PAGO_EN_GERAYSE: debitos REGISTRADO del mismo
  proveedor y empresa sin asignar, cargados sueltos (junio sin imputar, julio como gasto con
  rubro, agosto como gasto porque la factura se cargo despues de la importacion). Se pagaron
  por banco: efectivo sacaria de la boveda plata que no salio, y dejarlas cuenta el gasto dos
  veces (factura + debito imputado).
  - Por defecto el modo general ATA esas facturas a su debito (`--sin-atar-banco` = antes).
    Candidatas: A_REGULARIZAR o POSIBLE_PAGO (mismas exclusiones; duplicadas y mes cerrado
    no). Debitos: REGISTRADO, mismo proveedor y empresa (cuenta, sucursal de la cuenta o
    sucursal imputada; sin empresa conocida no se atan), clase transferencia/cheque/ECHEQ/otro
    egreso, sin asignar > 0. Con sucursal imputada solo pagan facturas de esa sucursal.
    Ventana emision-30..emision+75. Asignacion determinista por (proveedor, empresa), cada
    fase sobre todos los debitos: 1) importe exacto (la factura mas vieja), 2) hasta 6
    facturas consecutivas por fecha que sumen exacto, 3) por antiguedad solo facturas que
    entran enteras. Nunca parcial; el sobrante queda sin asignar.
  - Accion A_ATAR_BANCO, columnas nuevas `debito_id` e `importe_debito` (monto total del
    debito); medio TRANSFERENCIA (CHEQUE/ECHEQ si el debito lo es), fecha_pago = fecha del
    debito, referencia `<lote> #<deuda>`, token `uuid5(NS, "<lote>|ATAR|<deuda>|<debito>")`,
    observaciones "Atado al debito #N del dd/mm/aaaa por la regularizacion <lote> (corte ..)".
    Las POSIBLE_PAGO que no se atan siguen excluidas; el resto va a efectivo como antes.
  - Aplicacion: primero ataduras, despues efectivo. Con `--plan` se atan EXACTAMENTE sus filas
    A_ATAR_BANCO (al debito del CSV, aunque hoy el plan elija otro), una transaccion por
    debito, con debito y deuda bloqueados: mismo saldo, mismas exclusiones, mismo proveedor/
    empresa/sucursal original, ventana y sin asignar suficiente; si no, ERROR y se saltea. Lo
    aprobado en efectivo que hoy tiene debito para atar queda FUERA_DEL_PLAN.
  - Servicio: `pay_debt_from_bank_movement` suma `medio_pago`, `token_alta` y
    `observacion_bancaria` (opcionales, sin cambio para pantallas e importador). Efecto
    economico verificado con test: al atar, el debito pasa a origen PAGO_TESORERIA y sale de
    `treasury_expense_total` (la factura ya lo cuenta); banco y saldo bancario sin cambios.
  - Debitos de gasto (revision adversarial del 2026-10-13): el debito pasa ENTERO a
    PAGO_TESORERIA (`link_payment_to_bank_movement`), asi que un debito MANUAL o
    EGRESO_TESORERIA, imputado como gasto o pendiente de imputar, sale entero de la lectura
    economica. Con sobrante, el gasto bajaba mas que lo atado (debito 1000 + factura 600:
    gasto 1000 -> 600, y el sobrante tampoco quedaba en pendientes de imputar ni se podia
    volver a imputar); con una factura de categoria sin rubro, el gasto desaparecia. Regla: a
    un debito de gasto solo se le atan facturas con rubro y que lo consumen ENTERO (exacta,
    combinacion o antiguedad que llega a cero), todas o ninguna en una transaccion (se
    verifica en el plan, en `--plan` y bajo lock al aplicar). Si no, sus facturas quedan
    POSIBLE_PAGO_EN_GERAYSE con el aviso (sobrante o "categoria sin rubro") y la consola los
    resume. `--atar-con-sobrante` acepta el sobrante (como la pantalla); la factura sin rubro
    no se ata ni con la opcion. Un debito ya atado a otras facturas (PAGO_TESORERIA) no cuenta
    como gasto: se le atan facturas con sobrante o sin rubro sin cambiar la lectura. No se
    toco el servicio. Test: el gasto total no baja mas que lo atado.
  - En `observacion_bancaria` del pago queda la imputacion previa del debito (origen, clase,
    proveedor, categoria, rubro, sucursal, periodo, pagos previos). `--revertir LOTE` anula
    tambien las ataduras (una transaccion por debito) y, si el debito tiene los mismos pagos
    que antes del lote, le devuelve esa imputacion con
    `services.restore_bank_movement_imputation` (excepcion documentada a full_clean solo para
    volver a dejar vacios rubro/sucursal/periodo de un historico sin imputar). Si tiene pagos
    nuevos, se desata igual y se avisa.
  - Consola: tabla por empresa y mes del pago con atado al banco, efectivo, caja fuerte al
    cierre del mes hoy y proyectada (resta el efectivo acumulado); sobrante de debitos atados;
    debitos de gasto que no se atan por sobrante y facturas sin rubro que no se atan.
  - Tests: `treasury/tests_regularizar_atar_banco.py` (43). `manage.py test treasury cashops
    core`: 836 OK (4 skipped). Sin migraciones.
- INTEGRACION de la atadura (slice 2b) con el slice 3 y las correcciones de la revision
  (rama `feat/regularizar-atar`, cherry-pick sobre `feat/regularizar-deudas`):
  - Orden del modo general: 1) clasificar (exclusiones), 2) atar al banco (candidatas
    A_REGULARIZAR y POSIBLE_PAGO_EN_GERAYSE), 3) mes cerrado posterior, 4) las
    POSIBLE_PAGO_EN_GERAYSE que no se ataron (con `--incluir-posibles-pagos` van a efectivo),
    5) POSIBLE_PAGO_EN_EFECTIVO. Solo compiten por los EGRESO_ADMIN de la boveda las facturas
    que quedan para efectivo (A_REGULARIZAR a esa altura): una atada no toca la caja fuerte y
    deja el egreso libre para otra; tampoco lo toma una excluida o para revisar. Antes (A sola)
    competian todas las deudas abiertas y la mas vieja se quedaba el egreso aunque no fuera a
    efectivo, y la que si iba salia pagada otra vez.
  - Mes cerrado: el del mes del pago excluye siempre (efectivo y atadura, como en 2b). Un mes
    cerrado solo POSTERIOR excluye el efectivo (regla de la revision) pero no la atadura, que no
    mueve fondos: la factura con posible debito se intenta atar y, si no se ata, queda
    EXCLUIDA_MES_CERRADO. Con `--plan`, una A_ATAR_BANCO del CSV se ata aunque hoy la factura
    salga EXCLUIDA_MES_CERRADO solo por un cierre posterior. Al aplicar, el chequeo de cierre
    (`_hay_cierre_desde`) es solo del efectivo.
  - Plan CSV: columnas de los dos lados (`debito_id`, `importe_debito` despues de `fecha_pago`;
    `posibles_pagos_efectivo` despues de `posibles_pagos`; `empresa_id`, `proveedor_id` al
    final). `leer_plan` (FilaDelPlan, columnas obligatorias de la revision) lee las
    A_REGULARIZAR y `leer_ataduras` las A_ATAR_BANCO. Efectivo: DISTINTA_AL_PLAN si cambio
    saldo, importe, proveedor, sucursal, empresa o fecha de pago; ataduras: verificaciones de
    2b (saldo en el plan; debito, proveedor, empresa, sucursal, ventana y sin asignar bajo lock).
  - Con `--apply` el efectivo registrado pasa a APLICADA; una atadura registrada sigue
    A_ATAR_BANCO, con `pago_id` y "atado al debito #N" en el resultado. Re-corrida con el mismo
    plan: una atadura que ya hizo el lote sale YA_PROCESADA "Ya pagada por este lote: pago #N
    atado al debito #M" (token de la atadura). `por_mes()` cuenta el efectivo APLICADA despues
    de aplicar.
  - Modo interno: nunca ata (`atar_banco` queda en False) y conserva las reglas de la revision
    (plan obligatorio, sin filtros, `--confirmar`); el comando rechaza `--sin-atar-banco` y
    `--atar-con-sobrante` con `--proveedor-interno`. Reversion: anula efectivo e INTERNO del
    lote, desata y restaura la imputacion de los debitos (2b) y, con `--desmarcar-interno`,
    anula las cancelaciones automaticas (slice 3). El cierre posterior de la revision bloquea
    revertir efectivo; las ataduras se revierten como en 2b.
  - `services._register_payment` recibe y guarda `observacion_bancaria` (la atadura pasa por
    `register_payment`, que desde el slice 3 delega en `_register_payment`).
  - Tests: 10 nuevos en `treasury/tests_regularizar_atar_banco.py` (53). Un test de 2b se
    ajusto a la regla APLICADA (la factura que va a efectivo queda APLICADA, no A_REGULARIZAR).
    Suite completa 973 OK (6 skipped); `manage.py test treasury cashops core`: 923 OK (6
    skipped); makemigrations --check sin cambios.

### Treasury Importacion de planillas de banco y efectivo central 2026-09-30

- Pedido: pasar a Gerayse lo que Tais llevaba en dos planillas de Google: banco ARMADI de
  agosto (MOVIMIENTOS, pestana `MOV AGO 26`: una fila por transferencia con reparto por
  sucursal en columnas EC1/EC2/EB/EB2/PP/H) y egresos en efectivo de tesoreria jul-sep (una
  solapa por sucursal). Decision explicita del usuario de importar (EP-03/EP-04 lo excluian).
- HALLAZGO QUE MANDA: los cajeros cargan las facturas como deuda. 97,7% de las transferencias
  a proveedores de agosto tienen deuda abierta del mismo proveedor y sucursal, y parte del
  efectivo ya esta en Gerayse como EGRESO_PAGO (Tais pago deudas en efectivo el 30-31/07).
  Importar como gasto duplicaba el resultado y dejaba deudas abiertas.
- `treasury/importacion_planillas.py` (nuevo): lee los CSV exportados, PLANIFICA sin escribir
  (informe por fila) y APLICA por los servicios de siempre. Reglas: e-cheq excluido (se
  registra al debitarse); reparto que no suma el total -> REVISAR; una porcion por sucursal
  paga deudas del proveedor (una factura exacta si hay, si no las mas recientes anteriores
  al pago) con `create_bank_movement` + `pay_debts_from_bank_movement` (un debito por
  sucursal, como hace Tais) o `register_cash_payment`; lo no cubierto entra como egreso con
  rubro/sucursal/periodo (mes del pago). Efectivo: antes de pagar descuenta lo que Gerayse ya
  registro en efectivo a ese proveedor/sucursal (mismo mes, anterior o siguiente). Sin reparto
  en banco se reparte por las deudas; si no hay, REVISAR. `token_alta` = uuid5 de la fila
  (identidad sin numero de linea) -> correr dos veces no duplica.
- Mapeos en el modulo: columna->sucursal (EC1=TERM-01, EC2=CENT-02, EB=EB1-03, EB2=EB2-04,
  PP=PP-OV-06, H=YH-05, VIVRE=VIV-01), rubro de planilla->rubro Gerayse, alias de proveedor
  y proveedor inferido del concepto en efectivo (VERDURA->PARE CARRITO, POLLO->CRASH POLLO,
  CAFE->CAFE KENYA, CARNE->BRUNETTI, sueldos VIVRE->MAPOGO SRL SUELDOS).
- Comando `importar_planillas_tesoreria --banco X.csv --cuenta 1 --efectivo-dir DIR
  --usuario U --informe plan.csv [--apply]`. Datos reales fuera del repo (`C:\tmp\gerayse-import`).
- Hallazgo de datos en prod: la `CuentaBancaria` 1 (ARMADI) tiene `empresa` NULL (el backfill
  de US-4.9 no la resolvio). El importador toma la empresa de las sucursales del reparto;
  conviene completarla en prod editando la cuenta.
- Ensayo en el environment `staging` de Railway (copia de prod del 2026-09-30, 17 hs):
  569 operaciones, 0 errores. Banco ARMADI ago: 314 debitos $46,22M (29,42M pagan 379
  deudas, 16,80M gasto sin deuda); 7 e-cheq excluidos ($9,39M); 7 filas a revisar ($9,77M:
  aportes 6,8M, anticipo IVA, intereses, Castillo, Inbox 05/08, vidrio heladeria sin rubro,
  Cosalta 29/08 que no cuadra). Efectivo: 368 pagos de deuda $34,34M, 135 egresos $127,21M,
  $47,54M ya estaban en Gerayse, 7 filas a revisar $13,04M (Manjon, Pablo Levin, compra USD).
  Boveda 313,73M -> 152,18M. Deuda abierta 394,34M -> 330,58M. Re-simular da todo YA_IMPORTADA.
- El ensayo destapo dos defectos, corregidos: (1) operaciones de una fila aplicadas de a una
  -> fila a medias que no se reintentaba; ahora la fila (o porcion de sucursal) es atomica;
  (2) al reintentar, los pagos del propio importador se tomaban como "ya cargado"; ahora se
  excluye lo firmado con `PREFIJO_OBSERVACIONES`. OJO: Django toma un error de conexion en la
  validacion de UniqueConstraint condicional como violacion ("Ya existe una deuda...").
- Desde afuera de Railway cada consulta tarda ~0,2 s: el comando secuencial va a ~30 s por
  operacion. Para prod conviene correrlo DENTRO de Railway (latencia interna).
- Tests: `treasury/tests_importacion_planillas.py` (16). Sin migraciones.
- 2026-10-02 VERSION FINAL (archivos finales de Tais: extracto Macro de agosto convertido de
  PDF, desglose de transferencias y libro de efectivo jul-sep con columna RUBRO):
  - El banco se carga desde el EXTRACTO (`treasury/extracto_macro.py`): 4.232 lineas, la
    cadena de saldos se verifica (si no cierra, frena). Cada debito se cruza con el desglose
    por importe y fecha (-3/+10 dias): exacto, varias porciones en una transferencia (Cosalta
    EB+PP), una fila que el banco partio en varias lineas (Edesa), y aproximado <= max($1, 0,1%)
    donde manda el banco. Asi Gerayse queda linea por linea igual al banco.
  - Convenciones de Tais copiadas de jun/jul/sep: cobros PAGO PCT sumados por dia como
    "Acreditacion" (ACREDITACION, VENTAS EN SUCURSAL); liquidaciones Payway sumadas por dia;
    Tef Datanet y otros creditos por linea (OTRO_INGRESO).
  - Cargos sin desglose se reparten con claves de Tais que vienen en la misma planilla:
    impuestos/TISSH (EC1 32, YO 7, EC2 22, EB 39) para DBCR, IVA percepcion, comisiones,
    mantenimiento de cuenta, tasa municipal y contracargos Payway; 931 (EC1 27, YO 4, EC2 25,
    EB 34, EB2 10) para "DB PAGO REMUNERACIONES" (proveedor SUELDOS, PERSONAL; pagados hasta el
    15 = mes anterior). ARMADI no cargaba DBCR desde julio: con varias sucursales no tenia a
    cual imputarlos. Las claves son SUPUESTO a confirmar con Tais.
  - Cheques (causal 85 "CHEQUE P/CAMARA" y 2837 canje) se excluyen: los carga Maria.
  - Hallazgos: el desglose incluye pagos hechos en EFECTIVO (Gasnor, Edesa YO) que tambien
    estan en el libro de efectivo; con el extracto como base no se duplican. "ECHEQ MICBEL"
    del desglose en el banco es una transferencia (va a revisar). Errores de tipeo en el
    desglose (Salta 224.086,15 vs banco 244.086,15; Inbox).
  - Efectivo: columnas PROVEEDOR/RUBRO a veces invertidas (se detecta); solapa PP Oveja Negra
    sin proveedor -> egreso con su rubro o VARIOS ("S/E"), pedido de Tais.
  - Lectura de .xlsx sin dependencias (`treasury/lectura_xlsx.py`); helpers en
    `treasury/importacion_texto.py`. Tests nuevos en `treasury/tests_importacion_extracto.py`.
- 2026-10-06 RESPUESTAS DE TAIS (sobre el ensayo en staging):
  - Una sola clave para TODOS los impuestos (931, IVA, tasas municipales, etc.): EC1 27,
    YO 4, EC2 25, EB1 34, EB2 10. Reemplaza la 32/7/22/39: `--reparto-impuestos` pasa a ser
    igual a `--reparto-sueldos`. Los debitos "AFIP" / "IMP. AFIP" que no estan en el desglose
    ahora se reparten con esa clave (regla nueva en `CARGOS_SIN_DESGLOSE`; antes REVISAR).
  - Rubros que faltaban en el desglose (Arreglo fiambrera, Pagar vidrio heladeria) =
    MANTENIMIENTO: se corrigen en una copia del desglose (datos fuera del repo).
  - OVEJA NEGRA ARMADI SRL es la panaderia propia: las cafeterias le "compran" para medir
    rentabilidad, pero ese pago no existe. Sus deudas (378 abiertas) deben quedar pagadas
    SIN mover caja ni banco y seguir contando como materia prima. No hay mecanismo para eso
    hoy (pagar en efectivo baja la boveda, anular saca el gasto): pendiente de definir.
  - Jun/jul: Maria cargaba solo los movimientos del banco (la imputacion factura por factura
    se desarrollo en septiembre), asi que esos pagos no estan atados a las facturas: facturas
    abiertas de mas y, en julio, gasto contado dos veces. Tais pide atarlos automaticamente.
    Pendiente de definir alcance. Maria va a cargar los e-cheq y septiembre.
  - Visa y embargos fuera del desglose: misma clave de impuestos (reglas nuevas, rubros
    "TARJETA DE CRÉDITO" y "EMBARGO", supuesto a confirmar). La luz de Ariel (socio) que
    tesoreria anota en la solapa EC1 como "EDESA ARIEL" va siempre a Yo Helados, rubro
    ARIEL VARIOS, y nunca paga facturas.
  - Con las respuestas, el cruce del extracto deja 12 debitos sin explicar ($1,0 M) de los
    32 ($12,35 M) del ensayo; ninguna fila del desglose queda sin banco salvo las pagadas en
    efectivo (Gasnor, luz de Ariel), que entran por la planilla de efectivo.
- 2026-10-07 PRODUCCION: Tais respondio todo (los ultimos 5 debitos tambien) y dio el OK.
  Ensayo final en staging sobre copia de prod del dia: identico. Carga en prod 21:15-21:37
  con aviso de mantenimiento (core/mantenimiento.py, variables MANTENIMIENTO_DESDE/HASTA):
  1.163 operaciones, 0 errores. Banco ARMADI ago = extracto (creditos 91.353.396,63; debitos
  85.447.063,67 + cheques 8.651.006,77 que carga Maria); 0 debitos sin imputar; 414 pagos por
  transferencia ($30,56 M) y 557 en efectivo ($68,17 M); resimulacion 0 operaciones.
  Pendientes: Oveja Negra como proveedor interno, atar pagos de jun/jul a facturas, arqueo de
  la caja fuerte (da de mas: los sueldos de septiembre en efectivo no estan cargados) y dos
  INGRESO_CAJA con anio 0026 en prod (ids 1194 y 1412).

### Core Aviso de vencimiento del servicio (cartel al administrador) 2026-09-03

- Pedido: el alojamiento vence el 9 de cada mes; mostrarle al administrador de Gerayse un
  aviso formal todos los meses cuando falten 7 dias, en rojo cuando falten 3, para apurar
  indirectamente el pago. Primera version usaba una fecha puntual por variable de entorno;
  Mateo la descarto: es recurrente y no quiere tener que configurar nada.
- Regla (core/service_notice.py): `proximo_vencimiento(hoy)` = el 9 de este mes si no paso
  (hoy inclusive), si no el del mes siguiente (clamp al ultimo dia si el mes es mas corto).
  dias > 7 -> nada; 7..4 -> warning; 3..0 -> danger. Pasado el 9 NO se dice "vencio": no
  sabemos si regularizaron, asi que desaparece hasta el 2 del mes siguiente.
- Alcance: presentacion pura (sin modelo, sin migracion, sin dinero). Sin configuracion:
  `SERVICE_NOTICE_DUE_DAY` (default 9) existe solo para apagarlo (0) o correr el dia.
- Quien lo ve: solo `User.is_admin_role` (propiedad nueva: superusuario o rol
  ADMIN/ADMINISTRADOR, la misma regla que ya usaba `_legacy_permission_values`). Cajeros y
  tesoreria no lo ven, para no alarmar a quien no decide el pago. PENDIENTE antes de
  prenderlo: verificar en produccion que rol tiene la admin y si Tais cumple la regla.
- Copy (decision de Mateo): aviso administrativo formal, trato de usted, sin nombres propios.
  "... vence el 9 de septiembre de 2026. Quedan 6 dias. Para evitar la interrupcion del
  sistema, regularice el saldo del mes antes de esa fecha." Habla del "servicio de
  alojamiento", NUNCA de "la base de datos" (hay test). La fecha larga se arma a mano
  porque la traduccion de Django capitaliza los meses.
- Ubicacion: partial `templates/partials/service_notice.html` (estilos con tokens adentro
  del partial porque las shells operativas no cargan gerayse.css), incluido en las tres
  shells (base, cashops, treasury) arriba de los mensajes.
- Tests: la fecha de hoy se fija con `mock.patch("core.service_notice.timezone.localdate")`;
  el cartel es date-dependent y en dev/CI aparece solo del 2 al 9 para superusuarios.
- Files: `config/settings.py`, `core/service_notice.py` (nuevo), `core/context_processors.py`,
  `users/models.py` (propiedad), `templates/partials/service_notice.html` (nuevo),
  `templates/base.html`, `templates/cashops/layout.html`, `templates/treasury/layout.html`,
  `core/tests_service_notice.py` (nuevo, 19 tests), `PRODUCCION.md`. Sin migraciones.
- Interruptor desde /admin/ (2026-10-02): `core.ConfiguracionSistema` (singleton pk=1,
  `aviso_vencimiento_activo`, default True), editable solo por superusuario; el listado
  redirige a la fila unica y no se puede borrar ni agregar otra. `service_notice_for` lo
  consulta solo dentro de la ventana (fuera de ella 0 queries) y leyendo sin crear la fila
  (`aviso_vencimiento_habilitado`): crearla en el primer request rompia un test de
  conteo de queries de treasury. `SERVICE_NOTICE_DUE_DAY=0` sigue mandando sobre el
  interruptor. Migracion `core/0001` (tabla nueva vacia, sin impacto en datos).
  8 tests nuevos; suite completa 700 OK (4 skips).
- Hallazgo 2026-10-02: en produccion `SERVICE_NOTICE_DUE_DAY=0` (el aviso estaba apagado
  por entorno). Pendiente: ponerlo en 9 o borrarlo; el cambio por CLI fue bloqueado por
  el clasificador de permisos y lo debe hacer Mateo.

### EP-04 US-4.11 Corregir tipo de pago de un egreso ya pagado 2026-08-13

- Pedido de la usuaria de tesoreria: "cuando voy a pagar la deuda y pongo pagado con
  transferencia, no la puedo editar; puse tipo financiero egreso por transferencia y era
  egreso por cheque". El boton Editar del detalle del movimiento desaparece apenas queda
  vinculado a un pago (`_bank_movement_can_be_manually_changed`) y la unica salida era
  anular los pagos y rehacer la carga.
- DECISION DE DOMINIO: el `medio_pago` del `PagoTesoreria` es la fuente de verdad y la
  `clase` del `MovimientoBancario` se deriva de el. Se extrajo la tabla a
  `services.CLASE_POR_MEDIO_DE_PAGO`, que ahora usan `_infer_bank_movement_class` (alta y
  vinculacion) y la correccion nueva, para que no puedan desincronizarse.
- Servicio nuevo `correct_bank_payment_method(bank_movement, medio_pago, referencia, actor)`:
  toca SOLO tipificacion (clase del movimiento + `medio_pago` de todos sus pagos vigentes +
  referencia del instrumento). Monto, fecha, cuenta, deudas pagadas, saldos y vinculos
  quedan intactos, asi que ninguna lectura financiera/economica se mueve. Toma
  `select_for_update` del movimiento igual que la vinculacion. Reglas: cheque/ECHEQ exigen
  referencia y un unico beneficiario (una transferencia repartida entre proveedores
  distintos NO se puede tipificar como cheque); volver a transferencia limpia
  `fecha_diferida`; la referencia se sufija por linea (`CH-1001 (1/3)`) por la unicidad
  (cuenta, medio, referencia); si la persona no cambia la referencia, cada pago conserva la
  propia; el cambio de clase se anota en `observaciones` ademas de `actualizado_por`.
- FIX DE INVARIANTE (habilitante, y bug por si mismo): en `PagoTesoreria.clean()` las
  guardas "deuda anulada" y "deuda ya cancelada" aplicaban a CUALQUIER guardado, no solo al
  alta. Como el caso normal es que el pago deje la deuda PAGADA, todo pago total quedaba
  congelado: no se podia corregir nada ni terminar de vincularlo. Ahora aplican solo con
  `self._state.adding`; el control de sobrepago (que ya excluia el propio pago) se mantiene
  siempre. Efecto colateral querido: "Vincular a pago" ya funciona sobre deudas canceladas
  (la limitacion documentada en `tests_bank_impact`). Una deuda con pagos vigentes no se
  puede anular (`annul_payable`), asi que la rama ANULADA no puede darse en un update.
- FIX APARTE (bug vivo en produccion): `treasury/urls.py` declaraba `pagos/<int:pk>/` y
  `views.pagos_detail` espera `payment_id` -> TypeError 500 en TODO detalle de pago desde
  que existe el archivo (y ahi redirigen el alta de pago y la anulacion). Ahora la URL usa
  `<int:payment_id>`; hay test de regresion.
- UI: accion "Corregir tipo de pago" en el detalle del movimiento (cuando es un debito
  vigente con pagos vinculados) y en el detalle del pago (cuando tiene movimiento). Vista
  `bank_movements_correct_method` scopeada por empresa activa (URL directa a otra empresa =>
  404) y registrada en `TREASURY_WRITE_VIEW_NAMES`. Sin template nuevo: usa `_render_form`.
- Files touched: `treasury/models.py`, `treasury/services.py`, `treasury/forms.py`,
  `treasury/views.py`, `treasury/urls.py`, `treasury/tests_correccion_tipo_de_pago.py`
  (nuevo, 16 tests), `docs/epics/EP-04-bancos-y-conciliacion.md`, `docs/epics/README.md`,
  `context.md`. Sin migraciones (solo cambia logica de `clean()`).
- FIX EXTRA en la misma entrega (bug preexistente de US-4.10, encontrado al implementar
  esto): `pay_debts_from_bank_movement` copiaba `bank_movement.referencia` tal cual a cada
  pago. Como `PagoTesoreria` tiene unicidad por (cuenta, medio, referencia), repartir una
  transferencia CON referencia entre 2+ facturas chocaba la constraint en el segundo pago y,
  al ser todo o nada, no repartia nada: el reparto solo funcionaba con transferencias sin
  referencia. Ahora la referencia se sufija por linea con `_referencia_de_linea`, numerando
  desde los pagos que la transferencia ya tenia (asi "asignar el resto" mas tarde no repite
  indice). `pay_debt_from_bank_movement` acepta `referencia=None` (usa la del movimiento) o
  la ya sufijada que le pasa el reparto. `_referencia_de_linea` quedo como helper unico y lo
  usa tambien `register_supplier_payment_batch`, que tenia la formula inline duplicada; el
  recorte a 80 pasa a hacerse sobre la base y no sobre el resultado, para que una referencia
  al limite no pierda el sufijo y vuelva a chocar. 3 tests nuevos en `tests_pago_desde_banco`
  (los 2 de regresion verificados: fallan sin el fix).
- Validacion: `py -3.14 manage.py test` => 602 tests OK (4 skips); `makemigrations --check
  --dry-run` => sin drift; `compileall cashops treasury users core` => OK.
- Gap conocido que sigue abierto: no hay edicion de un pago sin movimiento bancario
  vinculado (efectivo, o transferencia cuya deuda no tenia imputacion completa y no genero
  debito). Para esos la unica salida sigue siendo anular y recargar.

### EP-04/EP-10 Runtime Slices 2026-07-08 (US-4.9, US-10.13, US-10.14)

- Usuario pidio avanzar con las US/epicas pendientes. Se implemento el trio de tesoreria
  ya diagnosticado (plan P1-6 Slice A y B + consolidado):
- `US-4.9` (EP-04, cerrada): `CuentaBancaria.empresa` FK a `cashops.Empresa` (PROTECT,
  nullable por legacy). `clean()` deriva empresa desde la sucursal si falta, la exige solo
  en altas nuevas (`_state.adding`) y rechaza sucursal de otra empresa. Migraciones:
  `treasury/0022` (AddField) y `0023` (backfill: sucursal.empresa; si no hay sucursal,
  empresa unanime de los `sucursal_gasto` de sus movimientos; ambiguo queda NULL para
  completar por UI). Scoping centralizado en `bank_account_empresa_scope_query(empresa_ids,
  prefix=...)` (services.py) con escape legacy para cuentas sin empresa: se usa en
  listados de cuentas/saldos iniciales/movimientos/lotes/acreditaciones, snapshots y
  acceso directo por URL (update/toggle devuelven 404 fuera de contexto). `BankAccountForm`
  exige empresa y scopea empresa/sucursal por contexto activo. NOTA: los selectores de
  cuenta en forms de pagos/lotes/acreditaciones siguen sin scopear (comportamiento previo,
  anotado en la epica como mejora incremental).
- `US-10.13` (EP-10): `MovimientoBancario.clean()` exige rubro/sucursal/periodo para TODO
  debito `REGISTRADO` sin importar origen; `estado=ANULADO` queda exento (anular historicos
  incompletos sigue funcionando). Se elimino la regla vieja "rubro o categoria por clase"
  (subsumida; una categoria legacy sola ya no alcanza). `periodo_pago` se normaliza a dia 1
  en `clean()`. `create/update_bank_movement` ganaron `periodo_pago`; `BankMovementForm`
  ahora incluye periodo. `link_payment_to_bank_movement` hereda sucursal/periodo de la
  deuda pagada cuando faltan y valida con `full_clean` (antes hacia `save()` directo sin
  validar). Nuevo servicio `complete_bank_movement_imputation` + vista/URL
  `bancos/<pk>/imputar/` (en `TREASURY_WRITE_VIEW_NAMES`) que completa imputacion de
  cualquier origen, incluidos debitos vinculados a pagos que la edicion manual bloquea.
  Listado de banco: filtro `imputacion` (pendientes/imputados), resumen "Egresos pendientes
  de imputacion" y marca "PENDIENTE DE IMPUTAR" por fila; detalle muestra Periodo y boton
  "Completar imputación". DECISION ECONOMICA: `_pending_bank_treasury_expenses` ahora
  incluye origen MANUAL (antes solo EGRESO_TESORERIA), asi los 73 debitos historicos de
  prod aparecen en "Gasto sin imputar" hasta completarse; PAGO_TESORERIA sigue fuera del
  gasto tesoreria economico (esa plata ya entro como deuda, evitar doble conteo).
- `US-10.14` (EP-10): `build_financial_period_snapshot` devuelve `debt_vs_bank_difference`
  (= `total_bank_balance` - `pending_total`, misma base US-4.8/US-10.6, sin caja fuerte ni
  acreditacion pendiente) y `debt_vs_bank_covered`; tarjeta "Banco menos deuda pendiente"
  en el dashboard con fecha de corte y leyenda cubre/no cubre. SUPUESTO documentado en la
  epica: "deuda pendiente del periodo" = deuda viva total a la fecha de corte (mismo numero
  que la tarjeta "Deuda pendiente"), no deuda del mes de referencia; y sigue abierta la
  ambiguedad deuda-vs-acreditacion-pendiente anotada el 2026-07-08 para confirmar con
  el cliente.
- Files touched: `treasury/models.py`, `treasury/services.py`, `treasury/forms.py`,
  `treasury/views.py`, `treasury/urls.py`, `treasury/admin.py`,
  `treasury/management/commands/reporte_sin_sucursal.py` (cuentas sin empresa ahora se
  reportan por `empresa__isnull`), `templates/treasury/dashboard.html`,
  `treasury/migrations/0022-0023`, `treasury/tests.py` (21 tests nuevos en
  `EP04BankAccountEmpresaTests`, `EP10BankDebitImputationTests`,
  `EP10DebtVsBankCoverageTests`; fixtures de debitos actualizados con imputacion completa;
  tests de historicos pasados a `objects.create` para simular filas pre-regla),
  `docs/epics/EP-04...md`, `docs/epics/EP-10...md`, `docs/epics/README.md`, `context.md`.
- Validacion: suite completa `py -3.14 manage.py test` con `PYTHONPATH=.venv\Lib\site-packages`
  => 283 tests OK (1 skip); `makemigrations --check --dry-run` => sin drift;
  `compileall cashops treasury users core` => OK. En esta maquina `py -3.13` no existe;
  usar `py -3.14` (el `.venv\Scripts\python.exe` sigue roto, solo sirve su `site-packages`).
- Deploy note: al deployar corren `0022`+`0023`; en prod las 2 cuentas sin sucursal quedan
  con empresa si sus egresos imputados son unanimes; si alguna queda "Sin empresa asignada"
  en el listado de cuentas, se completa editandola (el form ya exige empresa).
- Review adversarial post-implementacion (workflow multi-agente) confirmo defectos que se
  corrigieron en la misma sesion:
  - `clase=RETIRO` quedo EXENTO de la imputacion obligatoria y EXCLUIDO de gasto tesoreria
    mapeado/pendiente: un retiro banco->caja fuerte mueve fondos, no es gasto; contarlo
    duplicaba contra los `EGRESO_ADMIN` de caja fuerte. `reporte_sin_sucursal` sigue
    listando retiros sin sucursal como incompletos (diagnostico read-only, no bloquea);
    ajustarlo queda como detalle menor pendiente.
  - "Gasto sin imputar" economico ahora tambien scopea por empresa DUENA DE LA CUENTA
    (los pendientes tienen sucursal NULL y el escape isnull los filtraba a TODAS las
    empresas); el resumen del listado de banco y la alerta economica vuelven a coincidir.
  - La vista/form de imputacion quedaron scopeados: URL directa a movimiento de cuenta de
    otra empresa -> 404; el selector de sucursal se limita a la empresa de la cuenta (o al
    contexto activo si la cuenta es legacy sin empresa); el servicio rechaza cruce
    cuenta-empresa vs sucursal-empresa. Cuenta inactiva -> mensaje claro en vez de error
    de campo inexistente. OJO: detail/update/link de movimientos siguen sin scoping por
    empresa (gap PRE-EXISTENTE, no se toco en este slice; anotar si se quiere cerrar).
  - Tarjeta "Banco menos deuda pendiente" gateada a la vista consolidada (en vista por
    sucursal el banco excluye cuentas de empresa sin sucursal y el numero enganaba).
  - `pending_total` (deuda pendiente del snapshot financiero) bajo contexto de empresa
    ahora INCLUYE deudas sin sucursal (antes las omitia y sobreestimaba cobertura); con
    contexto vacio devuelve 0. Esto tambien afecta la tarjeta "Deuda pendiente".
  - `link_payment_to_bank_movement` ya no pisa un rubro cargado con el rubro NULL de una
    categoria legacy; el error de vinculacion se muestra legible (join de messages, no
    dict crudo).
  - `periodo_pago` se oculta/limpia en el form de movimiento bancario cuando tipo=CREDITO
    (mismo mecanismo JS que sucursal, generalizado en `form_card.html`).
  - Resumen "Egresos pendientes de imputacion" del listado se calcula ANTES de los
    filtros del usuario (backlog real del contexto, no del filtro).
  - Copy unificado sin acentos en el flujo de imputacion ("Completar imputacion").
  - Riesgo residual documentado (sin fix automatico posible): un debito manual que en
    realidad pago una `CuentaPorPagar` y se "completa" por el worklist en vez de
    vincularse duplica el gasto economico (deuda + gasto banco). Mitigacion: el form de
    imputacion advierte explicitamente usar "Vincular a pago" en ese caso.
- Validacion final post-fixes: suite completa 287 tests OK (1 skip), `makemigrations
  --check` sin drift, `compileall` OK. Los agentes del review dejaron 4 archivos
  `treasury/test_*_tmp.py` sueltos que fueron eliminados (no eran del repo).

### Backlog Intake 2026-07-08

- Usuario pidio traducir 4 pedidos funcionales a epicas/US tecnicas para avanzar, y ademas
  dejar un plan/workflow separado de presupuesto para otro grupo de pedidos, explicito como
  "no implementar sin mi OK".
- Grupo 1 (agregado a backlog activo, para avanzar):
  - "las acreditaciones van todas juntas, por empresa no por sucursal" -> gap real es que
    `CuentaBancaria` no tiene campo `empresa` (solo `sucursal` opcional); la lectura financiera
    ya consolida acreditaciones sin repartir por sucursal desde `EP-10` `US-10.11`. Agregado
    `EP-04` `US-4.9`.
  - "agregar periodo en movimiento bancario" -> el campo `periodo_pago` ya existe en
    `MovimientoBancario`; lo que falta es exigirlo (con rubro y sucursal) en todo egreso
    bancario, no solo en `origen=EGRESO_TESORERIA`. Cubierto junto con el siguiente punto.
  - "todo lo que sea banco, obligatorio los 3 parametros" -> mismo gap: hoy `rubro_operativo`,
    `sucursal_gasto` y `periodo_pago` solo son obligatorios para `origen=EGRESO_TESORERIA`
    (ver `treasury/models.py` `MovimientoBancario.clean()`); coincide con el plan P1-6 Slice B
    ya anotado el 2026-07-03. Agregado `EP-10` `US-10.13`.
  - "en el consolidado, diferencia entre pendiente y banco" -> interpretado como deuda
    pendiente (`CuentaPorPagar`) vs disponibilidad real en banco, distinto de la acreditacion
    pendiente que ya cubre `US-10.5`. Queda anotada la ambiguedad para confirmar con el
    cliente. Agregado `EP-10` `US-10.14`.
  - Backlog files actualizados: `docs/epics/EP-04-bancos-y-conciliacion.md` (US-4.9),
    `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md` (US-10.13, US-10.14),
    `docs/epics/README.md` (EP-04 y EP-10 reabiertas).
- Grupo 2 (propuesta para presupuestar, NO aprobada, NO implementar sin OK):
  - usuarios cajero por sucursal con egreso de caja cargado como deuda; validacion de efectivo
    para que un ingreso cargado por un cajero no cuente hasta ser validado por un usuario con
    permiso especifico; permisos mas finos (por accion, no solo lectura/escritura); deudas
    impactando situacion economica al cargarse y financiera al pagarse.
  - Diagnostico: caja por sucursal ya existe (`EP-08`); rol "cajero" acotado y permiso por
    accion NO existen (hoy los permisos son por modulo completo, `EP-09` `US-9.11` sigue
    pendiente); estado "pendiente de validar" para efectivo NO existe; egreso de caja generando
    `CuentaPorPagar` automatica NO existe; la regla de deuda en economica (al cargarse) vs
    financiera (al pagarse) YA esta implementada hoy (`build_economic_period_snapshot` usa
    `importe_total` de deuda no anulada; `build_financial_period_snapshot` solo refleja pagos
    reales), pendiente solo blindarla con tests explicitos.
  - Nuevo documento: `docs/epics/PROPUESTA-EP-13-cajeros-y-validacion-efectivo.md`, con slices,
    orden sugerido, riesgos y preguntas abiertas para cotizar. Referenciado en
    `docs/epics/README.md` bajo una seccion separada de "Propuestas para presupuestar", fuera
    del orden de implementacion activo.
- Validacion: solo se tocaron archivos markdown de backlog y este archivo; no se corrio
  la suite porque no hubo cambio de codigo ni de esquema.

### Hardening de produccion 2026-07-03 (slices seguros, sin migraciones)

- Auditoria general del sistema pedida por el usuario; se acordo aplicar mejoras sin
  tocar datos ni esquema (esta en produccion). Ninguna de estas slices agrega migraciones.
- Slice 1 (suite verde): `cashops/tests_commands.py` fallaba con `NOT NULL constraint failed`
  porque el INSERT raw de `_create_legacy_expense_without_category` no seteaba columnas que
  se volvieron NOT NULL (`actualizado_en`, `estado`, `motivo_anulacion`). Se completaron. Fix
  solo de test, sin impacto en producto.
- Slice 2 (boton "Reiniciar datos"): antes solo lo protegia una nota manual en `PRODUCCION.md`.
  Ahora esta gateado por setting `ENABLE_DANGER_RESET` (default = `DEBUG`). La vista
  `cashops.reset_operational_data` responde 404 si esta apagado; el boton no se renderiza
  (menu Config, Empresas, Disponibilidades) via `enable_danger_reset` en el context processor.
  Archivos: `config/settings.py`, `core/context_processors.py`, `cashops/views.py`,
  `treasury/views.py`, `templates/cashops/layout.html`, `PRODUCCION.md`, tests en cashops/treasury.
- Slice 3 (higiene): se quitaron del tracking `runserver.err.log`/`runserver.out.log` (eran de
  otra maquina, ruta `C:\code\gerayse1.0`) y se agrego `*.log` al `.gitignore`.
- Slice 4 (defaults seguros): confirmado en Railway que prod setea `DEBUG=False` y
  `DJANGO_SECRET_KEY` real. En `config/settings.py`: `DEBUG` ahora default `False`; si
  `DEBUG=False` con la SECRET_KEY insegura por default, se levanta `ImproperlyConfigured`
  (fail-hard). La guarda exime `runserver` y `test` (RUNNING_DEV_SERVER / RUNNING_TESTS) para
  que dev local y CI anden sin `.env`. Solo muerde al servir por WSGI/gunicorn con key insegura.
  Se agrego `.env` local minimo (gitignoreado, solo `DEBUG=True`, sin DATABASE_URL -> SQLite)
  para mantener el flujo de dev previo. Verificado: prod key-real arranca (reset off), prod
  key-insegura falla; env vars de Railway pisan al `.env`.
- Slice 5 (CI): nuevo `.github/workflows/ci.yml` que en push/PR a main corre check,
  makemigrations --check, compileall y la suite completa (Python 3.13, SQLite, DEBUG=True).
- Estado suite: 257 tests OK (1 skip), makemigrations sin drift, cero migraciones agregadas.
- OBSERVACION de seguridad: la contraseña del superusuario `admin` vive solo en la variable
  `DJANGO_SUPERUSER_PASSWORD` de Railway. Nunca escribirla en el repo (es publico).
- Diagnostico P1-6 corrido en prod (`reporte_sin_sucursal`): deudas, compromisos y egresos
  admin de caja central sin sucursal = 0 (lo sensible esta limpio). Unicos NULL relevantes:
  2 cuentas bancarias sin sucursal y 73 debitos bancarios sin `sucursal_gasto`.
- Reglas de dominio CONFIRMADAS por cliente 2026-07-03 (ver detalle en skill de tesoreria,
  `references/gerayse-tesoreria-scope.md` seccion 10):
  - `MAPOGO SRL` = 1 sola sucursal (`Vivre`); su cuenta de banco es de esa empresa.
  - `ARMADI SRL` = varias sucursales, TODAS sincronizadas a UNA sola cuenta -> la cuenta es a
    nivel EMPRESA, no de una sucursal. => la cuenta bancaria debe poder pertenecer a una empresa.
  - No hay cuentas compartidas entre empresas; solo 2 bancos.
  - TODO gasto bancario (impuestos, comisiones, transferencias) se imputa POR SUCURSAL; no
    existe gasto bancario "comun" por diseno. Un DEBITO sin `sucursal_gasto` es un hueco de carga.
  - Efecto de un egreso sin `sucursal_gasto`: cae en "Gasto sin imputar" de Situacion economica
    y NO suma al gasto economico por rubro/sucursal hasta tener rubro+sucursal+periodo; si afecta
    saldo bancario/disponibilidad.
- Plan P1-6 (pendiente de OK del usuario):
  - Slice A (fix fuga cross-company, migracion compatible): agregar `empresa` a `CuentaBancaria`,
    backfill cuenta#2->MAPOGO / cuenta#1->ARMADI, scopear cuentas y movimientos por empresa.
  - Slice B (calidad de imputacion, sin migracion de datos): exigir `sucursal_gasto` en alta de
    debitos/egresos bancarios + vista/worklist para que la usuaria complete los 73 existentes.

## Product Snapshot

- Django monolith for operational cash management and treasury.
- Main apps:
  - `cashops`: operational boxes, shifts, movements, closings, alerts
  - `treasury`: suppliers, payables, payments, account-control records, central cash, disponibilidad reports
  - `users`: custom user + role
  - `core`: entry/dashboard shell
- Current usage assumption for treasury:
  - internal control first
  - no real bank integration required for the current demo
  - account/bank concepts are being used as internal registry structures
  - bank reconciliation is manual-assisted by the system and must not be automated unless the user explicitly requests that later

## Important Domain Notes

- Standing rule reaffirmed 2026-06-04: companies are isolated by default.
  - Every company-scoped view, form, service, dashboard and report must respect the selected company context.
  - The selected context can include one or more companies through `empresa_ids`.
  - Branches belong to one company; branch filters, selectable branches, boxes, accounts, debts, payments, bank movements and totals must not cross into unselected companies.
  - Any new work touching `empresa` or `sucursal` must check list visibility, form querysets, direct URL access, service validation and tests for cross-company leakage.
- `CuentaPorPagar` is the source of debt state.
- Payments must be registered through domain services, not by direct model save.
- Partial and full payment status is derived from registered non-annulled payments.
- Cash payments (`PagoTesoreria.MedioPago.EFECTIVO`) should route through central cash, not a bank account.
- Demo focus should stay on:
  - suppliers
  - payables
  - payments
  - central cash
  - arqueos
  - monthly/internal availability visibility

## Repo Conventions For Agents

- Read this file before deep exploration.
- Update this file whenever you discover:
  - architectural constraints
  - critical bugs
  - temporary workarounds
  - useful commands
- Keep notes actionable and compact.

## Engineering Rules

- Repo-level engineering guidance now lives in `docs/engineering-guidelines.md`.
- Architecture expectation:
  - models own invariants
  - services own money/debt/closing/payment workflows and shared formulas
  - forms validate input and adapt to services
  - views stay thin
  - templates do not hold business rules
- Compatibility expectation:
  - harden legacy data in steps: compatible schema, backfill, then required constraint
- Testing expectation:
  - changes touching money, debt, permissions, migrations, dashboards or operational controls require proportional tests

## Current Session

### Cashops Semaphore Compact UI 2026-07-01

- User requested the `Semaforo operativo` cards take less vertical screen space.
- Behavior changed: the operational semaphore now uses dashboard-only compact classes for its item wrapper and metric cells, reducing padding, gaps and metric height while preserving the same rubro, spent amount, consumed percentage, limit and status labels.
- Scope: UI/layout only; no changes to cashops services, views, models, permissions, alert rules or dashboard formulas.
- Files touched: `templates/cashops/dashboard.html`, `templates/cashops/layout.html`, `context.md`.
- Evidence: `py -3.14 manage.py test cashops.tests.CashopsViewTests.test_dashboard_shows_operational_semaphore_and_active_alert -v 2` with `PYTHONPATH=.venv\Lib\site-packages` => OK; `py -3.14 -m compileall cashops` => OK; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected. A first focused test command used an outdated test name and was rerun with the correct test name.

### Treasury Dashboard Visual Alignment 2026-07-01

- User reported the lower treasury dashboard cards looked overlapped, asymmetric and visually rough.
- Behavior changed: the three lower two-column dashboard rows now use a dashboard-only `dashboard-pair` class so paired cards stretch to the same row height, reducing uneven gaps without moving data, formulas, filters or actions.
- Scope: UI/layout only; no changes to treasury services, views, models, permissions or financial calculations.
- Files touched: `templates/treasury/dashboard.html`, `templates/treasury/layout.html`, `context.md`.
- Evidence: `py -3.14 manage.py test treasury.tests.TreasuryViewTests.test_dashboard_supports_period_and_branch_financial_view -v 2` with `PYTHONPATH=.venv\Lib\site-packages` => OK; `py -3.14 -m compileall treasury` => OK; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected.

### Users Minimal Create Flow 2026-07-01

- User requested that creating an operational user should only ask for username, first name, last name and a temporary password, then return to the user list with a temporary bottom-right success message.
- Behavior changed: `user_create` now uses a minimal create-only form, sets the temporary password, marks `must_change_password=True`, redirects to `users:user_list`, and shows `usuario creado correctamente` through Django messages.
- Compatibility: full user editing, role assignment, fixed-user branch assignment, company access and active state remain available through edit/detail flows; fields were hidden from creation only, not removed from the model.
- Files touched: `users/forms.py`, `users/views.py`, `templates/cashops/layout.html`, `users/tests.py`, `context.md`.
- Evidence: `py -3.14 manage.py test users.tests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` => 40 OK; `py -3.14 -m compileall users` => OK; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected.

### Dashboard/Economic Totals Investigation 2026-06-27

- User reported mismatches in dashboard and economic readings:
  - `Caja fuerte general` shows about 66M ARS difference.
  - `Situacion economica` `Ventas base` should exclude panificacion billing and include only the intended period base.
  - `Resultado economico` should subtract caja expenses, treasury expenses and period debt from base sales.
  - Central cash book should show period income/expense totals to identify the branch/source where a movement is missing.
  - Some mistaken duplicated caja entries cannot yet be removed cleanly from the user's flow.
- Findings:
  - `build_economic_period_snapshot()` counted all active income channel codes, including channels marked `excluir_de_totales` such as `PANIFICACION`.
  - Treasury financial/economic snapshots did not filter out `MovimientoCaja.estado=ANULADO` or `Caja.estado=ANULADA`, while cashops period reports already did.
  - Anulling a closed box annulled its operational movements but did not reverse the `MovimientoCajaCentral` created by `close_box()`, leaving central cash inflated by deleted/duplicated boxes.
- Behavior changed:
  - Economic `Ventas base` now excludes income channels configured with `excluir_de_totales` and ignores annulled movements/boxes.
  - Financial cash period totals and digital sales now ignore annulled movements/boxes.
  - Whole-box annulment now creates an audited central-cash reversal movement for the closing transfer instead of deleting the original central-cash record.
- User-facing impact: panification billing and annulled duplicate cajas stop inflating dashboard/economic totals; deleting a closed duplicated caja also corrects `Caja fuerte general`.
- Files touched: `treasury/services.py`, `treasury/tests.py`, `cashops/services.py`, `cashops/tests.py`, `context.md`.
- Validation:
  - `py -3.13 manage.py test treasury.tests.TreasuryServiceTests.test_economic_period_snapshot_excludes_panificacion_and_annulled_cash_movements treasury.tests.TreasuryServiceTests.test_financial_period_snapshot_excludes_annulled_cash_movements cashops.tests.CashopsViewTests.test_annul_closed_box_reverses_central_cash_closure_movement -v 2` with `PYTHONPATH=.venv\Lib\site-packages`: 3 OK.
  - `py -3.13 manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages`: 75 OK.
  - `py -3.13 manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages`: 89 OK.
  - `py -3.13 -m compileall cashops treasury` with `PYTHONPATH=.venv\Lib\site-packages`: OK.
  - `py -3.13 manage.py makemigrations --check --dry-run` with `PYTHONPATH=.venv\Lib\site-packages`: no changes detected.
  - `py -3.14` was unavailable in this environment; used installed Python 3.13.
- Client-verification note:
  - To validate panification exclusion, client must check that internal sales were loaded with income channel `PANIFICACION` or another channel marked `excluir_de_totales`; exclusion is by channel, not by rubro name alone.
  - To validate treasury expenses in economic view, client must load them from `Registrar egreso` with `Rubro`, `Sucursal correspondiente`, and `Periodo que se esta pagando`; manual central-cash adjustments without those fields affect financial cash but do not enter economic expenses.
  - Focused recheck 2026-06-27: panification/excluded income, treasury expense persistence, and dashboard economic/financial tests passed; one initial test command used a wrong test name and was rerun with the correct dashboard test.
- Client-closeout fixes 2026-06-28:
  - Branch financial `Banco debitos` now follows `MovimientoBancario.sucursal_gasto` for debits, with account branch only as a legacy fallback when no expense branch exists. This covers expenses paid from Terminal/global bank but assigned to Heladeria or another branch.
  - Branch dashboard hides `Banco creditos` and `Banco neto`; those remain consolidated-only because card/bank accreditations are common money without branch assignment. Branch view still shows bank debits imputable to that branch.
  - Economic snapshot already uses `sucursal_gasto`/`periodo_pago` for treasury cash/bank expenses; added regression coverage for central cash paid from one branch but economically assigned to another.
  - Central cash book now has an opt-in `Imputacion` filter for pending or complete admin expenses, so administration can list expenses missing branch/rubro/period. `INGRESO_CAJA` rows without `periodo_pago` show the period derived from the cash date instead of `sin periodo`.
  - Files touched: `treasury/services.py`, `treasury/forms.py`, `treasury/views.py`, `templates/treasury/dashboard.html`, `treasury/tests.py`, `context.md`.
  - Evidence: focused 4-test regression OK; `py -3.13 manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` => 78 OK; `py -3.13 manage.py makemigrations --check --dry-run` => no changes detected; `py -3.13 -m compileall treasury cashops` => OK; `git diff --check` => only CRLF working-copy warnings.

### Bank Movement Corrections And User Settings 2026-06-19

- User reported wrong bank movements and requested visible `Editar` and `Eliminar` buttons with confirmation.
- Decision in progress: treat bank movement "delete" as audited annulment, not physical delete, so balances stop counting the movement but the trace remains.
- Linked/generated bank movements need extra care: do not silently edit/delete records whose source is payment/accreditation without preserving accounting trace.
- User also requested UTF-8 Spanish labels with correct accents, personal user settings, password change with old password and double confirmation, and pointer cursor on clickable buttons.
- Implemented direction:
  - manual registered bank movements can be edited after confirmation; balances/reporting read the persisted corrected values.
  - manual registered bank movements can be "eliminated" only by audited annulment (`estado=ANULADO`, reason, user, timestamp); financial snapshots and lists exclude them.
  - bank movements linked to treasury payments or card accreditations are blocked from direct bank edit/delete.
  - users now have `Mi cuenta` from the username chip to edit own basic data and change password with current password plus double confirmation.
  - visible Spanish copy and clickable cursor styles are being normalized in active UI templates.
- Files touched for this slice:
  - `treasury/models.py`, `treasury/services.py`, `treasury/forms.py`, `treasury/views.py`, `treasury/urls.py`, `treasury/admin.py`
  - `templates/treasury/confirm_action.html`, treasury list/detail/form/layout/dashboard/accreditation/reconciliation templates
  - `users/forms.py`, `users/views.py`, `users/urls.py`, `users/models.py`, user account/password/templates/tests
  - shared cursor/layout CSS in `static/css/gerayse.css`, `templates/cashops/layout.html`, plus selected visible copy in cashops templates
  - migrations `treasury/0019_bank_movement_annulment.py`, `treasury/0020_alter_movimientobancario_clase_and_more.py`, `users/0009_utf8_spanish_user_labels.py`
- Validation:
  - focused new bank/user tests passed: 10 tests OK
  - `py -3.14 manage.py test treasury.tests users.tests -v 1` with `PYTHONPATH=.venv\Lib\site-packages`: 115 tests OK, 1 skipped
  - `py -3.14 -m compileall treasury users`: OK
  - `py -3.14 manage.py makemigrations --check --dry-run`: no changes detected
  - search for common broken Spanish strings found only benign partial matches (`seleccionados`) and old historical migrations.

### EP-04 Runtime Slice 2026-06-19

- User asked to work on permissions and bank movements.
- Implemented `EP-04` `US-4.8` saldo inicial bancario por cuenta.
- Decision: initial bank balance must be an audited starting point for account balances, not a real bank movement, accreditation or transfer.
- Permission decision: reuse existing treasury module permissions; read can view initial balances and write is required to create/correct them.
- Behavior:
  - new `SaldoInicialCuentaBancaria` stores one audited starting balance per account/reference date
  - correcting the same account/date updates the record and stores previous value, correction user/date and motive
  - bank availability reads `initial balance + real bank movements from the reference date through the cutoff date`
  - initial balances are shown from the bank account list and the treasury dashboard but are not `MovimientoBancario`
- Files touched:
  - `treasury/models.py`, `treasury/forms.py`, `treasury/services.py`, `treasury/views.py`, `treasury/urls.py`, `treasury/admin.py`
  - `templates/treasury/dashboard.html`
  - `treasury/migrations/0018_saldo_inicial_cuenta_bancaria.py`
  - `treasury/tests.py`
  - `docs/epics/EP-04-bancos-y-conciliacion.md`, `docs/epics/README.md`, `context.md`
- Validation:
  - focused initial-balance service/view tests passed: 6 tests OK
  - `py -3.14 manage.py test treasury.tests treasury.tests_ep05 -v 1` with `PYTHONPATH=.venv\Lib\site-packages` passed: 80 tests OK, 1 skipped
  - `py -3.14 -m compileall treasury` with `PYTHONPATH=.venv\Lib\site-packages` passed
  - `py -3.14 manage.py makemigrations --check --dry-run` still reports only the pre-existing `treasury\migrations\0019_alter_movimientocajacentral_tipo.py` drift

### Backlog Intake 2026-06-12

- New user feedback:
  - user wants to see the composition of sales from the system whenever a total sale is shown, instead of inferring it from isolated records
  - user also wants a complete tracking view of loaded cajas: by sucursal, one or many sucursales, operational date, status, and point where the load was left unfinished so they can continue it
  - closed cajas must remain visible in listings, not only active/open ones
- Scope decision:
  - keep this intake in `EP-08` because both requests are operational caja traceability, not treasury financial reading and not economic rubro composition
  - explicit assumption: `composicion de la venta` here means drilldown of operational sales/totals shown in caja views or listings; economic rubro composition is already covered by `EP-11` `US-11.10`
- Backlog files updated:
  - `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`: added `US-8.16`, `US-8.17` and `US-8.18`, and strengthened epic scope/rules/closure for caja follow-up, sales composition drilldown and caja activity history
  - `docs/epics/README.md`: expanded `EP-08` pending scope to `US-8.14` through `US-8.18`
- Validation:
  - reviewed numbering and epic fit; application tests not run because this intake only changed backlog markdown and project memory

### EP-08 Runtime Slice 2026-06-12

- Continued after backlog intake to implement the caja follow-up slice.
- Implemented:
  - new `Seguimiento de cajas` view with filters by one or many sucursales, operational date range and estado, showing open and closed cajas in the active company context
  - each caja row now shows responsible user, last activity, loaded sales total, cash balance and quick actions to retake, inspect composition or review history
  - new caja detail view with sales/income breakdown, full movement list and auditable activity timeline from opening to closing or latest activity
  - dashboard now links to tracking and to the detailed caja view; selected caja shows `Ventas cargadas` with direct drilldown to composition
  - movement labels in caja templates now render meaningful names for seeded channels and operational movement types
- Scope decision:
  - `US-8.16`, `US-8.17` and `US-8.18` are implemented
  - `US-8.15` stays pending because the current tracking view lists real loaded cajas but does not yet surface explicit expected-missing cajas by turno/sucursal
- Files touched:
  - `cashops/services.py`, `cashops/views.py`, `cashops/urls.py`, `cashops/tests.py`
  - `templates/cashops/dashboard.html`, `templates/cashops/layout.html`, `templates/cashops/partials/movement_list.html`
  - `templates/cashops/box_tracking.html`, `templates/cashops/box_detail.html`
  - `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`, `docs/epics/README.md`, `context.md`
- Validation:
  - `py -3.14 manage.py test cashops.tests.CashopsViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` passed: 44 tests OK
  - `py -3.14 manage.py test cashops.tests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` passed: 90 tests OK
  - `py -3.14 -m compileall cashops` with `PYTHONPATH=.venv\Lib\site-packages` passed
  - `git diff --check` returned only CRLF working-copy warnings

### EP-10 Runtime Slice 2026-06-08

- User asked to keep advancing pending stories.
- Selected next implementable slice: `EP-10` `US-10.11` + `US-10.12`.
- Goal: financial dashboard should treat card/bank accreditations as consolidated common money while branch views include central-cash expenses imputable to that branch.
- Scope guardrail: do not derive debt from bank/accreditation records; do not duplicate central-cash expenses as operational cash movements.
- Implemented:
  - `build_financial_period_snapshot()` now calculates digital sales/accreditations as consolidated by selected company/period, not by selected branch.
  - Branch financial views now expose `central_cash_income_period`, `central_cash_expense_period`, and `central_cash_net_period` using central-cash movement scope with `sucursal_gasto`.
  - Treasury dashboard shows `Egresos caja fuerte` and explains that accreditations are common consolidated money while egresos remain imputable by branch.
  - `EP-10` `US-10.11` and `US-10.12` marked done; `docs/epics/README.md` marks `EP-10` implemented again.
- Files touched: `treasury/services.py`, `templates/treasury/dashboard.html`, `treasury/tests.py`, `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`, `docs/epics/README.md`, `context.md`.
- Validation:
  - `C:\Users\theco\AppData\Local\Programs\Python\Python313\python.exe -m compileall treasury` with `PYTHONPATH=.venv\Lib\site-packages` passed.
  - Focused EP-10 tests passed: consolidated accreditation branch view, central-cash branch expense, and dashboard branch view.
  - Broader treasury regression passed: `C:\Users\theco\AppData\Local\Programs\Python\Python313\python.exe manage.py test treasury.tests treasury.tests_ep05 -v 1` with `PYTHONPATH=.venv\Lib\site-packages`: 68 tests OK, 1 skipped.
  - `git diff --check` passed with only CRLF normalization warnings.

### EP-11 Runtime Slice 2026-06-08

- Continuing pending work after EP-10.
- Selected slice: `EP-11` `US-11.7`.
- Goal: economic snapshot should include administrative treasury expenses paid from central cash/bank when they have rubro, sucursal and periodo, without duplicating operational cash expenses or payable debt.
- Formula decision: treasury expenses enter by `MovimientoCajaCentral.periodo_pago`/`MovimientoBancario.periodo_pago`, grouped by `rubro_operativo`; operational caja expenses and debt remain separate components.
- Implemented:
  - `build_economic_period_snapshot()` now includes treasury expenses from central cash admin expenses and bank debits when rubro, sucursal and period are present.
  - Economic dashboard shows `Gasto tesoreria` separately from operational cash expense and period debt.
  - Incomplete treasury expenses are exposed as pending imputation totals/counts and excluded from rubro totals until sucursal/rubro/period are complete.
  - `EP-11` `US-11.7` marked done; remaining EP-11 backlog is `US-11.8` to `US-11.10`.
- Files touched: `treasury/services.py`, `templates/treasury/dashboard.html`, `treasury/tests.py`, `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`, `docs/epics/README.md`, `context.md`.
- Validation:
  - Focused EP-11 tests passed: economic snapshot includes treasury expenses and dashboard branch view renders `Gasto tesoreria`.
  - Broader treasury regression passed after EP-11: `C:\Users\theco\AppData\Local\Programs\Python\Python313\python.exe manage.py test treasury.tests treasury.tests_ep05 -v 1` with `PYTHONPATH=.venv\Lib\site-packages`: 69 tests OK, 1 skipped.
  - `git diff --check` passed with only CRLF normalization warnings.

### EP-05 Runtime Slice 2026-06-08

- User asked to advance pending US/EP work.
- Selected next implementable slice: `EP-05` `US-5.10` + `US-5.11`.
- Goal: central-cash availability book should show administrative expense branch/rubro detail and period income/expense totals derived from listed central-cash movements.
- Scope guardrail: do not mix bank movements into central-cash totals; keep branch filters constrained by active company context.
- Implemented:
  - central-cash movement scope now includes `EGRESO_ADMIN` by `sucursal_gasto` when filtering by sucursal.
  - company-scoped central-cash queries include global/legacy movements only when they are not imputable to another selected-out company.
  - central-cash list now filters by year/month/sucursal, shows period income/expense totals, and exposes branch, rubro, period and user metadata per movement.
  - disponibilidades report shows central-cash income/expense totals and links to the filtered central-cash detail.
- Files touched: `treasury/services.py`, `treasury/views.py`, `templates/treasury/disponibilidades_report.html`, `treasury/tests.py`, `treasury/tests_ep05.py`, `docs/epics/EP-05-flujo-de-disponibilidades.md`, `docs/epics/README.md`, `context.md`.
- Validation:
  - `C:\Users\theco\AppData\Local\Programs\Python\Python313\python.exe -m compileall treasury` with `PYTHONPATH=.venv\Lib\site-packages` passed.
  - Focused tests passed with Python 3.13 + venv site-packages: `treasury.tests_ep05.EP05DisponibilidadesTests`, `treasury.tests.TreasuryViewTests.test_central_cash_book_shows_admin_expense_imputation_and_period_totals`, and `treasury.tests.TreasuryViewTests.test_disponibilidades_report_exposes_reset_and_company_scoped_global_cash`.
  - Broader treasury regression passed: `C:\Users\theco\AppData\Local\Programs\Python\Python313\python.exe manage.py test treasury.tests treasury.tests_ep05 -v 1` with `PYTHONPATH=.venv\Lib\site-packages`: 66 tests OK, 1 skipped.
  - Post-cleanup focused recheck passed: branch-scope service test and central-cash book view test.
  - `git diff --check` passed with only CRLF normalization warnings.
- Known unrelated validation issue: `manage.py makemigrations --check` still reports existing treasury drift for `treasury\migrations\0018_alter_movimientocajacentral_tipo.py`; this slice did not change models.

### Backlog Intake 2026-06-08

- User feedback from WhatsApp splits into pending backlog for:
  - reassigning historical administrative/operational expenses from old branch `EB1` to the new bakery/pastry branch without losing audit trail
  - correcting already loaded caja sales/amounts after typing errors, with reason and before/after traceability
  - listing loaded cajas by date, shift and branch so administration can confirm every expected `TM`/`TT` caja was entered
  - fixing economic/disponibilidad readings so treasury-paid expenses show by branch/rubro/period and central-cash book details show branch plus period totals
  - excluding panification billing from the general sales base when it is an internal/special branch flow, per user note
- Scope decision: update existing epics `EP-05`, `EP-08`, and `EP-11`; no runtime behavior changed in this intake.
- Backlog files updated:
  - `docs/epics/EP-05-flujo-de-disponibilidades.md`: added `US-5.10` and `US-5.11`.
  - `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`: added `US-8.14` and `US-8.15`.
  - `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`: added `US-11.7`, `US-11.8`, and `US-11.9`.
  - `docs/epics/README.md`: reopened EP-05, EP-08 and EP-11 status lines.
- Validation: reviewed diff and story numbering with `rg`; application tests not run because only markdown backlog changed.
- Follow-up requirement: economic rubro totals need drilldown. If `Almacen` shows `$100.000`, administration must see the source lines that compose that amount, with origin, date, sucursal, provider/concept and amount.
- Scope decision: add this as `EP-11` backlog, because it explains economic rubro totals and traceability of the profitability view.
- Backlog files updated for follow-up:
  - `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`: added `US-11.10`.
  - `docs/epics/README.md`: EP-11 pending range now includes `US-11.10`.
- Business clarification: bank/card accreditations are not discriminated by branch because incoming money is a common pool; branch discrimination is required for expenses/egresos.
- Scope decision: adjust EP-10 accreditation wording to avoid branch-level accreditation promises; keep branch-level egreso visibility in EP-05/EP-11.
- Backlog files updated for accreditation clarification:
  - `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`: added pending `US-10.11` and removed branch-discrimination expectation from accreditation pending criteria.
  - `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`: clarified that branch discrimination applies to expenses/gastos/debt, not common bank accreditations.
  - `docs/epics/README.md`: reopened EP-10 for `US-10.11`.
- New user feedback: add an option in Banco to enter an initial bank balance; also, branch-specific financial/economic views must include central-cash expenses imputed to that branch, not only consolidated totals.
- Scope decision: add `US-4.8` for bank initial balances and `US-10.12` for branch-specific financial reading of central-cash expenses; strengthen `US-11.7` for economic reading.
- Backlog files updated for latest feedback:
  - `docs/epics/EP-04-bancos-y-conciliacion.md`: added `US-4.8`.
  - `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`: added `US-10.12`.
  - `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`: strengthened `US-11.7` criteria.
  - `docs/epics/README.md`: reopened EP-04 and expanded EP-10 pending scope.

### Pull Resolution 2026-06-08

- `git pull --ff-only` was blocked because local staged `.claude/settings.local.json` would be overwritten by the remote tracked version.
- Preserved the local pre-pull file in `stash@{0}` with message `preserve local claude settings before pull`.
- Fast-forwarded `main` from `1c4ef5d` to `59ac8c0`; branch is now aligned with `origin/main`.
- Decision: keep the remote `.claude/settings.local.json` in the working tree to avoid reintroducing the same pull blocker.

### Objective

- 2026-06-04 cashops expense form cleanup:
  - User asked to remove `Detalle corto` from `Egreso por rubro`.
  - `Observacion` remains visible and optional.
  - Implementation direction: keep internal `MovimientoCaja.categoria` populated from selected rubro name for legacy/report compatibility.
- 2026-06-04 cashops dashboard cash-balance clarification:
  - User reported caja/local can show negative cash after an expense, but general view did not reflect it clearly.
  - Decision: do not change expense behavior; add explicit `Resultado real de cajas` metric for global/branch period scopes.
  - This metric sums `saldo_fisico` for closed boxes and `Caja.saldo_esperado` for open boxes in the selected company/branch scope, including negative balances.
  - It stays separate from `Total operativo`, which remains the rubro/gastos control base.
  - Closing a box with negative physical balance now creates an audited negative central-cash adjustment so caja fuerte central reflects the real deficit.
  - Migration `cashops.0018_backfill_negative_closures_to_central_cash` backfills existing closed boxes with negative physical balance into central cash as `AJUSTE_NEGATIVO`.
  - Validation: focused cashops service/view tests for open negative, closed negative, central-cash negative adjustment and dashboard display passed.
- 2026-06-05 cashops PANIFICACION exclusion rule:
  - User reported branch sales totals were including `PANIFICACION` invoicing sales.
  - Rule: any income channel with `CanalIngreso.excluir_de_totales=True` must not add to main branch/global `Ingresos`, matrix daily income totals or operative net result.
  - Excluded channel amounts remain visible as separate calculation using label `Ventas facturacion de {CANAL}`.
  - `PANIFICACION` already uses `excluir_de_totales=True`; services now enforce that flag generically instead of hardcoding one channel.
  - Management matrix export now respects selected company context and uses raw movement type if no display helper exists.
  - Validation: focused service/view/matrix/export tests for excluded income and existing neighboring totals passed.
- 2026-06-11 backlog follow-up for economic view detail:
  - User reported a missing functional capability: from the economic/rentability reading they cannot see the breakdown of why a rubro total such as `Almacen` is composed by that amount.
  - Backlog decision after rebase: use `EP-11` `US-11.10 Desglose trazable de totales por rubro` because remote `US-11.7` is already assigned to treasury-paid expenses in economic reading.
  - Scope of the story: for the active period and sucursal filters, the system must let administracion open a rubro and see the movements/debts included in that total, with date, origin, reference/concept, state and amount; the detail total must match the summary total exactly.
  - User-facing impact when implemented: users will be able to explain each rubro total from the system without rebuilding the composition manually in Excel or by checking isolated records.
- 2026-06-11 EP-11 implementation in progress:
  - Targeting `US-11.10` as the next missing story.
  - Planned slice: service detail by rubro, dashboard link, detail view/template, tests proving detail totals match the economic summary.
- 2026-06-11 EP-11 `US-11.10` implemented:
  - Added rubro composition detail for the treasury economic/rentability reading.
  - The dashboard now links each economic rubro to a detail page preserving period and sucursal filters.
  - Detail lists included cash expenses, treasury-paid expenses and period payables with date, origin, reference/concept, branch, status, amount and pending debt where applicable.
  - The detail total is derived from the same sources as the summary: `MovimientoCaja` gastos by rubro, imputable `MovimientoCajaCentral`/`MovimientoBancario` treasury expenses and non-annulled `CuentaPorPagar.importe_total` for the economic period.
  - Fixed economic period payable aggregation to respect selected company context when no specific sucursal is selected, preventing cross-company debt leakage while preserving legacy/global payables without sucursal.
  - Files touched: `treasury/services.py`, `treasury/views.py`, `treasury/urls.py`, `templates/treasury/dashboard.html`, `templates/treasury/economic_rubro_detail.html`, `treasury/tests.py`, `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`, `docs/epics/README.md`, `context.md`.
  - Validation:
    - `py -3.14 manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` passed after rebase conflict resolution: 59 tests OK.
    - `py -3.14 -m compileall treasury` with `PYTHONPATH=.venv\Lib\site-packages` passed.
    - `py -3.14 manage.py test treasury.tests treasury.tests_ep05 -v 1` with `PYTHONPATH=.venv\Lib\site-packages` passed: 67 tests OK, 1 skipped.
    - `git diff --check` passed with only CRLF working-copy warnings.
    - `py -3.14 manage.py makemigrations --check` remains red on pre-existing treasury drift wanting `treasury\migrations\0018_alter_movimientocajacentral_tipo.py`; this slice did not add schema changes.

- 2026-06-04 disponibilidades fix requested from WhatsApp report:
  - User reports `Flujo de Disponibilidades` shows `$0,00` and "no toma lo que esta cargado".
  - Business expectation: disponibilidades should say current cash in caja central, current bank money, and consolidated availability.
  - User approved implementation of the fix and asked to expose/reset button with explicit destructive confirmation and a list of deleted data.
  - Implemented:
    - `build_disponibilidades_snapshot()` now includes global/legacy `CajaCentral` movements when company context is selected, so central cash loaded without branch is not hidden.
    - cash outflow now subtracts `MovimientoCajaCentral.Tipo.EGRESO_ADMIN`, matching `CajaCentral.saldo_actual`.
    - financial dashboard helper `_central_cash_balance_until()` now also subtracts `EGRESO_ADMIN` and respects selected companies while including global/legacy central cash.
    - Disponibilidades branch filter now restricts sucursales to selected companies.
    - `Detalle de movimientos` for central cash includes global/legacy central cash under selected company context.
    - Disponibilidades page now exposes `Reiniciar datos`.
    - reset confirmation lists all operational/financial data it deletes before final confirmation.
  - Files touched: `treasury/services.py`, `treasury/views.py`, `treasury/forms.py`, `templates/treasury/disponibilidades_report.html`, `templates/cashops/reset_confirm.html`, `treasury/tests_ep05.py`, `treasury/tests.py`, `cashops/tests.py`, `context.md`.
  - Validation:
    - `py -3.14 -m compileall treasury cashops` with `PYTHONPATH=.venv\Lib\site-packages` passed.
    - Focused tests passed: `treasury.tests_ep05.EP05DisponibilidadesTests`, two `TreasuryViewTests` disponibilidad tests, and reset confirmation test.
    - `py -3.14 manage.py test treasury.tests treasury.tests_ep05 -v 1` passed: 64 tests OK, 1 skipped.
    - Broad `cashops.tests.CashopsViewTests` run remains red on unrelated existing bug: `management_matrix_export` calls missing `MovimientoCaja.get_tipo_display()`.

- 2026-06-02 backlog update from user feedback:
  - In bank movement creation, the Rubro/Categoria selector does not show rubros already loaded in the rubros master.
  - User wants bank movement UI to say Rubro only, not Categoria.
  - A bank transfer reportedly registered under "Coca" but the selected bank-movement section/list showed no records.
  - Screenshot shows the bank movement form has a bottom-right submit button with no visible text.
  - Runtime implementation completed for `US-10.8`, `US-10.9`, and `US-10.10`.

- 2026-05-14 users slice:
  - Build an operational `Usuarios` management view from the Config menu.
  - Replace the old personal-oriented admin flow with user listing, creation, detail/access management, archive/delete actions, default password, mandatory first password change, and first-entry link.
  - Preserve current real access rules: role controls admin/config/treasury/users access; `usuario_fijo` + `sucursal_base` controls operational assignment scope.
- External GitHub profile task:
  - Review and improve `github.com/Froaky` so it presents Mateo Coca as hireable.
  - Work target is the separate profile repository `Froaky/Froaky`, not Gerayse runtime behavior.
  - Main decision: use a visual profile README with business-app positioning, featured projects, stack, and contact CTA.
- Stabilize treasury for a same-day internal-control demo.
- Reduce emphasis on bank integration features that are not part of the real operating model.
- Convert the user-provided `Fixes y detalles para Gerayse.docx` requirements into executable backlog epics and user stories.
- Create specialized local skills for the new epic areas and make them directly invocable.
- Convert new client feedback from 2026-04-28 about apertura de caja, turnos, ventas por canal, egresos and caja fuerte into executable backlog stories.
- Convert new client feedback from 2026-04-28 about company contexts, branch-to-company assignment, data isolation, header navigation, module menu, and dashboard cash/channel separation into executable backlog.
- Convert new client feedback from 2026-04-29 about treasury administrative expense form into executable backlog: cash origin must not require bank account; expense needs amount, rubro, concept, branch and paid period.

### Current Users Slice Notes

- 2026-05-14 follow-up permissions slice:
  - User requested clickable read/write permissions from the user detail screen and a Roles submenu under Usuarios.
  - Implemented direction: role-level default permissions plus user-level overrides; user detail badges POST real permission changes.
  - Permission modules for this slice: cashops, config, treasury, users.
  - Read/write toggles now affect backend authorization, not only UI labels.
  - Files touched for this follow-up:
    - `users/models.py`, `users/forms.py`, `users/views.py`, `users/urls.py`, `users/admin.py`, `users/tests.py`
    - `users/migrations/0007_rolepermission_userpermission.py`
    - `templates/users/user_detail.html`, `templates/users/user_list.html`, `templates/users/role_list.html`, `templates/users/role_detail.html`
    - `cashops/permissions.py`, `cashops/views.py`, `treasury/permissions.py`, `treasury/views.py`
    - `templates/cashops/layout.html`, `templates/treasury/layout.html`
    - `docs/epics/EP-09-usuarios-operativos-y-datos-minimos.md`, `docs/epics/README.md`, `context.md`
  - Behavior added:
    - Roles submenu under Usuarios with role create/edit and default permission toggles.
    - User detail permission badges are POST buttons for read/write overrides.
    - Role permissions seed legacy behavior: admin roles get all modules; non-admin roles get caja by default.
    - User overrides take precedence over role defaults.
    - Write permission automatically implies read.
    - Users cannot remove their own users-management permission by accident.
    - Cashops, treasury and users guards now enforce module read/write permissions.
  - Scope still pending:
    - `US-9.11` covers future permissions by sucursal, empresa or operational location.
  - Validation:
    - `.venv\Scripts\python.exe -m compileall users cashops treasury` passed.
    - `.venv\Scripts\python.exe manage.py test users -v 1` passed: 33 tests OK.
    - `.venv\Scripts\python.exe manage.py test treasury.tests.TreasuryPermissionTests treasury.tests.TreasuryViewTests -v 1` passed: 20 tests OK.
    - `.venv\Scripts\python.exe manage.py test cashops.tests.CashopsPermissionUnitTests cashops.tests.CashopsViewTests -v 1` passed: 40 tests OK.
    - `.venv\Scripts\python.exe manage.py check` passed.
    - `.venv\Scripts\python.exe manage.py makemigrations users --check` passed.
    - `.venv\Scripts\python.exe manage.py makemigrations --check` remains red on pre-existing cashops/treasury drift (`cashops.0013...`, `treasury.0018...`); users has no pending migration drift.
- Files touched for 2026-05-14 users slice:
  - `users/models.py`, `users/forms.py`, `users/views.py`, `users/urls.py`, `users/admin.py`, `users/middleware.py`, `users/tests.py`
  - `users/migrations/0006_user_must_change_password.py`
  - `templates/users/user_list.html`, `templates/users/user_detail.html`, `templates/users/password_change_required.html`, `templates/users/first_access.html`
  - `templates/cashops/layout.html`, `templates/treasury/layout.html`, `config/settings.py`
  - `cashops/migrations/0011_turno_empresa_caja_fecha_operativa.py` only changed to skip PostgreSQL-only `SET CONSTRAINTS` on SQLite test DBs
  - `docs/epics/EP-09-usuarios-operativos-y-datos-minimos.md`, `docs/epics/README.md`, `context.md`
- Behavior added:
  - Config now links to `Usuarios`; old `/personal/` URLs remain compatible.
  - New users created/reset through the operational form get `must_change_password=True`.
  - Login with default password is blocked by middleware until the password is changed.
  - First-entry token link lets the user set a password without using the default; the link expires after password change.
  - User detail manages actual current access levers: role, active/archive state, `usuario_fijo`, and `sucursal_base`.
  - Archive disables login; delete is blocked if protected related operations exist.
- Scope decision:
  - Current permission view is based on rules the backend already enforces. True granular ACL by module/location/read/write remains `US-9.9` because it needs backend enforcement across every protected view/form.
- Validation:
  - `.venv\Scripts\python.exe -m compileall users config` passed.
  - `.venv\Scripts\python.exe manage.py test users -v 2` passed: 25 tests OK.
  - `.venv\Scripts\python.exe manage.py test users -v 1` passed after including inactive legacy roles in user forms and delete coverage: 26 tests OK.
  - `.venv\Scripts\python.exe manage.py check` passed.
  - `.venv\Scripts\python.exe manage.py makemigrations users --check` passed.
  - `.venv\Scripts\python.exe manage.py makemigrations --check` is still red because existing cashops/treasury model drift wants new migrations `cashops.0013...` and `treasury.0018...`; no users migration drift remains.

### Findings Before Fixes

- `treasury/forms.py` and `treasury/services.py` were out of sync:
  - supplier forms sent `direccion` and `sitio_web`, services did not accept them
  - payable forms sent `sucursal`, services did not accept it
  - bank account forms sent `sucursal`, services did not accept it
- `register_echeq_payment()` used an undefined variable and failed at runtime.
- `build_disponibilidades_snapshot()` used `Q(...)` without importing it.
- `link_payment_to_bank_movement()` tried to use a non-existing bank status `ACREDITADO`.
- accreditation filters used non-ORM properties and could fail when filtering from the UI.
- treasury dashboard copy overpromised bank integration for a workflow that is really internal-control oriented.
- 2026-05-04 client dashboard finding:
  - `CajaCentral.saldo_actual` subtracts `MovimientoCajaCentral.Tipo.EGRESO_ADMIN`, but `treasury.services._central_cash_balance_until()` does not.
  - `build_financial_period_snapshot()` uses `_central_cash_balance_until()` for the treasury dashboard cards, so caja fuerte general can overstate cash by ignoring administrative cash expenses.
  - `build_disponibilidades_snapshot()` also omits `EGRESO_ADMIN` from monthly cash outflow, so the EP-05 disponibilidades report likely has the same bug.
  - `EgresoTesoreriaForm` correctly only requires `cuenta_bancaria` when `fuente == BANCO`, but the reusable form template renders the bank-account field even when the user selected caja fuerte central; this is a UX/confidence issue already aligned with pending `US-5.9`.
  - Local DB inspection could not verify production-like data because the configured SQLite database has no migrated `treasury_movimientocajacentral` table.
- Current fix target:
  - Enforce `cuenta_bancaria` if and only if `EgresoTesoreriaForm.fuente == BANCO`.
  - Hide/disable the bank account field for caja fuerte central in the rendered form and clear it server-side if submitted anyway.
  - Files changed for this fix: `treasury/forms.py`, `templates/treasury/partials/form_card.html`, `treasury/tests.py`.
  - Validation: `.venv\Scripts\python.exe -m compileall treasury` passed.
  - Blocked validation: `.venv\Scripts\python.exe manage.py test treasury.tests.TreasuryViewTests -v 2` fails before tests run because untracked `cashops/migrations/0012_turno_remove_legacy_fields.py` tries to remove missing index `cashops_tur_sucursa_bc2124_idx`; `.venv\Scripts\python.exe manage.py check` fails on unrelated `cashops.admin.TurnoAdmin` autocomplete for unregistered `Empresa`.

### Files Touched In This Session

- `docs/epics/README.md`
- `docs/epics/EP-04-bancos-y-conciliacion.md`
- `AGENTS.md`
- `context.md`
- `README.md`
- `docs/engineering-guidelines.md`
- `docs/manual-demo-camino-feliz.md`
- `docs/manual-demo-camino-feliz.pdf`
- `docs/portfolio-gerayse.md`
- `docs/generate_demo_manual_pdf.py`
- `.agents/skills/analista-funcional-backlog/SKILL.md`
- `.agents/skills/analista-funcional-backlog/references/gerayse-backlog-format.md`
- `.agents/skills/analista-funcional-backlog/agents/openai.yaml`
- `.agents/skills/caja-sucursales-operativa/SKILL.md`
- `.agents/skills/caja-sucursales-operativa/references/gerayse-caja-scope.md`
- `.agents/skills/caja-sucursales-operativa/agents/openai.yaml`
- `.agents/skills/usuarios-operativos-admin/SKILL.md`
- `.agents/skills/usuarios-operativos-admin/references/gerayse-usuarios-scope.md`
- `.agents/skills/usuarios-operativos-admin/agents/openai.yaml`
- `.agents/skills/tesoreria-financiera-consolidada/SKILL.md`
- `.agents/skills/tesoreria-financiera-consolidada/references/gerayse-tesoreria-scope.md`
- `.agents/skills/tesoreria-financiera-consolidada/agents/openai.yaml`
- `.agents/skills/control-gestion-rentabilidad/SKILL.md`
- `.agents/skills/control-gestion-rentabilidad/references/gerayse-control-scope.md`
- `.agents/skills/control-gestion-rentabilidad/agents/openai.yaml`
- `.agents/skills/testing-riguroso-extremo/SKILL.md`
- `.agents/skills/testing-riguroso-extremo/references/gerayse-testing-playbook.md`
- `.agents/skills/testing-riguroso-extremo/agents/openai.yaml`
- `cashops/services.py`
- `cashops/models.py`
- `cashops/forms.py`
- `cashops/views.py`
- `cashops/urls.py`
- `cashops/tests.py`
- `cashops/tests_commands.py`
- `cashops/test_migration_safety.py`
- `cashops/migrations/0008_sucursal_razon_social.py`
- `templates/cashops/dashboard.html`
- `templates/cashops/management_matrix.html`
- `templates/cashops/sucursal_list.html`
- `core/templates/core/home.html`
- `users/forms.py`
- `users/views.py`
- `users/tests.py`
- `templates/users/personal_list.html`
- `docs/epics/README.md`
- `docs/epics/EP-04-bancos-y-conciliacion.md`
- `docs/epics/EP-05-flujo-de-disponibilidades.md`
- `docs/epics/EP-06-control-de-gestion-y-alertas.md`
- `docs/epics/EP-07-impuestos-planes-y-autorizaciones.md`
- `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`
- `docs/epics/EP-05-flujo-de-disponibilidades.md`
- `docs/epics/EP-09-usuarios-operativos-y-datos-minimos.md`
- `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`
- `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`
- `docs/epics/README.md`
- `context.md`
- `docs/epics/EP-12-empresas-contexto-y-navegacion.md`
- `treasury/admin.py`
- `treasury/models.py`
- `treasury/forms.py`
- `treasury/services.py`
- `treasury/views.py`
- `treasury/urls.py`
- `treasury/tests.py`
- `treasury/tests_ep05.py`
- `templates/treasury/dashboard.html`
- `treasury/migrations/0012_acreditaciontarjeta_modo_registro_and_more.py`
- `treasury/migrations/0013_ep11_rubro_period_foundation.py`
- `treasury/migrations/0014_ep11_period_reference_required.py`
- `treasury/migrations/0016_ep07_special_commitments.py`

### Changes Applied

- 2026-06-02 EP-10 implementation slice completed:
  - `US-10.8`, `US-10.9`, and `US-10.10` are marked done.
  - Bank movement creation now uses active non-system `RubroOperativo` options and labels the field `Rubro`.
  - Bank movement domain validation requires rubro or legacy category for classified debit classes; new manual form persists `rubro_operativo`.
  - Existing legacy bank movements with `CategoriaCuentaPagar` remain visible and show the legacy category name.
  - Bank movement list search now supports concept, reference, and exact amount; sucursal filter includes both bank-account branch and debit expense branch.
  - Company active filtering includes account branch and debit expense branch when available.
  - After manual bank movement creation, the user is redirected to the movement detail for immediate confirmation.
  - Reusable treasury form submit button now defaults to visible `Guardar`; bank movement creation passes `Guardar movimiento`.
  - Files touched: `treasury/models.py`, `treasury/forms.py`, `treasury/services.py`, `treasury/views.py`, `treasury/tests.py`, `templates/treasury/partials/form_card.html`, `templates/treasury/partials/list_items.html`, `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`, `docs/epics/README.md`, `context.md`.
  - Decision for "Coca" report: treat visibility through persisted bank account, account branch, debit expense branch, and active company context; no new company-specific selector was introduced.

- 2026-06-02 bank movement backlog update:
  - Reopened `EP-10` in `docs/epics/README.md` because user feedback exposed pending bank-movement UX/data issues.
  - Added pending `US-10.8`, `US-10.9`, and `US-10.10` to `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`.
  - Functional scope captured:
    - bank movement creation must select active operational rubros, not only treasury categories
    - bank movement UI should say `Rubro` instead of `Rubro / categoria` or `Categoria`
    - a newly registered transfer must remain visible in the expected account/sucursal/company selection
    - the form submit button must show a visible action label
  - Later resolved in the EP-10 implementation slice: visibility uses bank account, account branch, debit expense branch and active company context.

- External GitHub profile:
  - created and pushed `README.md` to `https://github.com/Froaky/Froaky`
  - commit: `46ba285 Add profile README`
  - profile README now uses visual header, hiring/contact badges, stack badges, featured project table and GitHub stats cards
  - validation: `git ls-remote origin refs/heads/main` and GitHub contents API both confirmed the pushed README
  - note: public GitHub profile page may show stale cached content briefly after first push
  - follow-up commit `59abaa0 Replace profile stats with current focus`
  - removed the `GitHub Snapshot` stats section because it highlighted early-profile metrics; replaced it with `Current Focus` table showing hireable service areas
  - follow-up commit `6331ede Strengthen profile positioning`
  - profile copy now positions Mateo as a fullstack developer who turns spreadsheet/manual-control operational pain into maintainable internal software, with a `Why Teams Hire Me` section
  - follow-up commit `014cd16 Add violet profile design`
  - added `assets/profile-banner.svg` to use a custom purple/violet visual banner instead of the external capsule-render banner
  - README badge colors now follow the violet palette; GitHub API confirmed the SVG exists in `Froaky/Froaky`
  - follow-up commit `0b581ce Add profile polish sections`
  - added animated typing tagline, `assets/delivery-flow.svg` visual delivery flow, and `Engineering Signals` section to make the profile read as polished and technically reliable
  - follow-up commit `203428c Clean up profile header layout`
  - removed `Available for work` from both the SVG banner and README badges; adjusted banner line/text positioning to avoid overlap in GitHub profile render
  - follow-up commit `f45ebc5 Bust cached profile banner`
  - renamed banner asset to `assets/profile-banner-v2.svg` and updated README reference because GitHub was still serving the old cached SVG in the profile overview
  - follow-up commit `e39a4cd Add profile case study`
  - added `Signature Case Study` for Gerayse and `Best Fit` section so the profile sells concrete proof of operational/business-software skill, not only visual polish
  - follow-up commit `b365a09 Add portfolio domain to profile`
  - verified `https://froaky.com` redirects to `https://www.froaky.com/` with HTTP 200 and added it as profile badge, featured portfolio link, and contact link
- `docs/epics/EP-04-bancos-y-conciliacion.md`
  - made explicit that bank reconciliation remains manual-assisted and that automatic reconciliation is out of scope until a later explicit decision
- `docs/epics/README.md`
  - added a backlog-wide implementation principle forbidding automatic bank reconciliation or import-based matching until the user requests it
- `context.md`
  - recorded the product decision that bank reconciliation stays manual for now so future agents do not assume automation
- `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`
  - reopened EP-08 with pending stories from client feedback:
    - `US-8.8` turnos operativos recurrentes without daily pre-creation
    - `US-8.9` apertura de caja must persist or show actionable validation errors
    - `US-8.10` apertura/carga inicial must separate efectivo fisico from card/QR/app channels
    - `US-8.11` caja screen should support daily sales by channel and operational egresos by rubro
    - `US-8.12` opening must prevent sucursal/turno/terminal mismatch
- `docs/epics/EP-05-flujo-de-disponibilidades.md`
  - reopened EP-05 with pending stories for central treasury concerns from the same client feedback:
    - `US-5.7` visible initial balance flow for caja fuerte central
    - `US-5.8` egresos administrativos from treasury separated from branch operational caja
- `docs/epics/README.md`
  - updated EP-05 and EP-08 status from implemented to reopened because the client feedback introduced new pending stories
- Decision:
  - Caja operativa remains separated from caja fuerte central/tesoreria. Client feedback was split between `EP-08` and `EP-05` to avoid mixing branch cash movements with central treasury availability.
- `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`
  - added pending `US-8.13` from client screenshot: dashboard must separate `saldo efectivo en caja` from ventas by card/QR/debit/credit/wallet/app; non-cash sales must not be presented as physical cash available.
- `docs/epics/EP-12-empresas-contexto-y-navegacion.md`
  - created a new cross-cutting proposed epic for:
    - Empresa master data
    - Sucursal-to-Empresa assignment
    - active company selector near the user menu
    - data isolation by active company across cashops/treasury/reports
    - totals by company and branch
    - global header with `Gerayse` home link
    - module dropdown navigation to reduce loose buttons
- `docs/epics/README.md`
  - added `EP-12` to backlog status, suggested specialist mapping and implementation order
  - reopened `EP-08` because `US-8.13` is pending
- Decision:
  - Company context is a cross-domain feature, not only a branch-field change. Implementation must avoid partial filtering that isolates caja but still leaks treasury, bank or report data from another company.
- `docs/epics/EP-05-flujo-de-disponibilidades.md`
  - reopened EP-05 with pending `US-5.9` from 2026-04-29 client feedback:
    - administrative treasury expense origin dropdown must support at least central cash and bank account
    - when origin is cash/`Caja fuerte central`, bank account must be hidden/disabled and not required
    - when origin is bank, active bank account is required
    - expense requires importe, rubro, concepto, sucursal correspondiente and periodo pagado; observation/comment remains optional
- `docs/epics/README.md`
  - marked EP-05 reopened due to pending `US-5.9`
- `cashops/*` and `treasury/*` EP-06/EP-07 closure slice
  - EP-06 closed: added admin-only daily management matrix and CSV export from persisted cash movements, grouped by operational date, income channel and expense rubro
  - EP-06 uses existing `LimiteRubroOperativo`, `AlertaOperativa`, `CierreCaja` and `Justificacion` for rubro targets, deviation alerts, dashboard follow-up and difference tracking
  - EP-07 closed: added `CompromisoEspecial` with fiscal, plan, embargo, advance and extraordinary salary metadata around `CuentaPorPagar`
  - EP-07 payment guardrail: special commitments that require approval block payment until approved, rejected/cancelled commitments cannot be paid, and fully paid commitments are marked executed
  - docs now mark `EP-06` and `EP-07` implemented in the backlog index

- `treasury/*` EP-11 third slice
  - closed `US-11.5` and `US-11.6`
  - active payable categories now require an associated operational rubro through services/forms, including activation toggles
  - new or edited payables now reject categories without `rubro_operativo`; new payable forms only offer mapped categories
  - legacy payables whose category has no `rubro_operativo` remain visible and payable, but are reported as pending migration and excluded from consolidated economic totals by rubro
  - payable list and admin now expose/filter by operational rubro
  - dashboard copy now states that unmapped legacy debt is outside economic consolidation and objective comparison
  - `treasury/tests_ep05.py` legacy fixture was corrected to include mandatory `periodo_referencia` while still preserving the unmapped-category case
  - `docs/epics/EP-11-rentabilidad-y-situacion-economica.md` marked `US-11.5` and `US-11.6` done; `docs/epics/README.md` marks `EP-11` implemented

- `treasury/views.py`
  - normalized corrupted middle-dot separators to ` - ` in treasury list/detail helper labels to avoid mojibake in UI text
- `docs/engineering-guidelines.md`
  - added a repo-level engineering guide with explicit architecture rules, SOLID translated to Django conventions, migration hardening policy, testing expectations, and review checklist
- `README.md`
  - linked the new engineering guide from the main repo entry point
- `context.md`
  - recorded the new engineering baseline so future agents continue under the same rules

- `treasury/*` EP-11 second slice in progress
  - target cut: `US-11.1` objetivos economicos por rubro sobre ventas con vigencia mensual y alcance global/sucursal, mas `US-11.2` comparacion objetivo vs real vs desvio en dashboard
  - compatibility rule: no volver obligatorio `rubro_operativo` en deuda legacy en este slice; la deuda sin rubro seguira visible como pendiente de migracion y fuera de la comparacion contra objetivo
  - files expected in this slice: `treasury/models.py`, `treasury/services.py`, `treasury/views.py`, `treasury/admin.py`, `templates/treasury/dashboard.html`, `treasury/tests.py`, `treasury/migrations/0015_*`

- `treasury/services.py`
  - accepted UI fields already exposed by forms:
    - suppliers: `direccion`, `sitio_web`
    - bank accounts: `sucursal`
    - payables: `sucursal`
  - fixed ECHEQ registration to use `PagoTesoreria.MedioPago.ECHEQ`
  - fixed payment-to-bank-movement status to `IMPACTADO`
  - fixed reconciliation typo `creada_en` -> `creado_en`
  - fixed disponibilidad snapshot import/use of `Q`
- `treasury/views.py`
  - started shifting copy toward internal control
  - added payment-in-cash route path and UI actions
  - made payment registration helper compatible with forms that do not have `cuenta_bancaria`
  - adjusted payment detail to tolerate cash payments with no bank account
  - fixed accreditation date filters to use `movimiento_bancario__fecha`
- `treasury/tests.py`
  - added coverage for ECHEQ registration
  - added coverage for cash payment flow + central cash movement
- `AGENTS.md`
  - established the repository rule that every AI agent must read and update `context.md`
- `docs/manual-demo-camino-feliz.md`
  - added a happy-path demo manual for non-technical viewers
  - aligned wording with current internal-control treasury scope
- `docs/generate_demo_manual_pdf.py`
  - added a reproducible PDF generator for the demo manual
- `docs/manual-demo-camino-feliz.pdf`
  - generated the final shareable PDF output
- `docs/portfolio-gerayse.md`
  - added a portfolio-ready project description with product summary, stack, architecture, implemented scope, backlog status and agent-ready context
- `.agents/skills/analista-funcional-backlog/SKILL.md`
  - added a local functional-analyst skill to draft and refine epics and user stories
  - aligned the workflow with the repo's existing `docs/epics` structure
- `.agents/skills/analista-funcional-backlog/references/gerayse-backlog-format.md`
  - documented the observed epic format, numbering, and scope rules for this product
- `.agents/skills/analista-funcional-backlog/agents/openai.yaml`
  - added UI-facing metadata so the skill can appear as a named specialist agent
- `.agents/skills/analista-funcional-backlog/agents/openai.yaml`
  - updated the default prompt to use explicit `$analista-funcional-backlog` invocation
- `.agents/skills/caja-sucursales-operativa/*`
  - added a dedicated skill for caja, sucursales, traspasos, arrastres, and period totals
- `.agents/skills/usuarios-operativos-admin/*`
  - added a dedicated skill for simplifying operational users without breaking auth or role behavior
- `.agents/skills/tesoreria-financiera-consolidada/*`
  - added a dedicated skill for treasury, bank movement taxonomy, disponibilidades, and financial alerts
- `.agents/skills/control-gestion-rentabilidad/*`
  - added a dedicated skill for period-based control, rubros, profitability, and economic views
- `.agents/skills/testing-riguroso-extremo/*`
  - added a dedicated testing specialist skill with strict rules for regression, risk, evidence, permissions, migrations, commands, and financial assertions
  - added a repo-specific testing playbook with test matrices and useful Django test commands
- `.agents/skills/analista-funcional-backlog/*`
  - deepened the skill with backlog-cut rules, story readiness checks, epic hygiene rules, and repo-specific closure criteria
- `.agents/skills/caja-sucursales-operativa/*`
  - deepened the skill with source-of-truth rules, stop-ship cases, and decision matrices for transfers, carry-overs, and branch totals
- `.agents/skills/usuarios-operativos-admin/*`
  - deepened the skill with hide-vs-keep-vs-remove rules, explicit semantics requirements for `usuario fijo`, and compatibility guardrails
- `.agents/skills/tesoreria-financiera-consolidada/*`
  - deepened the skill with financial source matrices, formula discipline, and hard red flags against double counting and bad dashboards
- `.agents/skills/control-gestion-rentabilidad/*`
  - deepened the skill with KPI-definition discipline, period-imputation rules, and comparability guardrails for management reporting
- `.agents/skills/testing-riguroso-extremo/*`
  - deepened the skill with execution sequencing, anti-false-green rules, stop-ship criteria, and stronger app-specific test matrices
- `treasury/models.py`
  - in progress on EP-10 second slice: bank movement taxonomy now being hardened with explicit financial classes plus optional `categoria` and `proveedor`
- `treasury/services.py`
  - in progress on EP-10 second slice: grouped accreditations are being added with duplicate guardrails and period-aware financial reading
- `treasury/forms.py`, `treasury/views.py`, `treasury/tests.py`
  - in progress on EP-10 second slice: UI and evidence are being aligned to daily-vs-period accreditation input and typed bank movements
- `cashops/services.py`
  - blocked new transfers between branches at the domain layer with a clear validation message
- `cashops/models.py`
  - added `razon_social` to `Sucursal` and enforced it in model validation
- `cashops/forms.py`
  - made `razon_social` explicit and required in the branch admin form
- `cashops/views.py`
  - renamed the expense flow copy to `egreso por rubro`
  - made the branch-transfer screen unavailable to stop new usage from the UI path
  - added branch search by `codigo`, `nombre` and `razon_social`
  - used period summaries for global and branch dashboard scopes while keeping box scope daily
- `templates/cashops/dashboard.html`
  - renamed `Gasto rapido` to `Egreso por rubro`
  - removed the action card for branch transfers
  - exposed `saldo neto` and period inputs in the operational dashboard
- `templates/cashops/sucursal_list.html`
  - added a dedicated branch master list with search, edit, and controlled activate/deactivate actions
- `cashops/tests.py`
  - added coverage for branch create/update/toggle, business-name search, and dashboard period summaries with visible net balance
- `cashops/tests_commands.py`
  - aligned branch fixtures with the new required `razon_social`
- `cashops/test_migration_safety.py`
  - fixed the legacy migration test to create the historical user against the current `users` schema safely
- `cashops/migrations/0008_sucursal_razon_social.py`
  - added the schema migration for `Sucursal.razon_social`
- `core/templates/core/home.html`
  - removed branch-transfer wording from the public landing copy
  - aligned the cash module copy with `egreso por rubro`
- `cashops/tests.py`
  - updated coverage to enforce that branch transfers are disabled
  - added coverage for the new `egreso por rubro` copy and dashboard visibility
- `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`
  - grouped docx requirements about caja, sucursales, traspasos, and carry-over scenarios into a dedicated operational epic
  - marked `US-8.2` and `US-8.6` as done after the first implementation slice
  - marked `US-8.4` and `US-8.5` as done after adding the branch master and range-based totals
- `docs/epics/README.md`
  - marked `EP-08` as started in the backlog index
- `users/forms.py`
  - removed `legajo` from the operational create/update flow while preserving the model field for historical data
  - added `usuario_fijo` and `sucursal_base` to the operational form with active-branch queryset and required validation
- `users/models.py`
  - added `usuario_fijo` plus optional `sucursal_base` as the preferred operational assignment anchor
  - fixed-user validation now requires a base branch at model level
- `users/admin.py`
  - exposed `usuario_fijo` and `sucursal_base` in Django admin fieldsets, filters, and branch-aware search
- `users/migrations/0004_user_usuario_fijo_user_sucursal_base.py`
  - added schema support for fixed users and preferred base branch
- `users/views.py`
  - added search by name, last name, and role in `personal_list`
  - aligned user-management copy with an operational rather than HR-focused scope
- `templates/users/personal_list.html`
  - reduced the list view to name, last name, and role
  - hid `dni`, `legajo`, `telefono`, and username from the operational list view
- `users/tests.py`
  - added view tests for hidden `legajo`, minimal list rendering, search behavior, and editing users with legacy `legajo`
  - added admin coverage for `UserAdmin` role fieldsets, admin add flow with role assignment, changelist search by role code, and changelist filter by role
- `docs/epics/EP-09-usuarios-operativos-y-datos-minimos.md`
  - marked `US-9.1`, `US-9.3`, and `US-9.4` as done after the first implementation slice
- `users/tests.py`
  - added second-slice coverage for `usuario fijo`: model validation, form validation, admin add flow persistence, create/update persistence
- `docs/epics/README.md`
  - marked `EP-09` as started in the backlog index
- `docs/epics/EP-09-usuarios-operativos-y-datos-minimos.md`
  - separated user/personal simplification from cash and treasury scope to keep backlog slices smaller
- `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`
  - grouped dashboard unification, bank movement taxonomy, pending accreditations, and due alerts into one financial-reading epic
- `treasury/forms.py`
  - added a dashboard filter form with `sucursal`, `fecha_desde`, and `fecha_hasta`
- `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`
  - grouped profitability, period-based debt, and economic views into one later-stage management epic
- `docs/epics/README.md`
  - added the four new proposed epics to the backlog index and implementation order
  - marked `EP-10` as started after the first financial dashboard slice
- `treasury/services.py`
  - added `build_financial_period_snapshot()` to consolidate caja fisica, banco, disponibilidades, deuda, vencimientos, and pending accreditations by period and optional branch
- `treasury/views.py`
  - moved the treasury dashboard to a period-based financial reading with branch filtering and reference-date visibility
- `templates/treasury/dashboard.html`
  - replaced the old monthly treasury summary with a unified financial dashboard for caja, banco, consolidado, due buckets, and accreditation pending
- `treasury/tests.py`
  - added service and view coverage for the new financial dashboard slice, including branch scope, accruals, due buckets, and pending accreditations
- `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`
  - marked `US-10.1`, `US-10.2`, `US-10.5`, `US-10.6`, and `US-10.7` as done after the first implementation slice
- `treasury/models.py`
  - added hard financial taxonomy to `MovimientoBancario` with `clase`, plus optional `categoria` and `proveedor` guarded by business rules
  - added daily-vs-period registration metadata to `AcreditacionTarjeta`
- `treasury/services.py`
  - inferred and enforced bank-movement classes for accreditations and payment-linked debits
  - added duplicate guardrails for card accreditations and period-aware accreditation reading in the financial snapshot
- `treasury/forms.py`
  - required typed bank movements in the manual bank form and enabled daily or grouped accreditation input in one form
- `treasury/views.py`
  - exposed financial taxonomy in bank movement list/detail and enabled grouped accreditation registration through the existing treasury UI
- `treasury/migrations/0012_acreditaciontarjeta_modo_registro_and_more.py`
  - added schema support for bank movement taxonomy and grouped accreditations, plus backfill for legacy movement classes
- `treasury/tests.py`
  - added hard coverage for typed bank movements, grouped accreditations, duplicate prevention, payment-link classification, and period-aware accreditation impact on the dashboard
- `docs/epics/EP-10-situacion-financiera-y-alertas-consolidadas.md`
  - marked `US-10.3` and `US-10.4` as done after the second implementation slice
- `docs/epics/README.md`
  - marked `EP-10` as implemented after closing the remaining stories
- `treasury/models.py`
  - mapped `CategoriaCuentaPagar` to optional `RubroOperativo`
  - added `CuentaPorPagar.periodo_referencia` as the economic imputation period
- `treasury/services.py`
  - defaulted `periodo_referencia` from `fecha_emision`
  - added `build_economic_period_snapshot()` to relate ventas, gasto caja y deuda del periodo by rubro and optional sucursal
- `treasury/forms.py`
  - exposed rubro mapping in category maintenance and made `periodo_referencia` visible but backward-compatible in payable forms
- `treasury/views.py`
  - added the economic snapshot to the treasury dashboard
  - exposed rubro operativo and periodo economico in payable detail and payable list helpers
- `templates/treasury/dashboard.html`
  - added the `Situacion economica y rentabilidad` section with ventas base, deuda del periodo, resultado economico and breakdown by rubro
- `treasury/migrations/0013_ep11_rubro_period_foundation.py`
  - added schema support for rubro mapping and period reference with backfill from `fecha_emision`
- `treasury/migrations/0014_ep11_period_reference_required.py`
  - locked `periodo_referencia` as mandatory after backfilling legacy rows
- `treasury/tests.py`
  - added coverage for rubro mapping, default economic period, economic snapshot aggregation, and dashboard visibility for EP-11
- `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`
  - marked `US-11.3` and `US-11.4` as done after the first implementation slice
- `docs/epics/README.md`
  - marked `EP-11` as started
- `docs/epics/README.md`
  - completed backlog status visibility for `EP-03` through `EP-11`
  - mapped each epic to the most specific local specialist skill so future work can start with the right agent
- `docs/epics/EP-04-bancos-y-conciliacion.md`
  - normalized the epic to the repo backlog format with `No incluye todavia`, executable stories and `Orden tecnico sugerido`
- `docs/epics/EP-05-flujo-de-disponibilidades.md`
  - normalized implemented stories to `[x]` format and added the missing epic sections required by the backlog skill
- `docs/epics/EP-06-control-de-gestion-y-alertas.md`
  - closed a backlog gap by adding `US-6.7 Seguimiento de diferencias y faltantes`
  - clarified the scope boundary against `EP-10` and `EP-11`
  - completed missing epic sections and made every story executable
- `docs/epics/EP-07-impuestos-planes-y-autorizaciones.md`
  - closed backlog gaps for `embargos` and `sueldos extraordinarios` with new `US-7.7` and `US-7.8`
  - completed missing epic sections and tightened approval/control criteria
- `docs/epics/EP-08-ajustes-operativos-de-caja-y-sucursales.md`
  - made explicit that carry-overs/unifications do not cross branches and require an auditable reason
  - tightened `US-8.3` so the simplification target is implementable without guessing
  - added `US-8.16` for follow-up/continuation of cajas by sucursal, date, state and last activity
  - added `US-8.17` for drilldown of visible sales and operational totals from caja views/lists
  - added `US-8.18` for an auditable caja timeline showing opening, loads, corrections, closing and interruption point
- `docs/epics/README.md`
  - expanded `EP-08` reopened scope from `US-8.14`/`US-8.15` to `US-8.14` through `US-8.18`
- `docs/epics/EP-09-usuarios-operativos-y-datos-minimos.md`
  - defined `usuario fijo` as preferred operational assignment rather than a hard lock, leaving the future model/UI cut implementable
- `docs/epics/EP-11-rentabilidad-y-situacion-economica.md`
  - tightened pending stories so objective history, period-based comparison and legacy-category compatibility are explicit
  - reopened the epic with `US-11.7` so the rentability/economic view must expose the breakdown of each rubro total and not only the consolidated amount
- `docs/epics/README.md`
  - marked `EP-11` as reopened because the consolidated view exists but still lacks the rubro-composition detail requested by the user

### Validation Results

- Passed:
  - `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests treasury.tests_ep05 -v 2`
  - `python manage.py test treasury.tests.TreasuryAdminProtectionTests treasury.tests.TreasuryPermissionTests -v 2`
  - `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests treasury.tests_ep05 -v 1`
  - `python C:\Users\theco\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents\skills\analista-funcional-backlog`
  - `python C:\Users\theco\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents\skills\caja-sucursales-operativa`
  - `python C:\Users\theco\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents\skills\usuarios-operativos-admin`
  - `python C:\Users\theco\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents\skills\tesoreria-financiera-consolidada`
  - `python C:\Users\theco\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents\skills\control-gestion-rentabilidad`
  - `python C:\Users\theco\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents\skills\testing-riguroso-extremo`
  - `python manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests -v 2`
  - `python manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests cashops.tests_commands cashops.test_migration_safety -v 2`
  - `python manage.py test users.tests -v 2`
  - `.venv\Scripts\python.exe manage.py test users.tests -v 2`
  - `.venv\Scripts\python.exe manage.py test users.tests -v 2` after adding `usuario_fijo` + `sucursal_base`
  - `.venv\Scripts\python.exe manage.py test cashops.tests.CashopsPermissionUnitTests cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests -v 1`
  - `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests treasury.tests_ep05 -v 2`
  - `python manage.py test treasury.tests.TreasuryAdminProtectionTests treasury.tests.TreasuryPermissionTests -v 2`
  - revalidated the six local specialist skills after deepening workflows, stop-ship rules, and repo references
  - `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests -v 2`
  - `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests treasury.tests.TreasuryAdminProtectionTests treasury.tests.TreasuryPermissionTests treasury.tests_ep05 -v 2`
  - `python -m compileall treasury`
  - `python manage.py test treasury.tests -v 1` after EP-11 first slice
  - `python -m compileall treasury` after EP-11 first slice
  - `.venv\Scripts\python.exe manage.py test treasury.tests -v 1` after adding `ObjetivoRubroEconomico`
  - `.venv\Scripts\python.exe manage.py makemigrations --check`
  - `.venv\Scripts\python.exe -m compileall cashops treasury users`
  - `.venv\Scripts\python.exe manage.py test treasury.tests -v 1` after EP-11 third slice
  - `.venv\Scripts\python.exe manage.py test treasury.tests treasury.tests_ep05 -v 1` after EP-11 third slice
  - `.venv\Scripts\python.exe manage.py makemigrations --check` after EP-11 third slice
  - `.venv\Scripts\python.exe -m compileall treasury` after EP-11 third slice
  - `.venv\Scripts\python.exe manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests -v 1` after EP-06 matrix/export slice
  - `.venv\Scripts\python.exe manage.py test treasury.tests treasury.tests_ep05 -v 1` after EP-07 commitments slice
  - `.venv\Scripts\python.exe manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests treasury.tests treasury.tests_ep05 -v 1` after EP-06/EP-07 closure slice: 111 tests OK, 1 skipped
  - `.venv\Scripts\python.exe manage.py test treasury.tests.TreasuryViewTests -v 1` after removing duplicate treasury view helpers
  - `.venv\Scripts\python.exe manage.py makemigrations --check` after EP-06/EP-07 closure slice
  - `.venv\Scripts\python.exe -m compileall cashops treasury` after EP-06/EP-07 closure slice
  - `.venv\Scripts\python.exe -m compileall treasury` after treasury view cleanup
  - `git diff --check` after EP-06/EP-07 closure slice and view cleanup
  - `py -3.14 manage.py test treasury.tests.TreasuryViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` after EP-10 movement-rubro slice: 23 tests OK
  - `py -3.14 manage.py test treasury.tests treasury.tests_ep05 -v 1` with `PYTHONPATH=.venv\Lib\site-packages` after EP-10 movement-rubro slice: 61 tests OK, 1 skipped
  - `py -3.14 -m compileall treasury` after EP-10 movement-rubro slice passed
- Not run:
  - application tests for the 2026-04-29 treasury-expense backlog update, because only epic markdown and context were changed
  - application tests for the 2026-04-28 backlog update, because only epic markdown and context were changed
  - application tests for the EP-12/company-context backlog update, because only markdown docs and context were changed
  - first `.venv\Scripts\python.exe manage.py test treasury.tests_ep05 -v 1` run failed because a legacy fixture missed mandatory `periodo_referencia`; fixture was fixed and the combined treasury suite passed
  - full non-treasury regression was not run after EP-11 third slice because the behavior changed only in treasury category/payable/economic reporting surfaces
  - application tests after the `treasury/views.py` text-normalization pass, because this slice only adjusted UI labels/separators and did not change business behavior
  - application tests for `docs/engineering-guidelines.md` and `README.md`, because this task only added repository documentation and no runtime behavior changed
  - application tests for the new epic docs, because this task only added backlog markdown
  - application tests for the 2026-06-12 EP-08 backlog update, because this task only changed epic markdown and project memory
  - application tests for the 2026-06-11 `US-11.7` backlog update, because this task only changed epic markdown and project memory
  - application tests for the new skill files, because they only add skill metadata and instructions
  - application tests for the backlog-normalization pass on `docs/epics`, because no runtime code changed in this slice
  - application tests for `docs/portfolio-gerayse.md`, because this task only added descriptive documentation
  - `.venv\Scripts\python.exe ...` commands for EP-10 movement-rubro slice because `.venv\Scripts\python.exe` points to missing `C:\Python312\python.exe`; workaround was `py -3.14` plus venv `site-packages`
  - `py -3.14 manage.py makemigrations --check` remains red on pre-existing treasury drift wanting `treasury\migrations\0018_alter_movimientocajacentral_tipo.py`; EP-10 movement-rubro slice did not add schema changes
- Treasury status after this session:
  - supplier create/update flow works again
  - payable create/update flow works again
  - payment-in-cash flow exists in UI and creates central cash movement
  - ECHEQ registration works again
  - disponibilidad snapshot and monthly close tests are green
  - a PDF demo guide can be regenerated from the markdown source

### Known Remaining Risks

- Monthly closing by `sucursal` still deserves a separate design pass if branch-specific treasury closings become mandatory.
- The source doc mixes immediate UI fixes with larger business capabilities; the backlog split into EP-08..EP-11 is an analytic decision, not an explicit grouping from the user.
- `P2` was interpreted as the current personal/users screen because the source document does not define that label.
- EP-08 review snapshot:
  - implemented: quick path principal enfocado en ingresos, egreso como acceso secundario, detalle minimo de movimientos, venta por rubro sin `producto`, arrastre auditado entre cajas de la misma sucursal incluso entre turnos o dias
  - reopened 2026-04-28: pending `US-8.13` to avoid mixing physical cash balance with card/QR/debit/credit/wallet/app sales in the caja dashboard
  - reopened scope expanded 2026-06-12 and then partially closed: `US-8.16`, `US-8.17` and `US-8.18` now implemented; pending `US-8.14` for audited corrections and `US-8.15` for explicit missing-caja control by turno/sucursal
  - guardrails: sigue bloqueado el cruce entre sucursales y el dominio rechaza arrastres fuera de la misma sucursal
  - key refs: `cashops/models.py`, `cashops/forms.py`, `cashops/services.py`, `cashops/views.py`, `templates/cashops/dashboard.html`, `templates/cashops/sucursal_list.html`
- EP-12 initial scope:
  - create `Empresa`, assign each `Sucursal` to one active company, add active-company selector, filter cashops/treasury/reports by active company, and clean global navigation with a Gerayse home link plus module dropdown
  - compatibility need: backfill or assisted migration from current `Sucursal.razon_social` text to `Empresa`
  - key risk: partial company filtering can leak or mix financial/cash data across companies
- EP-09 review snapshot after first slice:
  - implemented: `legajo` fuera del flujo operativo, vista minima de personal, busqueda operativa y `usuario fijo` con modelo, validacion, admin, persistencia y efecto en apertura de caja
  - key refs: `users/forms.py`, `users/views.py`, `templates/users/personal_list.html`, `users/tests.py`
  - admin evidence now also covers that `role` sigue visible y usable en Django admin para alta, busqueda y filtro
- EP-06 review snapshot:
  - done: matriz diaria de gestion, export CSV trazable, objetivos/alertas por rubro con vigencia, dashboard de seguimiento y diferencias/faltantes auditables
  - residual risk: el export es CSV operativo; no replica formato visual de Excel ni genera XLSX
  - key refs: `cashops/services.py`, `cashops/views.py`, `cashops/urls.py`, `templates/cashops/management_matrix.html`, `cashops/tests.py`
- EP-07 review snapshot:
  - done: compromisos especiales para impuestos, planes, requerimientos, adelantos, embargos y sueldos extraordinarios; autorizacion con efecto real sobre pagos; registro de capital/intereses y trazabilidad de sustento
  - residual risk: no hay integracion externa fiscal/contable ni liquidacion formal de sueldos; el alcance queda como control operativo interno sobre `CuentaPorPagar`
  - key refs: `treasury/models.py`, `treasury/forms.py`, `treasury/services.py`, `treasury/views.py`, `treasury/admin.py`, `treasury/migrations/0016_ep07_special_commitments.py`, `treasury/tests.py`
- EP-10 review snapshot after first slice:
  - done: dashboard financiero por periodo y sucursal, visibilidad de caja fuerte general, banco y total consolidado, buckets de vencimientos, lectura de acreditaciones pendientes, taxonomia dura de movimientos bancarios, carga diaria o agrupada de acreditaciones con guardrails de duplicado, rubros operativos en alta de movimientos bancarios, visibilidad post-alta y boton principal con etiqueta
  - closed again 2026-06-02 after completing `US-10.8`, `US-10.9`, and `US-10.10`
  - residual risk: la taxonomia nueva se apoya en `CategoriaCuentaPagar` como rubro operativo-financiero compartido; si negocio exige un maestro de rubros bancarios separado, eso seria una nueva capa de modelado y no un bug del slice actual
  - key refs: `treasury/models.py`, `treasury/forms.py`, `treasury/services.py`, `treasury/views.py`, `treasury/migrations/0012_acreditaciontarjeta_modo_registro_and_more.py`, `treasury/tests.py`
- EP-11 review snapshot after third slice:
  - done: rentabilidad visible por sucursal y periodo en dashboard de tesoreria, vista economica consolidada por rango, resultado economico, margen, deuda del periodo, detalle por rubro y comparacion objetivo vs real
  - foundation done: `CuentaPorPagar.periodo_referencia` y mapping `CategoriaCuentaPagar -> RubroOperativo`
  - second slice done: `ObjetivoRubroEconomico` agrega objetivos vigentes por rubro con alcance global o por sucursal, y el dashboard muestra objetivo parametrizado, real comparado y desvio
  - third slice done: deuda nueva/editada exige categoria con rubro operativo, categorias activas exigen rubro, filtros/listados/admin muestran rubro, y deuda legacy sin rubro queda visible como pendiente de migracion pero fuera de la lectura economica consolidada
  - residual risk: no se hizo constraint DB `NOT NULL` sobre `CategoriaCuentaPagar.rubro_operativo`; fue intencional para no cortar deuda legacy ni pagos historicos
  - key refs: `treasury/models.py`, `treasury/forms.py`, `treasury/services.py`, `treasury/views.py`, `treasury/admin.py`, `templates/treasury/dashboard.html`, `treasury/tests.py`, `treasury/tests_ep05.py`
- EP-08 current slice 2026-06-23:
  - user requested edit/delete for already closed cajas because operators sometimes load movements incorrectly
  - decision: implement correction/anulacion of closed-caja movements with audit trail and recalculated cierre/control totals; do not hard-delete caja or movement rows
  - permission to add: user/role assignable write permission for closed-caja corrections, separate from regular caja operation
  - implemented: `cashops_closed_fix` permission, edit/anular buttons on closed box detail, `MovimientoCaja.estado`, `MovimientoCajaCorreccion`, recalculated `CierreCaja` expected/difference and operational control snapshots
  - guardrail: apertura, transferencias and cierre auto-ajustes are not editable through this correction button; they need a specific circuit if business asks
  - key refs: `cashops/models.py`, `cashops/services.py`, `cashops/forms.py`, `cashops/views.py`, `cashops/urls.py`, `templates/cashops/partials/movement_list.html`, `users/models.py`, `users/views.py`
  - evidence: `py -3.14 -m compileall users cashops`; `py -3.14 manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests users.tests -v 1` => 120 OK; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected
- Company access rule 2026-06-23:
  - user corrected the access rule: empty `empresas_permitidas` means no company access, never all companies.
  - behavior: users without marked companies get no available/active companies and no company-scoped caja/treasury data; users with marked companies default to all explicitly allowed companies when no session filter exists.
  - guardrail: `empresa_principal` must be included in `empresas_permitidas`; stale session company ids are ignored unless explicitly allowed.
  - compatibility decision: legacy/global rows without branch/company can remain visible only when the user has at least one explicitly allowed company; users with zero companies see none.
  - files touched: `core/context_processors.py`, `cashops/views.py`, `cashops/forms.py`, `cashops/services.py`, `treasury/views.py`, `treasury/forms.py`, `treasury/services.py`, `users/forms.py`, `templates/users/user_detail.html`, plus focused tests in `core/tests.py`, `users/tests.py`, `cashops/tests.py`, `treasury/tests.py`.
  - evidence: `py -3.14 -m compileall core users cashops treasury`; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected; `py -3.14 manage.py test core.tests users.tests cashops.tests.EP12EmpresasTests cashops.tests.CashopsViewTests treasury.tests.TreasuryViewTests -v 1` => 130 OK.
- Closed-box movement submit fix 2026-06-23:
  - user reported the delete confirmation stayed on the same screen and did not advance.
  - cause: closed-box edit/delete views returned a normal redirect to an HTMX form submit, so the browser could keep the interaction inside the form target instead of navigating back to box detail.
  - fix: successful edit/delete now returns `HX-Redirect` for HTMX requests and normal `redirect()` for non-HTMX requests; invalid submissions still render the form partial.
  - follow-up fix: edit/delete links now carry a safe `next` URL so confirmation returns to the exact previous screen/filter, and success messages identify the caja and movement, e.g. `Caja #X: movimiento #Y eliminado correctamente.`
  - final hardening: closed-box edit/delete confirmation forms disable `hx-post` and use plain POST with hidden `next`, so production does not depend on HTMX/CDN behavior for critical deletion confirmation.
  - files touched: `cashops/views.py`, `cashops/tests.py`, `templates/cashops/partials/form_card.html`.
  - evidence: `py -3.14 manage.py test cashops.tests.CashopsViewTests.test_closed_box_movement_delete_confirmation_uses_plain_post cashops.tests.CashopsViewTests.test_closed_box_movement_delete_view_requires_specific_permission cashops.tests.CashopsViewTests.test_closed_box_movement_delete_view_annuls_movement cashops.tests.CashopsViewTests.test_closed_box_movement_delete_view_redirects_htmx_to_box_detail cashops.tests.CashopsViewTests.test_closed_box_movement_edit_view_updates_movement -v 2` => 5 OK; `py -3.14 -m compileall cashops` => OK; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected.
- Whole-box edit/delete 2026-06-24:
  - user clarified they meant edit/delete complete cajas from `Seguimiento`, not only individual movements inside a caja.
  - implemented `Caja.Estado.ANULADA` and `CajaCorreccion` audit log; deleting a caja is logical annulment, not physical delete.
  - behavior: tracking cards with `cashops_closed_fix` permission show `Editar` and `Eliminar`; editing can correct responsible user, branch, shift, operational date and initial cash with mandatory reason; deleting annuls the caja and all registered movements, resolves box alerts, hides it from normal tracking and excludes it from period totals.
  - guardrail: all whole-box edits/deletes require the same specific closed-box correction permission and keep a reason/user/timestamp audit trail.
  - files touched: `cashops/models.py`, `cashops/forms.py`, `cashops/services.py`, `cashops/views.py`, `cashops/urls.py`, `templates/cashops/box_tracking.html`, `templates/cashops/partials/form_card.html`, `cashops/tests.py`, migration `cashops/0020_alter_caja_estado_cajacorreccion.py`.
  - evidence: `py -3.14 manage.py test cashops.tests.CashopsServiceTests cashops.tests.CashopsViewTests -v 1` => 88 OK; `py -3.14 -m compileall cashops` => OK; `py -3.14 manage.py makemigrations --check --dry-run` => no changes detected.
- Pull 2026-06-30:
  - `git pull --ff-only` updated `main` from `1fb3fe9` to `786ff8c`; remote added agent docs/protocol files and changes in `cashops`, `treasury`, templates, tests and `context.md`.
  - No app tests run; this task only synchronized the local branch.
- Dashboard expense clarification 2026-06-30:
  - User reported that `Egresos caja fuerte` and `Gasto tesoreria` look inconsistent, and that the economic view still misses expenses.
  - Decision: do not make economic totals subtract all central-cash outflows blindly because that would mix payments/deposits/adjustments with period expenses and can double-count payable debt.
  - Behavior changed: dashboard now labels total central-cash outflows as `Salidas caja fuerte`, adds `Gastos caja fuerte` for `EGRESO_ADMIN`, keeps `Gasto tesoreria` as economic expenses already imputed by rubro/sucursal/period, and shows `Gasto sin imputar` when treasury expenses are missing those fields.
  - User-facing impact: administration can see why `Salidas caja fuerte` may be higher than `Gasto tesoreria`, and can identify expenses that must be completed before entering economic/rubro totals.
  - Files touched: `treasury/services.py`, `templates/treasury/dashboard.html`, `treasury/tests.py`, `context.md`.
  - Evidence: focused 3-test regression OK; `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests -v 1` with `PYTHONPATH=.venv\Lib\site-packages` => 79 OK; `python -m compileall treasury` with `PYTHONPATH=.venv\Lib\site-packages` => OK.
  - Environment note: `.venv\Scripts\python.exe` points to missing `C:\Python312\python.exe`; used global Python 3.14 with venv `site-packages`.

## Useful Commands

- Focused treasury tests:
  - `python manage.py test treasury.tests.TreasuryServiceTests treasury.tests.TreasuryViewTests treasury.tests_ep05 -v 2`
- Non-treasury regression scan:
  - `python manage.py test cashops.tests cashops.tests_commands cashops.test_migration_safety users.tests core.tests -v 1`
- Quick enum check:
  - `python manage.py shell -c "from treasury.models import PagoTesoreria; print([x for x,_ in PagoTesoreria.EstadoBancario.choices])"`
- Regenerate the demo PDF:
  - `python docs/generate_demo_manual_pdf.py`

## Next Steps

- Clean `treasury/views.py` imports and encoded labels when there is time for non-demo refactor work.
- Decide whether `CuentaBancaria` should be renamed at UI level to reflect internal-control usage more clearly.
- Revisit branch-specific treasury closing if the operation requires separate monthly closure per `sucursal`.
- If demo scope remains internal-control only, keep bank reconciliation/accreditation out of the presentation path.
- Use `analista-funcional-backlog` for new backlog work under `docs/epics` so future epics keep the same structure and numbering rules.
- Use the specialist mapping now documented in `docs/epics/README.md`:
  - `tesoreria-financiera-consolidada` for `EP-03`, `EP-04`, `EP-05` and `EP-10`
  - `control-gestion-rentabilidad` for `EP-06`, `EP-07` and `EP-11`
  - `caja-sucursales-operativa` for `EP-08`
  - `usuarios-operativos-admin` for `EP-09`
- Use `testing-riguroso-extremo` when a slice changes business rules, money, permissions, migrations, commands, or when a story should not be marked done without hard test evidence.
- Next EP-06 candidates in order:
  - `EP-06` quedo funcionalmente cerrado; posible mejora futura: export XLSX con formato similar a la matriz original si negocio lo pide
- Next EP-08 candidates in order:
  - implementar `US-8.14` para correccion auditada de ventas, importes y egresos ya cargados
  - implementar `US-8.15` para marcar explicitamente cajas faltantes esperadas por turno/sucursal, no solo las ya cargadas
- Next EP-07 candidates in order:
  - `EP-07` quedo funcionalmente cerrado; posibles mejoras futuras: integracion fiscal externa, documentos adjuntos formales y circuito especifico de liquidacion de sueldos
- Next EP-10 candidates in order:
  - EP-10 is closed again after `US-10.8`, `US-10.9`, and `US-10.10`.
  - If production confirms "Coca" means a different selector than account branch, expense branch or active company context, add a new follow-up story before changing filters again.
- Next EP-11 candidates in order:
  - `EP-11` quedo funcionalmente cerrada otra vez tras `US-11.7`.
  - reevaluar si hace falta un comando de migracion asistida para categorias legacy sin rubro si negocio quiere limpiar historicos

### Treasury Economic Unmapped Bank Debit Fix 2026-07-02

- User reported that `Situacion economica` showed a large `Gasto sin imputar` while `Libro de Efectivo Central` had no pending imputation rows; this inflated the apparent margin because generic bank debits were being counted as pending treasury expenses.
- Behavior changed: bank debits created through `Registrar egreso` now use explicit origin `EGRESO_TESORERIA`; economic snapshots only treat explicit treasury bank expenses, plus legacy complete manual bank expenses with rubro/sucursal/periodo, as treasury expenses.
- Incomplete generic manual bank debits are no longer counted as `Gasto sin imputar`; pending bank treasury expenses are limited to explicit `EGRESO_TESORERIA` records missing imputation data.
- `register_egreso_tesoreria()` now validates rubro, sucursal and periodo at service level before creating either cash-central or bank expenses.
- Compatibility: complete legacy bank expenses created before `EGRESO_TESORERIA` remain included in `Gasto tesoreria`; incomplete manual bank movements remain bank ledger movements but no longer pollute the economic pending-imputation alert.
- Files touched: `treasury/models.py`, `treasury/services.py`, `treasury/tests.py`, `treasury/migrations/0021_bank_treasury_expense_origin.py`, `context.md`.
- Evidence: focused economic/service/view tests OK; `TreasuryServiceTests` 48 OK; `TreasuryViewTests` 35 OK; `treasury.tests_ep05` 8 OK; `makemigrations --check --dry-run` no changes detected; `compileall treasury` OK. Commands emitted an environment warning from `sitecustomize` about missing PIL `_imaging`, but Django checks/tests completed successfully.

### EP-13 Deuda sobre caja cerrada 2026-07-22

- Pedido (video administradora): los cajeros deben poder cargar el "gasto como deuda" aunque la caja este CERRADA (backfill de julio y dia a dia), con fecha de factura, solo de su sucursal. Ella (admin) ya ve todas las sucursales y filtra por proveedor en Cuentas por Pagar (sin cambios).
- Opcion: OPTIMA. Regla en servicio, permiso reutilizable, no toca efectivo, tests proporcionales.
- Cambio:
  - Nuevo permiso por accion `CASHOPS_DEBT_CLOSED` ("Cargar deuda en caja cerrada"), asignable/removible por rol o por usuario (igual patron que `CASHOPS_VALIDATE`). Agregado a `PermissionModule` y a `PERMISSION_MODULE_META` (UI de usuarios).
  - `register_box_expense_debt` admite caja CERRADA solo si `permitir_caja_cerrada=True` (la vista lo deriva de `can_load_debt_on_closed_box`); nunca ANULADA. Nuevo helper `_lock_box_for_debt` mantiene `select_for_update` + `ensure_can_operate_box` (caja propia).
  - Nuevo campo de form `fecha_factura` (DateInput ISO); define `fecha_emision` y `periodo_referencia`; si no viene, usa `caja.fecha_operativa` (compat con llamadas viejas).
  - Boton "Cargar deuda" en el dashboard, rama caja cerrada, gateado por `request.user.can_load_debt_on_closed_box`.
- Salvaguardas: sin el permiso, la caja cerrada sigue bloqueada ("La caja esta cerrada."); NUNCA se agregan movimientos de efectivo a caja cerrada (solo la deuda, que no crea `MovimientoCaja`); no reabre la caja, no toca su efectivo ni su `validacion_estado`; scope a la caja propia del cajero; auditado (`creado_por`).
- Datos: `users/migrations/0013_alter_rolepermission_module_and_more.py` es solo `AlterField` de `choices` (no toca datos). Deudas ya cargadas quedan intactas. `migrate` local aplicado sin cambios de schema.
- Archivos: `users/models.py`, `users/views.py`, `cashops/permissions.py`, `cashops/services.py`, `cashops/forms.py`, `cashops/views.py`, `templates/cashops/dashboard.html`, `users/migrations/0013_*`, `cashops/tests.py`, `users/tests.py`, `context.md`.
- Tests: 7 casos nuevos en `EP13BoxExpenseDebtTests` (bloqueo sin permiso, alta con permiso sin tocar la caja, ANULADA rechazada, efectivo aun bloqueado, fecha_factura->emision/periodo, vistas con/sin permiso) -> 17/17; ajuste `users` conteo modulos 6->7; suite completa 342 verde; `makemigrations --check` sin cambios; `compileall` OK.
- Pendiente operativo: la admin asigna el permiso a los cajeros para el backfill de julio y lo quita despues (Config -> Usuarios). Para clasificar (ej "cerveza") el cliente crea Rubro (permiso Config) + CategoriaCuentaPagar (permiso Tesoreria). OJO: el cajero solo carga sobre SUS propias cajas cerradas (`usuario_id`); si una caja de julio la abrio otro responsable, ese cajero no la vera.

### EP-13 Deuda: elegir sucursal (multi-sucursal por usuario) 2026-07-22

- Pedido (audio admin ARMADI SRL): la cajera Belen Marsengo (base Belgrano) tambien recibe proveedores de "Oveja Negra" (panaderia cargada como sucursal aparte, misma empresa). En "gasto como deuda" el form la ataba a su sucursal y no la dejaba elegir Oveja Negra. Pedido: que ESE usuario pueda elegir entre Estacion Belgrano y Oveja Negra. (Contradice la regla original "no puede elegir otra": ahora es opt-in por usuario.)
- Opcion: OPTIMA. Lista explicita por usuario (respeta "no todas"), regla en servicio, sin tocar el modelo de sucursales.
- Cambio:
  - `users.User.sucursales_deuda` (M2M a `cashops.Sucursal`, blank) = sucursales EXTRA (ademas de la base) donde el usuario puede imputar deuda. Metodo `User.sucursales_para_deuda()` = base + extras, activas.
  - `GastoComoDeudaForm`: campo opcional `sucursal`; el selector SOLO aparece si el usuario tiene >1 sucursal habilitada (si tiene 1, la deuda va a la de la caja, como antes).
  - `register_box_expense_debt(sucursal=None)`: si se elige otra, valida que este en `sucursales_para_deuda()` del actor Y misma empresa que la caja; si no, usa `caja.sucursal`. La deuda queda con `caja_origen` = la caja (Belgrano) pero `sucursal` = la elegida (imputacion economica correcta).
  - `PersonalForm` y `UserAccessForm` (users): nuevo campo `sucursales_deuda` (checkbox multiple) para que la admin lo asigne. Se renderiza solo (form.visible_fields).
- Datos: `users/migrations/0014_user_sucursales_deuda.py` agrega tabla M2M (aditiva, no toca datos). Deudas y usuarios existentes intactos.
- Archivos: `users/models.py`, `users/forms.py`, `cashops/forms.py`, `cashops/services.py`, `cashops/views.py`, `users/migrations/0014_*`, `cashops/tests.py`, `context.md`.
- Tests: 6 casos nuevos en `EP13BoxExpenseDebtTests` (metodo del conjunto, imputa a extra, rechaza no-permitida, rechaza cross-empresa, vista con/sin selector) -> 23/23; suite completa verde.
- Workaround inmediato para el gasto puntual: la admin lo carga desde Tesoreria -> Cuentas por Pagar -> Nueva (ahi se elige cualquier sucursal, sin caja).
- Operativo: para habilitar a Belen, la admin va a Config -> Usuarios (o ficha de acceso), y en "Sucursales adicionales para cargar deuda" tilda Oveja Negra.

### EP-13 Deuda: elegir RUBRO en vez de "categoria del gasto" 2026-07-23

- Pedido (audio admin): en "gasto como deuda" el form pedia proveedor + "Categoria del gasto" (concepto de treasury) que confunde; quieren que pida proveedor + RUBRO (los rubros que ellos manejan).
- Opcion: OPTIMA. El cajero elige un RubroOperativo; por debajo se mapea a una CategoriaCuentaPagar (reusa la activa del rubro, o crea una canonica). El modelo de deuda sigue guardando `categoria` y el economico imputa por rubro igual que antes.
- Cambio:
  - `GastoComoDeudaForm`: campo `categoria` (CategoriaCuentaPagar) -> `rubro` (RubroOperativo activo, no-sistema).
  - `treasury.services.get_or_create_payable_category_for_rubro(rubro, actor)`: reusa la categoria activa del rubro o la crea con `_save_instance` (SIN el gate `_require_actor`/ensure_treasury_admin de create_payable_category: el cajero no gestiona tesoreria, es artefacto interno del alta de deuda).
  - `register_box_expense_debt`: acepta `rubro=` ademas de `categoria=` (compat); si no viene categoria, la resuelve del rubro dentro del atomic.
  - Vista pasa `rubro=form.cleaned_data["rubro"]`.
- Datos: SIN migracion (no cambia modelos). Deudas existentes intactas. Puede crear una CategoriaCuentaPagar "sombra" por rubro (reusa si ya existe una activa).
- Archivos: `cashops/forms.py`, `cashops/services.py`, `cashops/views.py`, `treasury/services.py`, `cashops/tests.py`, `context.md`.
- Tests: 3 nuevos en EP13BoxExpenseDebtTests (servicio acepta rubro y mapea; vista pide rubro y ya no "Categoria del gasto"; rubro sin categoria crea una) -> 26/26; suite completa 354 verde.

### EP-13 Multi-caja: regla de caja abierta por FECHA 2026-07-23

- Pedido: durante el backfill de julio los cajeros se trababan porque solo podian tener UNA caja abierta por (usuario, turno, sucursal); necesitaban abrir varios dias a la vez. Pidieron poder tener varias abiertas de forma reversible.
- Opcion elegida: **B (regla por fecha)**, sobre el toggle con flag. OPTIMA: resuelve el backfill (varias fechas abiertas a la vez), sigue impidiendo duplicar el MISMO dia, no necesita flag ni acordarse de revertir, y en el uso normal (una fecha por vez) se comporta como "una sola caja". Mantiene los tests existentes.
- Verificado antes de tocar (workflow de impacto, wf_30446823): NADA revienta con varias cajas abiertas — no hay MultipleObjectsReturned, todo es box-pk-driven (`_get_box_for_request`), los listados iteran, y el auto-redirect del dashboard esta guardado con `count()==1`. La regla vivia en 3 lugares acoplados.
- Cambio:
  - `Caja.Meta` constraint: `unique_open_box_by_user_turn_branch` (usuario,turno,sucursal) -> `unique_open_box_by_user_turn_branch_date` (+ fecha_operativa), condicion estado=ABIERTA. Migracion `cashops/0022` (RemoveConstraint + AddConstraint, reversible).
  - guard de `open_box` (services.py): agrega fecha_operativa al `.exists()`; mensaje "...en este turno, sucursal y fecha."
  - guard de `update_box_metadata` (services.py): idem + fecha_operativa; mensaje "...responsable, sucursal, turno y fecha."
  - `dashboard.html`: las etiquetas de cajas abiertas ahora muestran turno + fecha (antes dos cajas que diferian solo por fecha se veian identicas).
  - comando `cajas_abiertas`: copy actualizado (regla por fecha).
- Datos: migracion `0022` segura — la constraint vieja ya garantizaba 0 duplicados por (usuario,turno,sucursal), asi que la nueva (con fecha) tampoco tiene duplicados y AddConstraint no falla. Reversibilidad: re-imponer la constraint vieja fallaria si en ese momento hubiera 2+ cajas ABIERTA del mismo (usuario,turno,sucursal); habria que cerrar/deduplicar antes (como hizo 0011).
- Archivos: `cashops/models.py`, `cashops/services.py` (2 guards), `cashops/migrations/0022_*`, `templates/cashops/dashboard.html`, `cashops/management/commands/cajas_abiertas.py`, `cashops/tests.py`, `context.md`.
- Tests: nuevo `test_open_box_allows_different_date_same_user_turn_branch` (otra fecha permitida, misma fecha rechazada); los tests de duplicado (misma fecha) siguen verdes; `cashops.tests_commands` 13/13.

### Permiso configurable "Eliminar movimientos de caja" 2026-07-23

- Pedido (audio admin): entra a una caja -> editar -> "ver composicion de la caja" -> ve todos los movimientos; las chicas cargan gastos de mas y quiere poder borrar los errores sin recargar todo. Pidio ademas que sea un permiso configurable asignable "al que yo quiera".
- Decision de alcance (confirmada con el usuario): borrar tanto movimientos en efectivo (MovimientoCaja) COMO gasto-como-deuda (CuentaPorPagar), en cajas ABIERTAS y CERRADAS. Borrado = anulacion auditada (soft-delete), NUNCA hard-delete (filosofia del repo).
- Hallazgo clave del mapeo (workflow wf_16cd80b8): la maquinaria de anulacion de movimiento YA existia pero solo para cajas CERRADAS bajo `CASHOPS_CLOSED_FIX` (`annul_closed_box_movement`); no habia camino para cajas abiertas ni para deudas puntuales. El motor de saldo (`Caja.saldo_esperado`) y los agregados economicos ya filtran estado=REGISTRADO/no-ANULADA, asi que anular revierte solo.
- Slice 1 (permiso): nuevo `PermissionModule.CASHOPS_MOV_DELETE` ("Eliminar movimientos de caja", value `cashops_mov_del`, 15<=20 chars) + `User.can_delete_box_movement()` + entrada en `PERMISSION_MODULE_META` (users/views) + helpers `can_delete_box_movement`/`can_delete_movement_in_box`/`ensure_delete_movement_in_box` en `cashops/permissions.py`. `can_delete_movement_in_box` = permiso nuevo (cualquier caja) OR compat closed-fix (solo cerradas). Migracion `users/0015` (AlterField choices en RolePermission+UserPermission, sin data migration; default OFF salvo ADMIN/superuser).
- Slice 2 (movimiento efectivo): servicio `annul_box_movement` (abiertas+cerradas): valida con `_validate_box_movement_for_deletion` (caja no ANULADA, mov REGISTRADO, tipo no en CLOSED_BOX_CORRECTION_BLOCKED_TYPES -> transferencias/apertura/ajuste bloqueados), crea `MovimientoCajaCorreccion(ANULACION)`, estado=ANULADO+auditoria, y bifurca: caja CERRADA -> `_recalculate_closed_box_after_correction`; ABIERTA -> `resync_operational_control_for_caja` (no hay CierreCaja, no revienta). Renombre: vista/ruta/servicio `closed_box_movement_delete*` -> `box_movement_delete*` (el EDIT sigue closed-fix, intacto). Composicion (`movement_list.html`): boton Editar bajo `can_fix_closed_box`, Eliminar bajo `can_delete`. Aislamiento empresa/sucursal via `_get_box_for_request` en la vista.
- Slice 3 (gasto-como-deuda): servicio `annul_box_originated_debt` (soft-delete de CuentaPorPagar: estado ANULADA, saldo 0, motivo/quien/cuando; bloquea si hay pagos REGISTRADO -> resolver en tesoreria primero). Se extrajo `_apply_debt_annulment` compartido con `annul_box` (evita duplicar la formula de anulacion de deuda; annul_box sigue verde). En el timeline el evento GASTO_DEUDA lleva `debt_id`+`debt_active`; la vista arma `delete_url` a `box_debt_delete` cuando hay permiso; boton en el historial (`box_detail.html`). NO usa `treasury.annul_payable` (tiene gate treasury-admin via `_require_actor`); replica el patron inline de annul_box, gateado por el permiso de caja.
- Datos: solo migracion `users/0015` (choices). No toca datos existentes.
- Archivos: `users/models.py`, `users/views.py`, `users/migrations/0015_*`, `users/tests.py`, `cashops/permissions.py`, `cashops/services.py`, `cashops/views.py`, `cashops/urls.py`, `templates/cashops/partials/movement_list.html`, `templates/cashops/box_detail.html`, `cashops/tests.py`, `context.md`.
- Tests: users +1 clase `MovementDeletePermissionTests` (4) + conteo modulos 7->8; cashops +3 servicio movimiento, +4 vista movimiento (abierta/permiso/aislamiento), +3 servicio deuda, +4 vista deuda. Renombrados los tests de delete de caja cerrada (siguen verdes por la logica OR).

### Cierre de los pendientes cosmeticos de la auditoria + resolver alertas 2026-07-31

Se cerraron los 4 cosmeticos que quedaban de la auditoria del 29/07 y el bug de
resolver alertas a mano.

- RESOLVER ALERTAS (era un 500 esperando): `resolve_alert` usaba `AlertaOperativa`
  sin tenerlo importado a nivel de modulo (el unico import vivia dentro de
  `reset_operational_data`) -> NameError al entrar. Se agrego al import de
  `cashops/views.py` y se saco el import local que quedo redundante. Ademas la ruta
  no estaba enlazada en NINGUN template: se agrego el boton "Marcar como resuelta"
  en `alert_panel.html`, gateado por `puede_resolver_alertas`
  (= `request.user.is_cashops_admin()`), porque el panel se abre con Configuracion en
  LECTURA pero resolver es escritura. Y se limito la vista a POST con
  `@require_http_methods(["POST"])`: antes un GET alcanzaba para cerrar una alerta.
  POR QUE IMPORTA: las alertas de DIFERENCIA GRAVE nacen de un cierre concreto y no
  se auto-resuelven nunca (solo las de RUBRO EXCEDIDO se resuelven y reabren solas),
  asi que sin esto quedaban en el panel para siempre.
- TYPO: "conciliacion de de ventas" -> "conciliación de ventas"
  (`reconciliation_page.html`).
- BARRA HARDCODEADA: la distribucion efectivo/banco de Disponibilidades estaba fija
  en 40%/60%, o sea dibujaba una proporcion inventada. Ahora usa `{% widthratio %}`
  sobre `saldo_final_efectivo` y `total_bancos_final` contra `total_consolidado`, y
  solo se dibuja si el total y las dos partes son positivos (con banco negativo la
  proporcion no tiene sentido visual). Verificado en la demo: 97% / 3%, que coincide
  con $244.834.600 de efectivo contra $7.193.000 de banco.
- VARIABLES CSS INEXISTENTES en `disponibilidades_report.html`: `var(--transition)`,
  `var(--success)` y `var(--gradient-primary)` no estan definidas en ningun layout,
  por eso el encabezado se veia gris roto. Reemplazadas por las del tema
  (`--accent`, `--forest-deep`, `--accent-soft`).
- LINKS MUERTOS en `templates/base.html`: la barra lateral y la barra inferior movil
  apuntaban a `#acciones`, `#movimientos` y `#cierre`, anclas que no existen en
  ninguna pagina que use ese layout. Importa porque ese layout lo usa
  `password_change_required.html`, que SI ve un usuario autenticado (la landing y el
  login redirigen al autenticado, esa pantalla no). Se dejo un solo link "Ir al
  sistema" y se elimino la barra movil completa: las pantallas de operacion tienen su
  propia navegacion en cashops/layout.html y treasury/layout.html.
- Tests: `ResolveAlertViewTests` en cashops/tests.py (4: admin resuelve, GET da 405,
  operador sin Configuracion da 403, y el boton aparece solo para quien puede
  escribir config, usando un UserPermission de solo lectura).
- Suite: 435 -> 439 tests, todos en verde.
- PENDIENTE DE DATOS DE DEMO (no de producto): la base de demo quedo con 188 alertas
  de RUBRO_EXCEDIDO sin resolver porque el sembrado puso limites de 6% y 4% en
  Mantenimiento y Limpieza. El motor de alertas funciona bien, pero para una reunion
  comercial conviene subir esos limites en `Demo/sembrar-demo.py` y regenerar.

### URGENTE 1 de la auditoria: el pago ahora SI baja el saldo del banco 2026-07-31

Hallazgo de la auditoria del 29/07: `register_payment` generaba movimiento de
disponibilidad SOLO para EFECTIVO (caja fuerte). Transferencia, cheque y ECHEQ
bajaban `saldo_pendiente` de la deuda pero NO tocaban el banco, asi que el saldo
bancario quedaba inflado y el KPI "Banco menos deuda pendiente" era
sistematicamente OPTIMISTA: la deuda bajaba y el banco no. Urgente porque se
acababa de entregar "pagar por proveedor" para atacar los $497M y pagan casi todo
por transferencia: cada pago agrandaba el error.

- `_create_bank_movement_for_payment` (treasury/services.py): crea el DEBITO con
  `origen=PAGO_TESORERIA` heredando proveedor, categoria, rubro, sucursal y periodo
  de la deuda pagada (misma herencia que ya hacia `link_payment_to_bank_movement`),
  y marca el pago `estado_bancario=IMPACTADO`. La clase sale de
  `_infer_bank_movement_class`: TRANSFERENCIA_TERCEROS / CHEQUE / ECHEQ.
- Se llama en `register_payment` como rama `elif bank_account is not None` del if de
  EFECTIVO. ORDEN CRITICO: va ANTES de `_recalculate_payable_locked`, porque una vez
  que la deuda queda PAGADA el `clean()` de PagoTesoreria rechaza cualquier
  re-guardado del pago ("La cuenta por pagar ya esta cancelada") y el save de
  estado_bancario explotaria. El test de pago total cubre esa dependencia.
- SALIDA SEGURA: si la deuda no tiene rubro + sucursal + periodo, NO se crea el
  debito (el clean del modelo lo exigiria) y el pago se registra igual con
  estado_bancario PENDIENTE. Preferimos no bloquear una cobranza por un dato de
  catalogo faltante. En produccion las 694 deudas nacen de cajas y tienen los tres
  datos, asi que el caso normal queda cubierto.
- `generado_por_pago` (BooleanField, migracion `treasury/0029`, aditiva sin
  backfill): distingue el debito que genero el sistema del que alguien cargo a mano
  y despues vinculo. Cambia la ANULACION del pago:
  * generado por el sistema -> el debito se ANULA (nunca existio en el banco; si
    quedara vigente como MANUAL inflaria el egreso y contaria el gasto DOS VECES,
    porque la deuda ya lo conto al cargarse y un debito MANUAL cuenta por si mismo).
  * cargado a mano y vinculado -> se libera a MANUAL sin anular, como antes: esa
    plata SI salio del banco y borrarla es decision de la persona.
  Los historicos quedan en False = comportamiento previo intacto.
- Se desvincula siempre antes de anular: el `clean()` de MovimientoBancario exige
  pago REGISTRADO cuando hay pago vinculado, sin exencion para el movimiento anulado.
- PROBADO EN LA BASE DEMO (pago de $180.000): banco 31.873.000 -> 31.693.000 y
  deuda 109.360.000 -> 109.180.000, con la COBERTURA IGUAL en -77.487.000. Antes
  solo bajaba la deuda y la cobertura "mejoraba" $180.000 sin que saliera un peso.
  Al anular, los tres numeros volvieron exactos al original.
- Tests: `treasury/tests_bank_impact.py` (7 nuevos: transferencia crea el debito con
  imputacion heredada, cheque/ECHEQ con su clase, efectivo intacto, deuda sin
  sucursal no bloquea el pago, banco+cobertura reflejan el pago, anular anula el
  autogenerado, anular NO anula el cargado a mano). Helper
  `_discard_auto_generated_bank_movement` en TreasuryTestCase para los casos que
  ejercitan vincular a mano (pago_tesoreria es OneToOne y el pago ya trae el suyo).
  Se actualizo `test_transfer_payment_hits_financial_only_with_real_bank_movement`
  -> `..._hits_financial_when_paid_and_economic_counts_once`: documentaba el
  comportamiento viejo; su invariante real (el gasto no se cuenta dos veces en la
  lectura economica) se mantiene y sigue verde.
- BUG PREEXISTENTE ENCONTRADO, NO arreglado en este slice: "Vincular a pago" no
  funciona si la deuda quedo PAGADA, porque `link_payment_to_bank_movement`
  re-guarda el pago y el `clean()` de PagoTesoreria lo rechaza. Afecta a la salida
  manual del caso sin imputacion completa.
- Suite: 428 -> 435 tests, todos en verde.

### Suite 24x mas rapida + baja de codigo muerto en core 2026-07-29

Pregunta del usuario: "es necesario 430 tests o podriamos sacar algunos?". Se
midio antes de opinar y la respuesta fue NO sacar tests: el cuello de botella no
era la cantidad.

- DIAGNOSTICO: Django 5.2 hashea con PBKDF2 a 1.000.000 de iteraciones = 384 ms
  por hash (medido). Cada setUp crea 3-5 usuarios y corre una vez por test, asi
  que 430 tests x ~4 usuarios x 384 ms ~= 660 s, contra los 570 s que tardaba la
  suite: practicamente TODO el tiempo era hasheo, no tests.
- FIX (`config/settings.py`): `if RUNNING_TESTS: PASSWORD_HASHERS = [MD5, PBKDF2]`.
  Se reusa el flag `RUNNING_TESTS` que ya existia (mismo que exime la guarda de
  SECRET_KEY), asi corre rapido en local y en CI sin `--settings` ni tocar el
  workflow. PBKDF2 queda segundo para poder VERIFICAR hashes fuertes.
  Verificado: sin "test" en argv el hasher sigue siendo PBKDF2 (produccion intacta).
  MEDIDO: suite 570 s -> 23,5 s (24x). CashopsViewTests 97,8 s -> 3,6 s.
- Comparacion que justifica la decision: borrar 100 tests (un cuarto de la
  cobertura) habria ahorrado ~130 s y dejado la suite arriba de 7 minutos.
- BAJA DE CODIGO MUERTO (el unico test que si sobraba, por otra razon):
  `CoreShellFilesTests` (2 tests) solo verificaba que dos .html existieran y
  contuvieran un texto, sin ejercitar comportamiento, y encima FIJABA codigo
  muerto impidiendo borrarlo. Se elimino junto con lo que protegia:
  `core/views.py::dashboard` (60 lineas de datos inventados a mano, "Caja 04",
  "AR$ 248.500"), la linea `home = dashboard` que quedaba sobrescrita dos lineas
  despues por `home = public_home`, `core/urls.py` (definia core:dashboard pero
  config/urls.py nunca incluyo core.urls: nadie lo referenciaba, verificado por
  grep), y 3 plantillas: `core/templates/core/dashboard.html` (solo la renderizaba
  la vista muerta) mas `core/templates/base.html` y
  `core/templates/registration/login.html`, que estaban TAPADAS por las de
  `templates/` (verificado con el loader real de Django antes de borrar).
  Queda vivo `core/templates/core/home.html`, que es la landing publica.
  Post-borrado verificado: las 3 plantillas vivas resuelven al mismo archivo que
  antes, y landing (/), login (/login/) y el ingreso de un cajero dan 200.
- Suite: 430 -> 428 tests, todos en verde.

### "Cobro en efectivo" reservado a administracion 2026-07-29

Pedido de la administracion por WhatsApp ("Podes borrarle esta opcion a los
chicos... deberian cargar todo en una venta nomas"). El motivo real: `box_income`
(`register_cash_income`) es el UNICO ingreso que entra sin rubro (categoria de
texto libre), asi que esa plata no cae en ningun rubro del analisis economico.

- `cashops/permissions.py`: `can_register_cash_income(user)` = `is_cashops_admin`
  (CONFIG write) + `ensure_cash_income`. La politica vive SOLO ahi: si despues se
  quiere asignar por usuario, se reemplaza por un PermissionModule propio y no hay
  que tocar vistas ni templates.
- `cashops/views.py`: `register_cash_income_view` suma `_require_cash_income`
  DESPUES de `_require_cashops_write` (403 por URL directa, no alcanza con ocultar
  el boton); el dashboard expone `can_register_cash_income` al contexto.
- `templates/cashops/dashboard.html`: la tarjeta va dentro de
  `{% if can_register_cash_income %}`, y "Registrar venta" ahora dice
  "efectivo, tarjeta, QR, PedidosYa o transferencia" para que el cajero sepa por
  donde cargar el efectivo.
- CAMINO DE REEMPLAZO VERIFICADO: `VentaGeneralForm` ofrece todos los CanalIngreso
  activos, incluido `INGRESO_EFECTIVO` (`impacta_saldo_caja=True`), y
  `register_general_sale` exige rubro. O sea: el cajero sigue pudiendo cargar
  efectivo, mejor clasificado. Sin esto el cambio lo dejaria sin poder cobrar.
- ALCANCE: tambien lo pierde el ENCARGADO (no tiene CONFIG write). Es deliberado:
  el argumento del rubro obligatorio aplica igual. Si la admin lo quiere solo para
  cajeros, se cambia la condicion de `can_register_cash_income`.
- Tests (cashops/tests.py, CashopsViewTests): el test existente
  `test_cash_income_view_registers_income_and_redirects` pasa a correr como admin
  (antes operator); +4 nuevos: 403 para no-admin sin mover el saldo, tarjeta oculta
  para no-admin, visible para admin, y que el canal Efectivo de la venta sigue
  disponible para el operador con rubro imputado.
- `docs/manual-demo-camino-feliz.md`: paso 2.4 marcado como solo administracion.

### Separador de miles en toda la UI (USE_THOUSAND_SEPARATOR) 2026-07-29

Los importes se mostraban crudos ($275858100) en toda pantalla que no usara el filtro
`|money` (solo 3 plantillas lo usaban; 53 importes vivos quedaban sin formato). Fix:

- `config/settings.py`: `USE_THOUSAND_SEPARATOR = True`. Con `LANGUAGE_CODE=es-ar`
  todo int/float/Decimal renderizado por template sale "1.234.567,89". Los widgets de
  formulario, los args de `{% url %}` y el CSV (csv.writer de Python) NO se ven afectados.
- CONTRAPARTIDA: el setting tambien localiza ids/anios interpolados A MANO en
  href/value/querystring ("?box=1.234" rompe el link; `value="2.026"` rompia el form de
  CERRAR MES hoy mismo, no a futuro). Se blindaron con `{% load l10n %}` + `|unlocalize`
  los 26 casos funcionales + los "Caja #" visibles, en 13 templates: cashops
  dashboard/layout/alert_panel/box_tracking/box_validation_queue/box_detail/box_reject/
  management_matrix y treasury dashboard/layout/disponibilidades_report/selection_page/
  supplier_payment_batch. Mapeo exhaustivo por workflow (399 interpolaciones clasificadas,
  0 JS que parsee numeros del DOM, verificacion adversarial de cada funcional).
- `payment_list.html` y `bank_movement_list.html` tienen ids crudos pero son plantillas
  MUERTAS (ninguna vista las renderiza): no se tocaron a proposito.
- Red de regresion: `core/tests_localization.py` (9 tests) renderiza las pantallas clave
  con pks >= 1000 forzados y caza con regex cualquier numero con separador dentro de
  href/action/value; ademas asserts positivos de montos con separador y del
  `value="2026"` del form de cierre. Si un template nuevo interpola un id sin blindar,
  esto lo detecta antes del deploy.
- Regla para templates nuevos: todo id/pk/anio interpolado en un atributo o querystring
  lleva `|unlocalize`; los counts y porcentajes visibles se dejan localizar.

### Tesoreria: pedido de la administracion (pagos, mes cerrado y arreglos) 2026-07-29

Pedido de 5 puntos por WhatsApp. Clasificado con el usuario en MANTENIMIENTO (arreglos
de funciones ya existentes, sin cargo) vs FUNCIONALIDAD NUEVA. El punto de vincular
transferencias queda FUERA de main (ver `NOTA-FEATURE-OCULTA.md`).

- **Desglose de deuda (+400M)**: NO era bug de conteo. Comando `desglose_deuda` corrido
  en produccion: deuda viva = importe = devengado = $497.740.001 (694 deudas), 149
  anuladas bien excluidas, 0 sin sucursal, 0 arrastre viejo. El 100% son gastos cargados
  como deuda desde las cajas, sin ningun pago registrado, concentrados en SAVHA (46%) y
  sucursal VIVRE (92%). O sea: deuda real mal cargada, no error del sistema. Se entrego
  reporte PDF a tesoreria.
- **A1 mes cerrado**: `close_treasury_month` solo miraba `validacion_estado`
  PENDIENTE/RECHAZADA; una caja ABIERTA nace con NO_REQUERIDA (el estado se define al
  cerrar), asi que pasaba de largo y el mes congelaba un saldo que despues cambiaba.
  Ahora rechaza con mensaje propio. El cierre es GLOBAL (unique solo por mes, la
  sucursal nunca se escribe): NO filtrar por sucursal, daria siempre False.
- **A2 apertura en mes cerrado**: nuevo `treasury_month_is_closed()` en cashops/services
  (import perezoso `apps.get_model`, mismo patron que `_push_box_closure_to_central_cash`)
  + guard en `open_box` y en `update_box_metadata` (esta ultima permitia MOVER una caja a
  un mes cerrado; se bloquea solo si cambia de mes). Decision: reemplaza la tolerancia
  anterior; el re-fechado al dia de validacion queda como red de seguridad para datos
  LEGACY (se adapto `test_validation_after_month_close_redates_central_push` para
  construir ese estado salteando el servicio).
- **VALVULA**: no existia NINGUNA forma de reabrir un mes (ni vista, ni admin, ni
  comando), asi que A2 podia dejar la operacion trabada. Se registro
  `CierreMensualTesoreria` en el admin (saldos read-only, sin alta) para destildar
  "cerrado" en emergencia.
- **A4 fuga de empresa**: los 4 forms de pago ofrecian deudas y cuentas bancarias de
  TODAS las empresas (el listado de cuentas por pagar si filtraba). Nuevo helper
  `open_payables_queryset(empresa_ids)` + scope de cuenta bancaria, inyectado desde
  `_register_payment_view` (unico punto de instanciacion de los 4 forms).
- **B1+B2 pago por proveedor (NUEVO)**: pantalla nueva en dos pasos por GET (sin JS):
  elegir proveedor (solo los que tienen facturas impagas) -> tildar 1 o varias facturas
  con importe editable precargado en el saldo. Registra UN PagoTesoreria POR FACTURA (no
  se toca el esquema: sigue 1 pago -> 1 deuda, asi el recalculo de saldo, la guarda de
  sobrepago y el compromiso especial siguen valiendo). Atomico: si falla una linea no se
  registra ninguna. La referencia se sufija "(1/3)" por la unicidad
  (cuenta_bancaria, medio_pago, referencia). Solo TRANSFERENCIA y EFECTIVO: cheque/ECHEQ
  son instrumentos individuales. `form_card.html` acepta `form_method="get"` para el paso
  de seleccion. `PayableChoiceField` muestra el saldo en las pantallas viejas.
- **A3 pago anulado dejaba el movimiento bancario COLGADO**: apuntaba a un pago anulado
  con origen PAGO_TESORERIA, combinacion que su propio `clean()` rechaza (exige pago
  REGISTRADO) -> no se podia editar, ni eliminar, ni re-vincular, ni imputar; solo se
  arreglaba por shell. Nuevo `_release_bank_movement_from_annulled_payment`: lo devuelve
  a MANUAL conservando la imputacion y el proveedor, ANTES de flipear el pago (si no, el
  full_clean del movimiento falla). NO se anula el movimiento: el debito es real, la
  plata salio del banco; lo que se deshizo es su imputacion a esa deuda.
- **A5**: `build_supplier_history_snapshot.historical_total` no excluia ANULADA pero
  `historical_pending` si -> historial inflado e incoherente consigo mismo. Ahora ambos
  excluyen.
- **A6 etiquetas del dashboard (causa del susto del 400M)**: sin tocar ningun calculo.
  "Deuda pendiente" -> "Deuda pendiente (acumulada)" aclarando que es de toda la
  historia (las tarjetas vecinas si son del periodo); "Deuda del periodo" -> "Gasto en
  deuda del periodo" aclarando que suma el importe TOTAL incluidas las ya pagadas.
- **A7**: `build_treasury_dashboard_snapshot` era codigo muerto (importado en views, sin
  ningun call site en .py ni .html) y sin filtro de empresa: si alguien lo cableaba
  filtraba TODAS las empresas. Eliminado junto con su import.
- Ademas: el error del cierre mensual se mostraba como `['mensaje']`
  (`str(ValidationError)` es `repr(list)`); ahora sale limpio.

Archivos: `treasury/services.py`, `treasury/views.py`, `treasury/forms.py`,
`treasury/urls.py`, `treasury/admin.py`, `treasury/tests.py`,
`treasury/management/commands/desglose_deuda.py`, `treasury/tests_commands.py`,
`cashops/services.py`, `cashops/tests.py`,
`templates/treasury/supplier_payment_batch.html`,
`templates/treasury/partials/form_card.html`, `templates/treasury/dashboard.html`,
`NOTA-FEATURE-OCULTA.md`, `context.md`.

### Cartelito temporal de error en acciones HTMX 2026-07-22

- Pedido: un cajero tocaba "Abrir caja" y "no pasaba nada, ni un mensaje de error". Objetivo: cuando una accion no se puede completar, mostrar arriba un cartelito temporal con el motivo en lenguaje simple, para que la persona resuelva sola (ej: falta un campo) y solo si no puede, avise al encargado. Sin mensajes tecnicos.
- Causa raiz: los formularios se envian por HTMX (`hx-post` + `hx-target="#form-card"` + `hx-swap="outerHTML"`) y las vistas devuelven HTTP 400 cuando el form no valida o una regla de negocio lo rechaza (`open_box_view` y demas usan `status=400`). HTMX 1.9.12 NO intercambia respuestas 4xx por defecto y no habia handler `htmx:beforeSwap`, asi que el form re-renderizado (con el error adentro) se descartaba en silencio. Nota: por ser un 400 controlado, tampoco aparecia en logs de Railway.
- Opcion: OPTIMA. Slice 100% de presentacion. Los textos de error ya viven humanos en `forms.py`/`services.py` (ej "Ya existe una caja abierta para ese usuario en este turno y sucursal."); este cambio solo los muestra. No toca vistas, forms, servicios, modelos ni permisos.
- Cambio:
  - Nuevo partial compartido `templates/partials/htmx_error_toast.html` (contenedor + CSS + JS) incluido antes de `</body>` en `cashops/layout.html` y `treasury/layout.html`.
  - `htmx:beforeSwap`: en 400/422 fuerza `shouldSwap=true` e `isError=false` (asi el form muestra ademas los errores inline por campo) y levanta un cartelito arriba, temporal (auto-cierre ~8s, tap para cerrar). Arma el texto leyendo `.errors li` (regla/no-campo, prioritarios) y `.field .error` con su `<label>` ("Campo: mensaje"); si hay varios, resume 3 + "(+N mas)".
  - `htmx:responseError` (403/500): mensaje generico "No pudimos completar la accion... si sigue igual, avisa a tu encargado." `htmx:sendError` (sin conexion): aviso de red. El 400/422 no duplica cartelito.
- Alcance: solo errores. El toast de exito (bottom-right, Django messages en redirect) sigue igual.
- Archivos: `templates/partials/htmx_error_toast.html` (nuevo), `templates/cashops/layout.html`, `templates/treasury/layout.html`, `context.md`.
- Tests: sin cambios de servidor (el contrato ya estaba cubierto por `cashops.tests` `test_duplicate_open_box_returns_validation_feedback_without_500`: 400 + mensaje humano en el body). Regresion de render: `cashops` 167 OK, `treasury` 132 OK (1 skip), `manage.py check` limpio. Logica del JS verificada en navegador real con harness sintetico de eventos htmx: 10/10 asserts OK (texto de regla, campo+label, resumen 3+extra, fallback 400, 403 generico, no-duplicado, 200 no toca nada).
- Pendiente (aparte, no incluido): la causa concreta por la que a ese cajero no lo dejaba abrir queda por confirmar con el dato real (lo mas probable: ya tenia una caja abierta en ese turno+sucursal). Con el cartelito ya se ve el motivo.

### Comando diagnostico `cajas_abiertas` 2026-07-22

- Pedido: confirmar por que un cajero (Victor Cruz) no podia abrir caja, sin esperar a que vuelva a pasar. Ligado a la entrada anterior (cartelito de error).
- Recordatorio de la regla: `Caja` tiene `UniqueConstraint unique_open_box_by_user_turn_branch` (una sola caja ABIERTA por usuario+turno+sucursal) y `open_box()` valida lo mismo antes de crear; si ya existe, la apertura falla con "Ya existe una caja abierta para ese usuario en este turno y sucursal.".
- Opcion: OPTIMA. Management command de SOLO LECTURA (patron ya usado: `resync_operational_engine`, `reporte_sin_sucursal`), seguro para correr en Railway (`railway run python manage.py cajas_abiertas --usuario victor`).
- Que hace: lista cajas ABIERTAS, filtrable por `--usuario` (username/nombre/apellido, icontains) y `--empresa`. Por cada caja muestra responsable (marca si es usuario fijo + su sucursal base), sucursal, turno+empresa, fecha operativa, apertura, monto inicial y estado de validacion, y la nota de que bloquea abrir otra en ese turno+sucursal. Si el usuario no tiene ninguna caja abierta, aclara que el bloqueo NO es por duplicado y sugiere revisar turno/empresa y sucursal base (usuario fijo). No escribe nada.
- Archivos: `cashops/management/commands/cajas_abiertas.py` (nuevo), `cashops/tests_commands.py` (nueva clase `CajasAbiertasCommandTests`), `context.md`.
- Tests: `CajasAbiertasCommandTests` 3/3 OK (lista + nota de conflicto por usuario; caso vacio con guia; no persiste cambios); `compileall` OK.

### Mensaje humano para referencia duplicada en CuentaPorPagar 2026-07-25

- Pedido (foto del form "Gasto como deuda"): al cargar una deuda con una referencia ya usada por ese proveedor, el cartelito mostraba el texto tecnico crudo "No se cumple la restricción «unique_payable_reference_by_supplier»". Regla del usuario, repetida: NUNCA mostrar mensajes tecnicos al usuario final.
- Causa raiz: `CuentaPorPagar` tiene `UniqueConstraint unique_payable_reference_by_supplier` (proveedor + referencia_comprobante, cuando referencia != ""). `register_box_expense_debt` hace `payable.full_clean()`, que valida constraints, y como la constraint no definia `violation_error_message`, Django uso su default tecnico. El cartelito HTMX solo repite el texto del backend: el problema era el texto de origen, no el cartelito.
- Opcion: OPTIMA. Mensaje humano en la fuente (modelo); la regla anti-duplicado queda intacta (el rechazo estaba bien: ya existia una deuda con esa referencia para ese proveedor).
- Cambio: `violation_error_message="Ya existe una deuda cargada con esa referencia/comprobante para este proveedor."` en la constraint. Migracion `treasury/0026_alter_cuentaporpagar_unique_payable_reference_by_supplier.py` (`AlterConstraint`: solo metadata de validacion, no toca schema ni datos).
- Archivos: `treasury/models.py`, `treasury/migrations/0026_*`, `context.md`.
- Tests: suite completa `treasury` + `cashops` 302 OK (1 skip); `makemigrations --check` sin cambios pendientes.
- Pendiente: el resto de las constraints del proyecto (~37, en `users`/`cashops`/`treasury`) siguen con el default tecnico de Django; barrer en slice aparte las alcanzables desde formularios (rubro/producto duplicado, proveedor/CUIT, cuentas bancarias, referencia de pago, `payable_due_after_issue`, etc.).

### Filtro de sucursal en Pendientes de validacion 2026-07-25

- Pedido (foto del modulo con 133 cajas pendientes): "en este modulo por fa podes ponerme el filtro de las sucursales tambien. Asi controlo sucursal por sucursal".
- Opcion: OPTIMA. Filtro real en backend (queryset), mismo patron que `management_matrix`/`alert_panel`; no toca reglas de validacion ni permisos.
- Cambio:
  - `box_validation_queue`: lee `?sucursal=` (GET) y lo valida contra sucursales ACTIVAS de las empresas seleccionadas (invalido o cross-empresa => se ignora y muestra todas); filtra el queryset. Contexto nuevo: `sucursales`, `selected_sucursal`.
  - Template cola: select "Sucursal" (Todas + activas) + boton Aplicar, linea "Mostrando solo X." y empty-state especifico por sucursal. El contador "N cajas" refleja el filtro.
  - El filtro NO se pierde al operar: `validate_url`/`reject_url` de cada fila llevan `?sucursal=`, y `box_validate_view`/`box_reject_view` redirigen con `_validation_queue_url(request)` (helper nuevo: solo acepta int, arma la URL con `reverse`, sin open redirect). `box_reject.html` usa `back_url` para "Volver a pendientes"/"Cancelar".
- Archivos: `cashops/views.py`, `templates/cashops/box_validation_queue.html`, `templates/cashops/box_reject.html`, `cashops/tests.py`, `context.md`.
- Tests: 6 casos nuevos en `EP13CashValidationViewTests` (filtra por sucursal, ignora invalido, ignora cross-empresa, acciones llevan el filtro, redirect de validar lo conserva, redirect+back de rechazo lo conservan) -> clase 15/15; suite completa `cashops` 176 OK; `makemigrations --check` sin cambios; `compileall` OK.

### Barrida: mensajes humanos en TODAS las constraints 2026-07-25

- Pedido: tras el fix puntual de `unique_payable_reference_by_supplier`, "fixeate los otros". Objetivo: que ninguna constraint pueda mostrar el default tecnico de Django ("No se cumple la restricción «nombre»") en pantalla.
- Opcion: OPTIMA. Mismo mecanismo que el fix puntual (`violation_error_message` en la fuente), mecanico y sin tocar reglas: ninguna condicion de constraint cambia.
- Cambio: las 37 constraints restantes de `users` (2), `cashops` (11) y `treasury` (24) ahora tienen `violation_error_message` en espanol y lenguaje de negocio. Donde ya existia una frase en services/forms se reuso identica (ej. "Ya existe una caja abierta para ese usuario en este turno, sucursal y fecha." — alineada a la regla por fecha de `unique_open_box_by_user_turn_branch_date` —, "Ya existe un rubro con ese nombre.", "El rubro es obligatorio para gastos operativos."). Verificado por script: 38/38 constraints con mensaje humano.
- Datos: migraciones `users/0016_*`, `cashops/0023_*`, `treasury/0027_*` — solo operaciones `AlterConstraint` (en Django 5.2 es no-op a nivel base de datos: solo metadata de validacion). Cero `AddConstraint`/`RemoveConstraint`/`RunSQL`. Rebaseado sobre la regla nueva de caja por fecha (commit `0115147`); `treasury/0027` depende de `cashops/0022_remove_...` (la del remoto).
- Archivos: `users/models.py`, `cashops/models.py`, `treasury/models.py`, 3 migraciones nuevas, `context.md`.
- Tests: suite completa `users`+`cashops`+`treasury`+`core` verde (ver commit); ningun test asertaba los defaults tecnicos (grep "is violated"/"no se cumple" en tests: 0). `makemigrations --check` limpio; `compileall` OK.

### Token de alta: el reenvio de un formulario ya no duplica plata 2026-07-27

- Pedido (foto de "Ultimos movimientos"): dos "Egreso operativo" identicos, $89.350 al rubro BEBIDAS SIN ALCOHOL, mismo minuto. "hay algo que pueda llegar a hacer que se dupliquen egresos?". Se confirmo que si, y se pidio aplicarlo para dejar de arrastrar el problema.
- Causa raiz, dos capas y ninguna defendia:
  - Servidor: `register_expense` (y las demas altas) hacian `MovimientoCaja.objects.create()` directo. El modelo solo tenia los checks de monto>0 y rubro obligatorio: dos POST identicos = dos movimientos validos, los dos descontando efectivo. El `select_for_update()` de la caja serializa pero no descarta: el segundo espera al primero y graba igual.
  - Cliente: `form_card.html` tenia `hx-post` pelado, sin `hx-disabled-elt` ni `hx-sync`, y el boton quedaba clickeable durante todo el request. Cero ocurrencias de esos atributos en el repo.
  - Tres caminos reales: doble click; Enter + click; y el peor, timeout donde el server ya grabo pero la respuesta no volvio y el toast de `htmx:sendError` dice "probá de nuevo" — el sistema invitaba a reintentar algo que ya estaba grabado.
  - Descartado que fuera duplicado de pantalla: `recent_movements` es `selected_box.movimientos.select_related(...)`, reverse FK sin join multiplicador. Las dos filas eran reales.
- Opcion: OPTIMA (token de idempotencia). Se descarto la ventana anti-repetido por tiempo (monto+rubro+hora) por dos motivos: no distingue "el mismo envio otra vez" de "otra operacion que casualmente es igual", asi que puede bloquear trabajo legitimo; y en el caso del timeout le contesta al cajero con un error cuando la operacion si salio bien. El token distingue las dos cosas y en el reenvio responde exito, que es la verdad.
- Cambio:
  - `MovimientoCaja.token_alta` y `CuentaPorPagar.token_alta` (UUID, null, `editable=False`) + `UniqueConstraint` PARCIAL (`condition=Q(token_alta__isnull=False)`) en cada uno: `unique_movement_creation_token`, `unique_payable_creation_token`.
  - `AltaIdempotenteForm` (base nueva en `cashops/forms.py`): hidden `token_alta` con UUID nuevo por render; en form ligado el valor sale de los datos enviados, asi que sobrevive a un render con errores. Heredan `IngresoEfectivoForm`, `GastoRapidoForm`, `GastoComoDeudaForm`, `VentaGeneralForm`, `TransferenciaEntreCajasForm`. `form_card.html` ya renderiza `form.hidden_fields`: la plantilla no necesito campo nuevo.
  - Servicios (`register_expense`, `register_cash_income`, `register_card_sale`, `register_general_sale`, `transfer_between_boxes`, `register_box_expense_debt`): reciben `token_alta`, chequean primero si ya hay registro con ese token y en ese caso lo DEVUELVEN sin crear nada. El chequeo va antes del lock a proposito: asi un reintento sigue devolviendo el movimiento aunque la caja ya se haya cerrado en el medio.
  - Carrera real (dos POST simultaneos que pasan el chequeo): `_create_movement_once` crea dentro de un savepoint y ante `IntegrityError` devuelve el registro que quedo grabado. En `transfer_between_boxes` no se usa savepoint porque graba tres registros: se re-chequea el token con las cajas ya bloqueadas, antes de escribir nada, para no dejar mitades. El token vive en el movimiento de SALIDA, que representa el envio.
  - `hx-sync="this:drop"` (descarta el segundo envio en vuelo) + `hx-disabled-elt="find button"` en los DOS partials de formulario, `templates/cashops/partials/form_card.html` y `templates/treasury/partials/form_card.html` (son templates distintos, no comparten nada). Es defensa de UI, no la garantia.
- Alcance excluido y por que: cierre de caja (guard natural, queda CERRADA y el segundo intento falla), transferencia entre sucursales (deshabilitada en el servicio), correcciones/anulaciones (guard por estado), forms de configuracion (unique propios y no mueven plata).
- Datos: migraciones `cashops/0024_movimientocaja_token_alta_and_more`, `treasury/0028_cuentaporpagar_token_alta_and_more`. Solo `AddField` (nullable, sin default: en Postgres no reescribe la tabla) + `AddConstraint` (indice unico parcial). Filas historicas quedan con `token_alta = NULL` y el indice parcial las excluye, asi que no puede fallar por datos existentes ni necesita backfill. Rollback conceptual: `RemoveConstraint` + `RemoveField`, sin perdida (el token es metadata del envio, no dato de negocio).
- Sin token el comportamiento es exactamente el historico (cada POST crea): la proteccion de servidor exige el hidden, y hay un test que lo deja explicito.
- Archivos: `cashops/models.py`, `cashops/forms.py`, `cashops/services.py`, `cashops/views.py`, `treasury/models.py`, `templates/cashops/partials/form_card.html`, 2 migraciones nuevas, `cashops/tests.py`, `context.md`.
- Tests: clase nueva `AltaIdempotenteTests`, 15 casos — reenvio no duplica en egreso/ingreso/venta general/venta tarjeta/traspaso/deuda; token nuevo SI crea el segundo (no hay falso positivo); sin token se mantiene el historico; reenvio despues de cerrar la caja devuelve el existente; vista con doble POST identico deja 1 movimiento y redirige las dos veces; el form renderiza el hidden y el `hx-sync`; la base rechaza dos movimientos con el mismo token.
- Pendiente 1: las altas PROPIAS de tesoreria (pagos a proveedor, movimientos bancarios, acreditaciones, caja central) siguen sin token: un reenvio ahi todavia puede duplicar a nivel servidor. Solo quedaron cubiertas por el guard de htmx. Slice aparte: mismo patron (campo + unique parcial + chequeo en el servicio) sobre `PagoProveedor`/`MovimientoBancario`/etc., y sus forms heredando una base equivalente a `AltaIdempotenteForm`.
- Pendiente 2 — HECHO en parte, mismo dia. Barrido en produccion: **12 grupos de deudas repetidas sobre 404 activas** y **22 pares de movimientos sobre 2297**. Confirma el diagnostico: casi todos a 0-1 segundos con ids consecutivos (uno es TRIPLE: 3 movimientos de $195.000 en un segundo, caja 470). El patron delata el camino del timeout y no el dedo torpe: caja 470 junto 6 duplicados en 17 minutos y caja 534 junto 5 en 10 minutos, o sea una red donde cada envio se sentia colgado. Ninguna de las 12 deudas estaba PAGADA, asi que no habia salido plata.
  - Deudas: **11 registros anulados** con `annul_box_originated_debt` (mismo servicio que la UI, auditoria intacta), $5.473.468,80 de deuda inexistente dada de baja. Se conservo la primera carga de cada grupo. Ids anulados: 34, 183, 184, 259, 337, 397, 430, 432, 436, 476, 479.
  - Quedan 2 grupos a revisar a mano, $145.975: id 443 (OSSOLA, +1h y de OTRA caja — 516 vs 518; el barrido no incluye la caja en la clave de agrupacion, asi que puede no ser duplicado) e id 30 (LA CAÑADA, +80s con un id en el medio: no es doble click sino una recarga humana).
  - **Pendiente real: los 22 movimientos de caja NO se anularon.** Al anular un egreso cambia el saldo esperado de cajas ya CERRADAS y validadas (las cargadas son 470, 534, 508, 536), asi que hay que ir por la UI caja por caja mirando como queda el arqueo, no disparar 22 anulaciones a ciegas. Ojo tambien con el ingreso duplicado `PANIFICACION $420.000` de caja 223: ese va para el otro lado, esa caja cerro con faltante de 420k.
  - Las deudas con referencia de comprobante nunca pudieron duplicarse (las frenaba `unique_payable_reference_by_supplier`): todos los duplicados encontrados son cargas sin referencia. Hacer obligatoria la referencia en el form de deuda cerraria tambien el camino humano.

### FOR UPDATE sobre outer join: eliminar deuda y movimiento estaban rotos en Postgres 2026-07-27

- Sintoma: al anular una deuda originada en caja, `psycopg.errors.FeatureNotSupported: FOR UPDATE cannot be applied to the nullable side of an outer join`. Apareció corriendo la limpieza de duplicados en produccion, pero **el boton "Eliminar deuda" de la UI estaba roto igual** (mismo servicio). Idem "Eliminar movimiento" y "Editar movimiento de caja cerrada".
- Causa raiz: tres servicios combinan `select_for_update()` con `select_related()` sobre una FK NULLABLE. Django emite ese select_related como LEFT OUTER JOIN, y Postgres rechaza un `FOR UPDATE` que abarque el lado nullable de un outer join. Las FK culpables: `MovimientoCaja.rubro_operativo` y `CuentaPorPagar.caja_origen` (verificado por script sobre `_meta`; las demas FK de los otros 10 `select_for_update` del repo son NOT NULL y estan bien).
- **Por que no lo agarro ningun test: SQLite ignora `FOR UPDATE` por completo** (`has_select_for_update = False`), asi que el compilador ni siquiera entra al bloque que arma el lock. Toda la familia de bugs "el lock no es valido en Postgres" es INVISIBLE en la suite local, incluida la validacion de los paths de `of=`. Es la segunda vez que un comportamiento solo-Postgres pasa el verde local.
- Opcion: OPTIMA. Limitar el alcance del lock con `of=`, que ademas es la semantica correcta (queremos bloquear la fila que vamos a modificar, no las que traemos por prefetch). No se toco ningun select_related: la data que llega a la vista es la misma.
  - `_validate_closed_box_movement_for_correction` y `_validate_box_movement_for_deletion`: `select_for_update(of=("self", "caja"))` — mantiene el lock del movimiento Y de su caja (que es lo que se valida y lo que se recalcula despues), y deja afuera solo `rubro_operativo`.
  - `annul_box_originated_debt`: `select_for_update(of=("self",))` — la caja ahi solo se lee (permiso y estado); lo unico que se modifica es la deuda.
- Verificado compilando el SQL con el backend de Postgres (sin servidor: `DATABASE_URL` apuntando a un host falso + `get_autocommit` mockeado, el compilador no necesita conexion). Antes: `FOR UPDATE` pelado con LEFT OUTER JOIN presente. Despues: `FOR UPDATE OF "cashops_movimientocaja", "cashops_caja"` y `FOR UPDATE OF "treasury_cuentaporpagar"`. Compilar tambien valida los paths del `of=`, cosa que en SQLite no pasa.
- Archivos: `cashops/services.py`, `cashops/tests.py`, `context.md`.
- Tests: clase nueva `PostgresRowLockingTests` (3 casos: anular deuda, anular movimiento, corregir movimiento de caja cerrada), con `@skipUnless(connection.vendor == "postgresql")` siguiendo el patron de `TreasuryConcurrencyTests`. **SE SALTEAN en local**: no hay forma de reproducir esto con SQLite. Suite completa sigue verde.
- Pendiente / trampa para el proximo agente: cualquier `select_for_update()` nuevo que venga con `select_related()` sobre una FK nullable va a fallar en produccion y pasar en local. Si se agrega uno, usar `of=` y verificar compilando contra Postgres como se hizo aca. Correr la suite contra Postgres alguna vez cerraria el agujero de raiz.


### El rechazo de validacion devuelve la caja al cajero 2026-08-02

- Pedido del usuario (viene de la queja de la administracion): al rechazar una validacion de efectivo, que la caja vuelva "abierta" al cajero para que corrija y vuelva a cerrarla; el aviso por ahora es manual (WhatsApp) y el sistema queda preparado para el futuro modulo de avisos (punto de extension comentado en `reject_box_cash`).
- Idea central (del usuario): la caja "no cierra definitivamente hasta que este completa la validacion". Eso evito el costo grande: NO hay segundo `CierreCaja` (es OneToOne) ni migracion estructural. El re-cierre ACTUALIZA el cierre existente (`close_box` ahora hace select_for_update + update o create; `cerrado_en` se re-estampa a mano porque auto_now_add solo aplica en insert). El detalle de cada intento queda en `CajaValidacion` (efectivo declarado + motivo del rechazo), asi que no se pierde historia.
- `reject_box_cash`: tras registrar el RECHAZO, anula con auditoria el `AJUSTE_CIERRE` del cierre rechazado (helper nuevo `_annul_closing_adjustment`; sin esto el saldo esperado de la caja reabierta arrancaba distorsionado), resuelve la alerta DIFERENCIA_GRAVE de ese cierre (el upsert por cierre la reactiva si el re-cierre vuelve a dar grave), y deja la caja `ABIERTA` + `RECHAZADA` (sigue fuera de TODOS los totales: `VALIDACION_BLOQUEA_TOTALES` no mira `estado`), con `cerrada_en/por` en NULL. Guards nuevos con mensaje humano: mes de tesoreria cerrado y otra caja abierta del mismo cajero/turno/sucursal/fecha (chocaria con `unique_open_box_by_user_turn_branch_date`).
- Helper nuevo `_treasury_month_is_closed_for_empresa(fecha, empresa_id)`: desde treasury 0034 el cierre mensual es POR EMPRESA, pero `treasury_month_is_closed` quedo global y sobre-bloquea cruzado (una empresa cierra su mes y frena a las demas: `open_box`, `update_box_metadata`, anulacion de boveda). Los guards nuevos usan el helper por empresa; **el viejo sigue global en sus 3 llamadores previos: BUG conocido pendiente de otro slice**.
- UI: estado nuevo "Devuelta por rechazo" (badge-danger) en `describe_box_follow_up`; banner con el motivo textual del rechazo en el dashboard del cajero (card Caja activa) y en el detalle de caja; `box_reject_view` avisa y redirige si la caja ya no esta cerrada-pendiente; el texto del form de rechazo explica que la caja vuelve al cajero.
- Datos: SIN migraciones. Las cajas CERRADA+RECHAZADA viejas de produccion quedan como estan; re-rechazarlas desde la cola las devuelve al cajero (el guard acepta RECHAZADA). Semantica conocida: una transferencia hacia una caja devuelta mete plata en una caja que no contabiliza hasta validarse (igual que antes del cierre).
- Tests: `RechazoDevuelveCajaTests` (8) + `test_reject_requires_motivo_and_returns_box_to_cashier` reescrito al flujo nuevo (rechazar -> corregir -> re-cerrar -> validar; ya no se puede validar directo una rechazada).

### Revertir la validacion del efectivo (US-02) 2026-08-02

- El agujero sin salida: validar empuja `saldo_fisico` a la boveda y `VALIDADA` era terminal; una validacion equivocada solo se arreglaba eliminando la caja entera.
- `revert_box_cash_validation(caja, motivo, actor)`: anula (estado ANULADO + motivo/autor/fecha, nada se borra) los `MovimientoCajaCentral` del push (`caja_cierre=caja`, tipos INGRESO_CAJA/AJUSTE_NEGATIVO, filtrando REGISTRADO) y devuelve la caja a `PENDIENTE` con `validada_por/en` en NULL. Evento `REVERSION` nuevo en `CajaValidacion` (la validacion original queda al lado).
- NO se reuso `annul_central_cash_movement` de treasury: rechaza justamente INGRESO_CAJA y movimientos con `caja_cierre` ("se anulan desde su origen") y exige TREASURY_MOV_DELETE. Este ES el origen. Se siguio el precedente de `_release_central_cash_movement_from_annulled_payment` (anulacion de sistema) re-implementando a proposito los guards que si aplican: mes cerrado POR EMPRESA y doble anulacion (filtro REGISTRADO).
- Guard de saldo (no existia en NINGUNA anulacion de boveda): si el efectivo del cierre ya se uso y la boveda quedaria negativa, corta con mensaje claro antes de escribir.
- La matriz completa mueve la plata UNA vez por diseño previo que ya lo soportaba: el guard del push filtra REGISTRADO (revalidar tras revertir re-empuja el monto vigente) y `_reverse_central_cash_closure_for_box` tambien (eliminar tras revertir no descuenta de nuevo). Testeada entera contra `saldo_actual` real.
- Permiso nuevo `cashops_val_undo` ("Revertir validacion de efectivo"), separado de validar porque revertir SACA plata (mismo criterio que TREASURY_MOV_DELETE). Sembrado lazy denegado salvo roles admin. Toques obligatorios del patron: choices en `users/models.py` + `PERMISSION_MODULE_META` en `users/views.py` (sin la entrada, la ficha de permisos revienta con KeyError) + wrapper `can_revert_validacion_efectivo`.
- UI: boton "Revertir validacion" en seguimiento y detalle (solo cajas CERRADA+VALIDADA con permiso), form de confirmacion con motivo (patron disable_htmx).
- Datos: migraciones `users/0018` y `cashops/0025`, solo AlterField de choices (no reescriben tablas ni tocan filas).
- Tests: `ReversionValidacionTests` (8).

### Corregir el efectivo declarado del cierre (US-03) 2026-08-02

- El caso "declaro 904.485 y habia 804.485": los movimientos estan bien, el conteo declarado no. `saldo_fisico` se cargaba una unica vez en el form de cierre y no habia correccion posible.
- `update_declared_closing_cash(caja, saldo_fisico, justificacion, motivo, actor)`: solo cajas CERRADAS con validacion PENDIENTE/RECHAZADA. Sobre VALIDADA se bloquea apuntando a revertir primero (US-02): ese declarado ya esta en la boveda. Rehace la matematica del cierre igual que `close_box`: anula el ajuste viejo (reusa `_annul_closing_adjustment`), recalcula diferencia contra el esperado vigente, ajuste nuevo o justificacion obligatoria si supera 10.000, alerta grave upsert/resuelta.
- No mueve plata: el push llega recien al validar y lleva el monto corregido (test lo fija).
- Bitacora: evento `CORRECCION` en `CajaValidacion` con "de $X a $Y" + motivo + autor. Permiso: el de correccion de cajas cerradas existente. UI: boton "Corregir declarado" en la cola de validacion.
- Datos: migracion `cashops/0026`, solo AlterField de choices.
- Tests: `CorreccionDeclaradoTests` (6).

### Editar movimientos en caja abierta con permiso propio (US-01) 2026-08-02

- La queja original de la administracion: "Editar" solo tocaba la cabecera de la caja y editar por movimiento solo existia en cajas CERRADAS; en una caja en curso la unica salida era eliminar y recargar. Decision de la administradora: ver y editar SEPARADOS (Ver composicion sigue de solo lectura) y permiso configurable por usuario o rol.
- Permiso nuevo `cashops_open_fix` ("Correccion de movimientos en caja abierta"). Reglas en `can_correct_movement_in_box(user, box)`: caja CERRADA -> permiso de cerradas de siempre; caja ABIERTA -> el permiso nuevo O el de cerradas (quien corrige lo contabilizado puede corregir lo que todavia no lo esta). Mismo patron que el borrado (`can_delete_movement_in_box`).
- `update_closed_box_movement` se generalizo a `update_box_movement` (el nombre viejo queda como ALIAS para llamadores/tests). Validador nuevo `_validate_box_movement_for_correction` (reemplaza a `_validate_closed_box_movement_for_correction`, referida en la entrada FOR UPDATE del 2026-07-27: el `of=("self","caja")` se conserva tal cual): decide el permiso sobre el estado YA lockeado (si la caja se cierra mientras se espera el lock, rigen las reglas de cerrada), y bifurca el recalculo como ya hacia el annul: CERRADA con cierre -> `_recalculate_closed_box_after_correction`; ABIERTA -> `resync_operational_control_for_caja` (el saldo esperado es property y se corrige solo). `is_closed_box_movement_correctable` -> `is_box_movement_correctable` (caja no ANULADA en vez de CERRADA; mismos 6 tipos bloqueados: apertura, 4 patas de transferencia, ajuste de cierre).
- Cambio de comportamiento deliberado: alguien con permiso de cerradas ahora puede editar movimientos de cajas ABIERTAS (antes: ValidationError "Solo se pueden corregir movimientos de cajas cerradas"). Ningun test fijaba lo contrario.
- UI: el boton Editar por movimiento aparece en el detalle tambien para cajas abiertas (flag `movement.can_edit`, antes `can_fix_closed_box`); textos del form/vista neutralizados (ya no dicen "caja cerrada"). La URL conserva el name `closed_box_movement_edit` para no romper nada; renombrarla es cosmetico y queda para otro slice.
- Datos: migracion `users/0019`, solo AlterField de choices.
- Tests: `EdicionMovimientoCajaAbiertaTests` (8: separacion de permisos en ambos sentidos, tipos estructurales bloqueados, editar-y-cerrar deja la matematica bien, flujo de vista completo, composicion sigue sin acciones).

### Pendientes que dejo esta tanda 2026-08-02

- ~~`treasury_month_is_closed` global vs cierre mensual por empresa~~: RESUELTO el 2026-08-02 (commit 5ab8a89, ver entrada propia mas abajo).
- ~~`token_alta` para las altas de treasury~~: RESUELTO el 2026-08-02 (ver entrada propia mas abajo).
- Modulo de avisos (propuesta comercial ya enviada): el punto de insercion esta comentado en `reject_box_cash`.
- 22 movimientos de caja duplicados en produccion sin anular (se hacen por UI) y 2 deudas a revisar a mano (OSSOLA 443, LA CANADA 30).
- Carrera residual del cierre mensual: el mutex de Empresa cubre revert/annul_box vs close_treasury_month, pero validate_box_cash no toma ese lock (su ventana es benigna: el chequeo de cajas pendientes del cierre corta antes). Si algun dia se suma otro flujo que saque plata del mes, tiene que tomar el mismo lock de Empresa.

### Revision adversarial de la tanda: 7 hallazgos confirmados, 6 cerrados 2026-08-02

Antes de mandar la tanda a staging se corrio una revision multi-agente sobre el diff
(buscadores por dimension: plata, estados, permisos, Postgres; cada hallazgo verificado
por un segundo agente intentando refutarlo). Confirmados 7. Cerrados en el mismo dia 6:

1. **ALTA / plata — revertir una validacion anterior al 14/07/2026 no anulaba nada y
   revalidar DUPLICABA la plata en la boveda.** `caja_cierre` nacio en treasury/0025 sin
   backfill: los empujes viejos solo se identifican por concepto. `revert_box_cash_validation`
   ahora usa el matcher doble de `_reverse_central_cash_closure_for_box`
   (`Q(caja_cierre=caja) | Q(concepto__in=[...])`) y ademas CORTA con error si no encuentra
   empuje y el cierre declaro plata (revertir "en el aire" era lo que armaba el doble push).
   Test: `test_revert_matches_legacy_push_by_concept`, `test_revert_blocks_when_push_is_missing`.
2. **media / plata — el guard de mes cerrado del revert miraba `fecha_operativa`, pero el
   empuje puede vivir en OTRO mes** (el push re-fecha si el mes figura cerrado, y su chequeo
   es global). Ahora el guard sigue el mes donde vive CADA empuje (por empresa); sin empujes,
   rige la fecha operativa. Test: `test_month_guard_follows_the_push_month_not_the_operative_date`.
3. **media / Postgres — el guard "la boveda no queda en negativo" era check-then-act sin
   lock**: dos reversiones concurrentes contra la misma boveda pasaban las dos (write skew,
   invisible en SQLite). Ahora el saldo se chequea con la fila de `CajaCentral` bloqueada
   (`select_for_update(of=("self",))`), delta agrupado por boveda.
4. **media / estados — la reapertura por rechazo corria una carrera con `open_box`** que
   terminaba en IntegrityError crudo (500) para el validador. `reject_box_cash` ahora toma
   el mismo lock de `Turno` que `open_box` antes del chequeo de slot, y `box_reject_view`
   ademas captura IntegrityError con el mismo texto humano del guard.
5. **media / permisos — `box_validation_undo_view` y `box_declared_cash_edit_view` eran las
   unicas vistas del archivo sin `@login_required` / `@require_http_methods`.** Sesion vencida
   daba 403 con mensaje falso en vez de redirigir al login. Decoradores agregados; test de
   acceso anonimo (`test_new_money_views_redirect_anonymous_to_login`).
6. **media / permisos — corregir el declarado no aislaba por duenio**: un no-admin con
   `cashops_closed_fix` podia corregir el declarado de cajas AJENAS por URL directa (los
   flujos hermanos del mismo permiso lo niegan). Ahora pasa por `_get_box_for_request` como
   todos. Test: `test_declared_edit_isolated_to_own_boxes_for_non_admin`.

**Pendiente (confirmado, NO arreglado en esta tanda):**

7. **media / plata — carrera entre revertir una validacion y `close_treasury_month`**: ninguno
   toma un lock que el otro respete; en Postgres READ COMMITTED el mes puede congelar plata
   que la reversion concurrente acaba de anular (y la revalidacion posterior la cuenta dos
   veces). El fix correcto es lockear el cierre mensual por empresa en treasury y que los
   guards nuevos lean ese lock: slice propio de treasury, junto con la migracion de los
   llamadores globales de `treasury_month_is_closed` ya anotada en pendientes. Mientras
   tanto el riesgo real es bajo (dos acciones de administracion en el mismo segundo).

Trampa que dejo la revision para el proximo agente: el re-fechado del push
(`_push_box_closure_to_central_cash`) sigue decidiendo con el chequeo GLOBAL de mes
cerrado — si otra empresa cerro el mes, el efectivo se atribuye al mes siguiente de la
cadena PROPIA aunque este abierta. Es parte del mismo slice pendiente por empresa.

### El mes cerrado es por empresa de verdad + mutex del cierre mensual 2026-08-02

- Sintoma: el cierre mensual ES por empresa desde treasury/0034, pero los guards
  seguian consultando global. Cuando UNA empresa cerraba su mes: la otra no podia
  abrir cajas de ese mes (open_box), ni moverles la fecha (update_box_metadata),
  la anulacion de boveda se le bloqueaba, y el push del cierre re-fechaba su
  efectivo al mes siguiente de su PROPIA cadena aunque estuviera abierta (foto
  mensual corta, mes siguiente inflado). Ademas close_treasury_month no tomaba
  ningun lock: en Postgres podia congelar el snapshot mientras una reversion de
  validacion le sacaba plata al mes en paralelo (hallazgo 7 de la revision
  adversarial, READ COMMITTED write skew; SQLite lo esconde).
- Opcion: OPTIMA. Todos los guards pasan por el chequeo por empresa
  (`_treasury_month_is_closed_for_empresa` en cashops; `_mes_de_tesoreria_cerrado`
  gana `empresa_id` en treasury). Fila de cierre legacy sin empresa bloquea a
  todos (no se sabe de quien es la foto). Se elimino el helper global
  `treasury_month_is_closed` (sin llamadores). Mutex nuevo: close_treasury_month,
  revert_box_cash_validation y annul_box toman `select_for_update` sobre la fila
  de Empresa; orden de locks Caja -> Empresa, nadie lockea al reves.
- Sin migraciones ni impacto de datos: los cierres mensuales guardados valen igual.
- Tests: `MesCerradoPorEmpresaTests` (cashops), test por empresa en
  `AnulacionBovedaTests` (treasury), y el test del guard de reversion
  reconstruido sobre el camino legacy real. El mutex en si NO es testeable en
  SQLite (lock ignorado): queda anotado para la clase guardian de Postgres.
- Commit: 5ab8a89.

### Token de alta para las altas de plata de treasury 2026-08-02

- Cierra la deuda anotada al crear el token en cashops: las altas de treasury
  seguian sin proteccion contra el doble submit (doble click, reintento tras
  timeout, volver atras y reenviar), y con las features nuevas habia MAS flujos
  que cuando se anoto.
- Mismo contrato de 3 capas que cashops: short-circuit en el servicio ANTES de
  cualquier lock, savepoint sobre la carrera, constraint parcial unica en la
  base con mensaje humano (`violation_error_message`).
- Modelos con `token_alta` + constraint (migracion treasury/0035, AddField
  nullable + constraint parcial: sin reescritura de tabla, los registros
  historicos quedan con NULL y fuera de la constraint):
  - `PagoTesoreria` -> "Este pago ya fue registrado."
  - `MovimientoBancario` -> "Este movimiento bancario ya fue registrado."
  - `MovimientoCajaCentral` -> "Este movimiento de caja fuerte ya fue registrado."
- Servicios cubiertos: register_payment (punto unico de TODOS los pagos:
  transferencia, cheque, echeq, efectivo), el lote de proveedor (el token viaja
  en el PRIMER pago; el reenvio devuelve ese pago y no paga de nuevo),
  create_bank_movement, register_central_cash_movement, carga inicial y
  register_egreso_tesoreria (el reenvio se busca en boveda Y banco porque el
  egreso puede terminar en cualquiera de los dos).
- Forms: `AltaIdempotenteMixin` en treasury/forms.py (campo dinamico, sirve en
  Form y ModelForm; el partial de treasury ya renderizaba hidden_fields, asi que
  no hubo que tocar templates). Rebasados los 7 forms de plata.
  `update_bank_movement` acepta y IGNORA token_alta porque la vista de edicion
  comparte el form de alta y pasa **cleaned_data.
- Flujos que NO llevan token, a proposito:
  - "Pagar desde extracto" (paso final): ya es idempotente por el vinculo
    OneToOne movimiento->pago ("Este movimiento ya esta vinculado a un pago").
  - Acreditaciones de tarjeta: ya tienen dedupe semantico propio
    (`_existing_accreditation_duplicate_qs` corta el duplicado equivalente).
- Tests: `treasury/tests_token_alta.py` (9 casos: reenvio por cada flujo, token
  nuevo crea el segundo, lote no repaga, constraint en la base con mensaje
  humano, el form renderiza el token oculto).
- Trampa conocida: el save de PagoTesoreria pasa por full_clean, asi que el
  duplicado en carrera sale como ValidationError (validate_unique) ademas de
  IntegrityError: los savepoints atrapan las DOS.

### Agrupacion de rubros en la lectura economica (US-11.11) 2026-08-03

- Pedido de la administradora (audios): el listado de abajo del dashboard
  economico tiene demasiadas filas. Quiere juntar todo lo que es mercaderia en un
  solo item `MATERIA PRIMA` (cerveza, alcohol, coca cola, fiambres, almacen, pan,
  cafe, verdura, carne, pollo, pescado, cadeteria, limpieza, descartable) y que
  al abrirlo aparezca el desglose. El resto de los rubros quedan como estan,
  porque quiere seguir entrando a ver que se imputa.
- Aclaracion de alcance: la lista esta SOLO en "Situacion economica y
  rentabilidad". "Situacion financiera por periodo" no tiene lista de rubros.
- Opcion: OPTIMA con modelo nuevo `cashops.GrupoRubro` (nombre, activo) + FK
  nullable `RubroOperativo.grupo`. NO se uso rubro padre (self FK) a proposito:
  un rubro padre apareceria en todos los selectores de rubro y se le podria
  imputar un gasto directo, y ahi el total del grupo dejaria de ser la suma de
  sus hijos. Con modelo aparte es imposible por construccion: el grupo es solo
  nivel de lectura, la plata siempre cae en un rubro.
- `build_economic_period_snapshot` ahora devuelve DOS listas: `rubro_items` (la
  plana por rubro, sin cambios) e `items` (lo que se muestra, con los agrupados
  colapsados por `_collapse_economic_items_by_group`). Todos los totales de la
  cabecera y `objective_items_count` se calculan sobre la plana, asi agrupar no
  puede mover ningun numero de arriba. Test que lo fija comparando 9 claves antes
  y despues de agrupar.
- Desvio del grupo: se mide SOLO sobre los rubros con objetivo vigente (igual que
  `objective_scope_real_total` de la cabecera) y la fila lleva
  `objective_children_count` / `children_count` / `objective_covers_all_children`
  para avisar en pantalla cuando el objetivo no cubre todo el grupo. Sin ese
  aviso, un verde sobre 3 de 14 rubros se leeria como si cubriera el grupo.
- Bug propio evitado: `economic_rubro_detail` buscaba su cabecera en `items`; un
  rubro agrupado ya no tiene fila propia ahi y la cabecera quedaba vacia. Pasa a
  buscar en `rubro_items`. Ademas el "volver" del rubro agrupado vuelve al
  desglose del grupo, no al dashboard.
- Grupo desactivado no agrupa: sus rubros vuelven al listado sueltos sin perder
  importes (`RubroOperativo.grupo_de_lectura`). El form de rubro deja elegible un
  grupo desactivado si ya estaba asignado, para no sacarlo sin querer al guardar.
- Config nueva en cashops: `rubro_group_list/create/update/toggle`
  (`/cajas/grupos-de-rubros/`), link en el menu Config y en la pantalla de
  rubros; el form de rubro gano el selector "Grupo de lectura". Alta y baja de
  grupos las hace ella sola, sin dev.
- Migracion `cashops/0027`: CreateModel + AddField nullable + AddIndex. Sin
  backfill y sin reescritura de tabla. Mientras no exista ningun grupo, la
  pantalla se ve identica a antes (test que lo fija).
- Tests: `treasury/tests_grupos_rubros.py` (12 casos: baseline sin grupos, suma
  exacta, cabecera intacta, grupo desactivado, objetivo parcial y completo,
  reconciliacion fila vs desglose, y las 4 de vistas incluida la composicion del
  rubro agrupado). Suite completa 540 OK, 4 skipped.
- PENDIENTE que bloquea el objetivo por grupo (lo pidio: "un general para toda la
  materia prima, y tambien uno por cada rubro"): el objetivo se mide contra las
  ventas imputadas AL MISMO RUBRO (`sales_by_rubro_month`), no contra las ventas
  del periodo. Un rubro de gasto puro no recibe ventas, asi que su porcentaje
  nunca compara y queda "Sin objetivo" para siempre. Fijado en el test
  `test_un_objetivo_sobre_un_rubro_sin_ventas_propias_no_compara_nada`. Antes de
  agregar objetivo por grupo hay que decidir la base: ventas totales del periodo
  (lo que ella entiende por "35% de las ventas") vs ventas del propio rubro (lo
  que hace hoy el codigo).

### Una transferencia repartida entre varias facturas (US-4.10) 2026-08-03

- Pedido de la administradora: el pago semanal de cuenta corriente sale como UNA
  transferencia que cubre 6 facturas de proveedores distintos. Pidio ademas que en
  el desplegable figuren TODOS los proveedores (no solo los que la transferencia
  alcanzaba a pagar enteros) y un filtro por proveedor.
- Diagnostico: los tres pedidos eran UNO. El desplegable filtraba por
  `saldo_pendiente >= movimiento.monto` justamente porque una transferencia pagaba
  una sola factura por su importe exacto. Sacar el filtro sin resolver el reparto
  habria sido peor: elegir una factura de $200.000 y pagarle $1.209.905,08.
- Vuelta de la relacion: `MovimientoBancario.pago_tesoreria` (OneToOne) pasa a
  `PagoTesoreria.movimiento_bancario` (FK, related_name="pagos"). El vinculo tiene
  que vivir del lado del pago porque son N pagos por movimiento. Detalle que
  abarato todo: el accessor inverso YA se llamaba `movimiento_bancario`, asi que
  las 8 lecturas `pago.movimiento_bancario` no se tocaron; solo cambiaron los 16
  puntos que escribian o preguntaban desde el lado del movimiento.
- Migracion `treasury/0036` escrita A MANO para fijar el orden: AlterField (libera
  el nombre del accessor) -> AddField -> RunPython (copia los vinculos) ->
  RemoveField. Asi ningun estado intermedio tiene dos cosas llamadas
  `movimiento_bancario`. Reversible: la vuelta atras conserva UN pago por
  movimiento (era OneToOne) tomando el mas viejo.
- Impacto de datos: cada vinculo existente se copia uno a uno. Verificado con
  `treasury/tests_migracion_vinculo_pago.py`, que vuelve a 0035 con
  MigrationExecutor, crea filas vinculadas con los modelos de ESE estado y migra
  hacia adelante (3 casos: el vinculo llega, un debito sin pago no se inventa uno,
  y la vuelta atras lo devuelve). En Postgres AddField nullable y DropColumn son
  metadata: sin reescritura de tabla.
- Reglas que se movieron de sitio: las validaciones de `MovimientoBancario.clean()`
  que comparaban contra EL pago (clase segun medio de pago, misma cuenta, pago
  REGISTRADO, proveedor y categoria de la deuda) pasaron a
  `link_payment_to_bank_movement`, que es el unico lugar que crea el vinculo. Ya no
  podian vivir en clean(): los pagos se asocian DESPUES de guardar el movimiento.
  Se perdio como invariante de modelo "origen PAGO_TESORERIA implica pago
  vinculado"; queda garantizado por el servicio.
- Con proveedores distintos el movimiento NO se queda con el proveedor de la
  primera factura (seria mentir): `proveedor` y `categoria` quedan en NULL y los
  proveedores se leen de los pagos. Para eso se relajo el clean(): la clase
  TRANSFERENCIA_TERCEROS con origen PAGO_TESORERIA no exige proveedor. Cheque y
  ECHEQ lo siguen exigiendo, porque tienen un solo beneficiario. El
  rubro/sucursal/periodo heredados son los de la PRIMERA factura (clean los exige)
  y no afectan ningun total: los debitos con origen PAGO_TESORERIA quedan fuera del
  gasto economico, porque el costo ya lo conto la deuda.
- Concurrencia: `link_payment_to_bank_movement` y `pay_debts_from_bank_movement`
  bloquean la fila del movimiento (`select_for_update(of=("self",))`) ANTES de
  sumar lo ya asignado. Sin el lock, dos vinculaciones simultaneas leen el mismo
  "queda por asignar", las dos pasan y juntas se pasan del importe (write skew bajo
  READ COMMITTED). Compilado contra el backend de Postgres sin servidor: FOR UPDATE
  OF valido, sin LEFT OUTER JOIN. SQLite ignora el lock, asi que ese caso no se
  puede testear local.
- El reparto es todo o nada (`@transaction.atomic` + validacion de la suma antes de
  crear): media transferencia repartida es peor que ninguna, porque despues no se
  sabe que parte falto.
- Anular UNO de los pagos libera solo su importe: el movimiento sigue REGISTRADO y
  con origen PAGO_TESORERIA mientras le queden otros pagos vivos. Solo al anular el
  ultimo vuelve a MANUAL (y se anula si lo habia generado el sistema, como antes).
- Pantalla nueva `treasury/pay_debts_split.html`: todas las facturas impagas con
  checkbox e importe por fila, filtro por proveedor, y en la cabecera importe de la
  transferencia / ya asignado / queda por asignar. Lo que sobra queda sin asignar y
  se puede usar despues; el detalle del movimiento lo muestra y ofrece "Asignar el
  resto a otra deuda".
- De paso: el formato de plata estaba duplicado en `views._money` y en el filtro
  `money`. Ahora hay UNA implementacion (`services.formato_money`) y las otras dos
  delegan, porque los servicios tambien arman mensajes con importes.
- Tests: 20 nuevos (12 de servicio en `tests_pago_desde_banco.py` + 3 de vista + 3
  de migracion + 2 reescritos). Se REESCRIBIO
  `test_el_paso_uno_ofrece_solo_proveedores_con_facturas_alcanzables`: fijaba
  justamente el comportamiento que ella pidio cambiar. Suite completa 564 OK, 4
  skipped.

## Modo claro / modo oscuro (preferencia por computadora)

- Antes habia UN solo tema (oscuro) definido TRES veces: el `:root` de
  `static/css/gerayse.css` (lo cargan landing, login, primer ingreso y cambio de
  password obligatorio) y sendos `:root` inline, byte-identicos entre si, en
  `templates/cashops/layout.html` y `templates/treasury/layout.html` (22
  templates cada uno). Ahora la paleta vive SOLO en
  `templates/partials/theme_tokens.html`, que incluyen las tres shells. Los
  nombres historicos de gerayse.css (`--paper`, `--ink`, `--surface`,
  `--danger-bg`, `--accent-strong`, `--ok`, `--warning`) quedaron como alias
  `var()` de los canonicos, asi que esa hoja no se toco componente por
  componente.
- La preferencia se guarda en `localStorage` (clave `gerayse-theme`): queda atada
  al NAVEGADOR de esa computadora, no al usuario. Es lo pedido: la misma persona
  puede querer claro en el mostrador y oscuro en administracion. No hay campo en
  el modelo ni migracion. Si nunca eligio, manda `prefers-color-scheme` del
  sistema operativo, y se lo sigue en vivo hasta el primer click.
- `templates/partials/theme_boot.html` es un `<script>` inline y BLOQUEANTE al
  principio del `<head>`, antes de cualquier estilo. Tiene que quedar ahi: si el
  atributo `data-theme` se pusiera mas tarde, el navegador ya pinto el primer
  frame con el tema equivocado y se ve un flash blanco al entrar. Hay un test que
  fija ese orden.
- Tokens NUEVOS, todos con valor en los dos temas: `--on-accent` (tinta sobre el
  relleno de marca), `--on-danger`, `--field-bg`, `--selection-bg`,
  `--selection-ink`, `--button-shadow`, `--shell-glow`, `--text-soft`.
  `--on-accent` SE INVIERTE entre temas y no es un error: en oscuro el relleno es
  verde vivo y la tinta casi negra; en claro el relleno es verde ingles profundo
  y la tinta es papel. `--nb-light` es su alias historico y el nombre miente
  (nunca significo "claro", significaba "tinta sobre verde").
- Los tres colores de estado del tema CLARO estan ordenados por luminancia a
  proposito (ok 0.136 > warn 0.101 > danger 0.082). Un primer armado los tenia en
  luminancia casi identica (ok #146c43 vs danger #b3261e, 1.01:1 entre si): con
  daltonismo rojo-verde se pierde el tono y exito y peligro quedan indistinguibles,
  que en pantallas que pintan importes por signo es riesgo operativo, no estetica.
  Quedaron #15764a / #7d5006 / #9e1c15, con ok-vs-danger en 1.41:1.
- El tema OSCURO no se toco: los alias resuelven exactamente a los mismos hex de
  antes (verificado en el navegador). Lo unico que cambio en oscuro es que
  `-webkit-font-smoothing: antialiased` quedo acotado a
  `:root[data-theme="dark"] body` (adelgaza el trazo y deja anemica la tinta
  oscura sobre papel).
- Colores literales que SI rompian en claro y se tokenizaron: `.input/.select/
  .textarea { background: #0e1315 }` en los dos layouts y en gerayse.css (dejaba
  todos los campos negros con tinta oscura encima, era el peor), `color: #08130d`
  y `color: #fff` de los botones, `::selection`, el `style="color:#dd9598"` inline
  de "Reiniciar datos" (paso a `.nav-menu__item--danger`), y los `rgba(184,90,96,X)`
  de las zonas de peligro de `list_page.html` y `reset_confirm.html`.
- Bugs que YA estaban rotos en oscuro y se arreglaron de paso porque eran del
  mismo renglon: `disponibilidades_report.html` tenia una `.card` con
  `background: rgba(255,255,255,0.7)` inline (tarjeta casi blanca con texto
  off-white encima, sobre el shell grafito) y un `color: rgba(255,255,255,0.85)
  !important`; la barra de distribucion usaba dos verdes a un paso
  (`--accent` y `--forest-deep`), ahora efectivo vs banco se separan por tono
  (`--info`). Ademas `treasury/layout.html` nunca tuvo la regla de geometria de
  `.nav-divider` aunque usa la clase dos veces: sus separadores eran spans
  invisibles y ahora se ven.
- Botones destructivos: `style="background:var(--danger)"` sobre `.button` no
  alcanza, porque `.button` fija la tinta para el verde. Se paso a
  `class="button button-danger"` en `reset_confirm.html` (x2), `list_page.html` y
  `disponibilidades_report.html`.
- PENDIENTE CONOCIDO (no se toco, es preexistente): `.button-danger` en OSCURO es
  blanco sobre `#e2635c` = 3.40:1, por debajo del 4.5:1 de AA. Se arregla con un
  solo token (`--on-danger` oscuro a una tinta oscura tipo `#2a1615` da 6.9:1),
  pero cambia el aspecto del tema oscuro actual, asi que va en su propio slice. En
  el tema claro ese mismo boton da 7.98:1. Misma familia: en oscuro `--success` y
  `--warn` tienen luminancia casi identica (1.01:1).
- PENDIENTE CONOCIDO: los dos layouts siguen con ~300 lineas de CSS de componentes
  duplicadas. NO se unificaron en este slice porque no son duplicados exactos: hay
  37 diferencias reales y varias son decisiones de diseño, no valores (`.card h2`
  22.5px en cashops vs 16.8px en treasury; `label` normal vs chico-mayusculas;
  `.messages` toast flotante que se autodestruye a los 5s en cashops vs banner
  inline en treasury; `.action-grid` minmax 220px vs 140px). Ojo al unificar: en
  los dos archivos el `@media (max-width:640px)` esta ANTES del bloque
  "Prolijidad", que lo pisa, asi que HOY el padding mobile de `.shell` y `.card`
  no se aplica; ordenar "prolijo" lo activaria y cambiaria el mobile de las dos
  apps sin que nadie lo pida.
- PENDIENTE CONOCIDO: `treasury/reconciliation_page.html` esta escrita con
  utilidades de Bootstrap (`btn btn-primary`, `progress`, `bg-dark text-white`,
  `text-success`, `card-header bg-white`) y Bootstrap no se carga en ningun lado;
  `disponibilidades_report.html` tiene restos de Bulma (`has-text-success`).
  Hoy son no-ops, o sea que esa pantalla ya se ve plana. No entra en este slice
  porque arreglarlo es reescribir markup, no tematizar.
- Archivos: `templates/partials/theme_tokens.html`, `theme_boot.html`,
  `theme_toggle.html` y `static/js/theme.js` (nuevos); `templates/base.html`,
  `cashops/layout.html`, `treasury/layout.html`, `cashops/list_page.html`,
  `cashops/reset_confirm.html`, `treasury/disponibilidades_report.html`,
  `static/css/gerayse.css` (modificados).
- Tests: `core/tests_theme.py`, 7 nuevos. Fijan que las tres shells traigan el
  tema, que el arranque vaya antes de los estilos, que los dos temas definan
  EXACTAMENTE el mismo set de tokens (agregar un color a uno solo no rompe nada
  visible en el momento y aparece meses despues), que `--on-accent` sea distinto
  en cada tema, y que no vuelvan colores literales a las tres hojas. Suite
  completa 577 OK, 4 skipped. `makemigrations --check`: sin cambios (no toca
  modelos).

## Estaticos versionados: `STATICFILES_STORAGE` era configuracion muerta

- `config/settings.py` declaraba
  `STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'`.
  Ese setting fue REMOVIDO en Django 5.1 y el proyecto corre 5.2.6: Django lo
  ignoraba en silencio y caia al storage por defecto. O sea que WhiteNoise no
  comprimia ni versionaba nada, aunque la linea dijera que si. Se descubrio
  mirando produccion: los estaticos salian como `/static/css/gerayse.css`, sin
  hash. Ahora se usa `STORAGES`, que es la forma que Django 5 lee.
- El manifest se activa SOLO al servir de verdad. Con manifest, `{% static %}`
  exige que el archivo este en `staticfiles.json`, asi que sin `collectstatic`
  previo toda pagina revienta en runtime. En DEBUG, runserver y tests se usa el
  storage plano, porque nadie corre collectstatic para lanzar el server o el
  suite. Mismo criterio que ya usaban `WHITENOISE_USE_FINDERS/AUTOREFRESH`.
- Riesgo de deploy descartado mirando el start command de Railway: es
  `migrate && collectstatic && <bootstrap> && gunicorn`. Al estar encadenado con
  `&&`, si collectstatic fallara gunicorn no arranca, el deploy se marca fallido
  y se sigue sirviendo la version anterior. Nunca queda gunicorn sirviendo sin
  manifest.
- Que cambia para el usuario: poco. Antes Railway mandaba
  `Cache-Control: max-age=60` con ETag, asi que el navegador revalidaba cada
  minuto con un 304. Ahora los nombres van versionados
  (`gerayse.ccf27ab2932a.css`), que habilita cache inmutable, y se sirven los
  `.gz` precomprimidos. El motivo real del cambio no es la performance sino que
  la configuracion mentia.
- Se corrigio de paso un test fragil PROPIO: `core/tests_theme.py` afirmaba que
  el HTML contenia el literal `js/theme.js`, que con hasheo pasa a ser
  `js/theme.2d21fbbcb530.js`. Ahora matchea el nombre con hash opcional. Sin
  esto, activar el manifest rompia 3 tests que no tenian nada roto.
- Verificado: `collectstatic` con manifest forzado da 129 copiados / 387
  post-procesados, exit 0 (o sea que no hay ninguna referencia `{% static %}`
  rota). Suite completa 577 OK con los settings reales Y 577 OK con el manifest
  activo durante los tests. Render con `DEBUG=False` real: la landing y el login
  dan 200 y sirven las URLs versionadas.
- Archivos: `config/settings.py`, `core/tests_theme.py`.

## 2026-08-14 - Sucursal y caja de origen visibles en la deuda (US-3.13)

- Pedido de tesoreria, con dato de produccion detras: hay 233 deudas abiertas
  donde el mismo proveedor tiene varias facturas por el MISMO importe en
  sucursales distintas (peor caso: 33 facturas de $27.500 de un proveedor en 5
  sucursales). Ninguna de las cuatro pantallas de deuda mostraba la sucursal, o
  sea que las lineas eran literalmente iguales y no habia con que elegir.
- Consecuencia real medida en produccion: 19 facturas cargadas por duplicado y
  10 de ellas pagadas dos veces ($2.013.126,48), las diez dentro de un mismo
  lote de "pagar por proveedor", tildando las dos copias en la misma operacion.
- Regla de dominio nueva: la sucursal se muestra con CODIGO y nombre. Tesoreria
  lleva la cuenta corriente semanal en una planilla por proveedor / sucursal /
  fecha, anotada por codigo de sucursal, y es asi como busca la factura.
- Las etiquetas son dos propiedades derivadas de `CuentaPorPagar`
  (`sucursal_label`, `origen_label`), no logica repetida en cada template. Mismo
  patron que `estado_visible` / `urgency_label`, que ya existian.
- `origen_label` es el unico dato que separa dos facturas del mismo proveedor,
  misma sucursal y mismo importe: la caja de la que nacieron y su fecha
  operativa. Las deudas cargadas directo desde tesoreria dicen "Carga directa".
- Las deudas legacy sin sucursal existen y se pagan: muestran "Sin sucursal" en
  vez de romper.
- Costo de lectura: las propiedades leen `sucursal` y `caja_origen`, asi que sin
  `select_related` el listado hacia una consulta por fila y en produccion trae
  1.292 deudas abiertas. Se agrego a los cuatro querysets. El test lo cuida
  comparando consultas con 1 y con 7 deudas; sin el fix da 23 contra 11.
- Decision de alcance tomada con la usuaria: NO se pide numero de comprobante en
  ningun lado. Sus palabras: "no usamos tanto los numeros de comprobantes xq son
  muy minuciosos y algunos proveedores repiten a veces si usan remiteros". O sea
  que el comprobante no sirve ni como identificador unico. Por eso la deteccion
  de duplicados que viene despues va por proveedor + sucursal + fecha de factura
  + importe, y no por comprobante.
- Por lo mismo se descarto integrar la API de Fudo: el unico objetivo era traer
  el numero de comprobante automaticamente. La API existe, es OpenAPI 3, cubre
  ventas y compras y no tiene costo extra (va con el plan), pero traeria un dato
  que no se usa y que ademas se repite entre proveedores.
- Archivos: `treasury/models.py`, `treasury/views.py`, `treasury/forms.py`,
  `templates/treasury/pay_debts_split.html`,
  `templates/treasury/supplier_payment_batch.html`,
  `treasury/tests_sucursal_en_deuda.py` (nuevo, 10 tests),
  `docs/epics/EP-03-tesoreria-central.md`.
- Tests: suite completa 612 OK (4 skips). `makemigrations --check --dry-run` sin
  cambios (son propiedades, no campos). `compileall` OK.
- Pendiente: los codigos de sucursal de la planilla de tesoreria (EC1, EC2, PP,
  EB, EB2, VIVRE) pueden no coincidir con `Sucursal.codigo` en base. Se muestra
  codigo Y nombre para que igual se entienda, pero conviene alinearlos.
- Proximo slice: filtros de proveedor + sucursal + rango de fechas con subtotal
  en la pantalla de pago. Es cuenta corriente semanal, no factura suelta.

## 2026-08-14 - Filtros de cuenta corriente al repartir una transferencia (US-3.14)

- Segundo slice del mismo pedido. Regla de negocio que faltaba entender:
  tesoreria NO paga facturas sueltas. Recibe una planilla con una fila por
  proveedor / sucursal / fecha y un total, y paga la cuenta corriente de UNA
  SEMANA. La pantalla de reparto tenia un solo filtro por proveedor y listaba
  las 1.292 deudas abiertas en una sola pagina, sin buscador.
- Ahora hay tres filtros combinables (proveedor, sucursal, lapso de fechas) y el
  subtotal de lo filtrado, que es el numero que se compara contra la planilla.
- El lapso corre sobre `fecha_emision`, no sobre el vencimiento: la fecha que
  anota tesoreria es la de la factura.
- Detalle que importa: los combos se arman con el universo permitido (despues
  del corte por empresa, antes de los filtros del usuario). Si se armaran con el
  queryset ya filtrado, elegir un proveedor haria desaparecer sucursales del
  selector y el filtro de sucursal se volveria un no-op silencioso.
- Un lapso invertido (desde > hasta) avisa y NO filtra, en vez de devolver cero
  facturas sin explicacion. Una fecha invalida en la URL se ignora: se usa
  `parse_date`, que devuelve None en vez de tirar excepcion.
- El POST conserva los filtros en el query string. No es un requisito de
  correctitud (sin filtros el universo es mayor y las facturas elegidas validan
  igual), pero evita rearmar el filtro si hay un error de validacion.
- Se corrigio de paso el docstring del test, que decia US-4.12 cuando la US
  quedo registrada como US-3.13 en EP-03.
- Archivos: `treasury/views.py`, `templates/treasury/pay_debts_split.html`,
  `treasury/tests_sucursal_en_deuda.py` (+9 tests, 19 en total),
  `docs/epics/EP-03-tesoreria-central.md`.
- Tests: suite completa 621 OK (4 skips). `compileall` OK. Sin migraciones.
- Pendiente: la pantalla "pagar por proveedor" (paso 2) todavia no tiene filtro
  de sucursal ni de fechas ni subtotal. Es el mismo tratamiento y conviene
  hacerlo, pero se dejo fuera de este slice.

## 2026-08-14 - Aviso de duplicado al cargar y corte al pagar (US-3.15 y US-3.16)

- Los dos slices que atacan la causa de los 19 duplicados y los 10 pagos dobles.
- La clave de deteccion la definio tesoreria: proveedor + sucursal + fecha de
  factura + importe. Vive en un solo lugar (`treasury/services.py`) y la usan
  las tres pantallas: carga en caja, pago por proveedor y reparto de
  transferencia.
- Al CARGAR: avisa y deja guardar igual. El segundo envio es "Guardar de todos
  modos". Textual de la usuaria: "que largue el aviso y un cartel 'continua de
  todos modos o guardar de todos modos' pero deje continuar la carga". Dos
  facturas reales pueden coincidir en las cuatro cosas.
- Al PAGAR: corta el envio y pide un tilde aparte. Tambien textual: "si
  realmente esta duplicado el pago que te deje elegir solo uno". Mas duro que en
  la carga a proposito: pagar dos veces cuesta plata, cargar dos veces no.
- Excepcion que aparecio corriendo la suite: un test existente cargaba tres
  facturas del mismo proveedor, sucursal, fecha e importe, distinguidas solo por
  comprobante (F-0001/2/3), y la regla las marcaba como duplicadas. Es un falso
  positivo real: si TODAS tienen comprobante cargado y es DISTINTO, son facturas
  distintas y no hay nada que preguntar. Dentro de un proveedor el numero es
  unico por el constraint `unique_payable_reference_by_supplier`. Esa excepcion
  ahora es parte de la regla, en `_comprobantes_las_distinguen`.
- Ojo con la sutileza: el comprobante NO se usa para detectar (el 82% no lo
  tiene y hay proveedores que repiten numeracion con remiteros), pero cuando
  esta y difiere, DESCARTA. Son dos usos distintos del mismo dato.
- El aviso va dentro de la tarjeta del formulario, no como mensaje de Django:
  con HTMX se reemplaza solo `#form-card`, asi que un mensaje de afuera no se
  veria. Se agrego un bloque `aviso` a `cashops/partials/form_card.html`.
- Al volver con el aviso en la pantalla de reparto, las facturas ya tildadas
  siguen tildadas. Sin eso habria que marcar todo de nuevo para poder confirmar
  y nadie lo haria.
- Archivos: `treasury/services.py`, `treasury/forms.py`, `treasury/views.py`,
  `cashops/forms.py`, `cashops/views.py`,
  `templates/cashops/partials/form_card.html`,
  `templates/treasury/supplier_payment_batch.html`,
  `templates/treasury/pay_debts_split.html`,
  `cashops/tests_aviso_duplicado.py` (nuevo, 14 tests),
  `treasury/tests_pago_duplicado.py` (nuevo, 14 tests),
  `docs/epics/EP-03-tesoreria-central.md`.
- Tests: suite completa 649 OK (4 skips). Sin migraciones. `compileall` OK.
- Pendiente: falta el aviso de doble conteo en el egreso administrativo y el
  aviso de pago parcial cuando el importe sugerido es menor al saldo.

## 2026-08-14 - Aviso de pago parcial y de doble conteo (US-3.17)

- Dos avisos chicos que cierran el lote del dia.
- Pago parcial: el importe sugerido de cada linea es `min(saldo, sin_asignar)`.
  Cuando la transferencia no alcanza, tildar la linea tal cual viene deja la
  factura pagada a medias. Paso en produccion con una factura de $33.000
  precargada en $21.750. Ahora la linea dice cuanto quedaria debiendo.
- Egreso administrativo: la pantalla ahora aclara que NO cancela ninguna deuda y
  que si el gasto ya esta cargado como deuda se cuenta dos veces (la deuda suma
  al cargarse y el egreso vuelve a sumar), con link a "Pagar por proveedor".
- Es aviso y no bloqueo porque el egreso administrativo se usa de verdad: la
  usuaria lo emplea para alquileres, sueldos e impuestos, que no van como deuda.
  Confirmado por ella: "los egresos de tesoreria sin deuda registrada si los uso
  para los casos que decis vos".
- Se decidio NO cruzar automaticamente el egreso contra las deudas abiertas. Se
  midio en produccion: de 149 egresos administrativos, solo 7 tienen una deuda
  del mismo importe a +-5 dias, y ese cruce es ruido (las facturas de un
  proveedor son todas de $120.000 redondos, asi que un egreso "coincide" con
  hasta 7 deudas). Un aviso con ese nivel de falsos positivos se ignora.
- Se agrego soporte de `aviso` al form_card de treasury, igual que ya se hizo en
  el de cashops.
- Archivos: `treasury/views.py`, `templates/treasury/pay_debts_split.html`,
  `templates/treasury/partials/form_card.html`,
  `treasury/tests_pago_duplicado.py` (+3 tests, 17 en total),
  `docs/epics/EP-03-tesoreria-central.md`.
- Tests: suite completa 652 OK (4 skips). Sin migraciones. `compileall` OK.

## 2026-08-14 - Alcance del libro de efectivo central (US-3.18)

- Bug encontrado por la usuaria intentando anular los 7 egresos duplicados de
  junio: filtraba junio y solo le aparecian los del 26 en adelante.
- Causa: el listado cortaba en `[:100]` y `MovimientoCajaCentral.Meta.ordering`
  es `["-fecha", "-id"]`. En un mes con mas de 100 movimientos los primeros dias
  quedaban INALCANZABLES, porque la pantalla no tiene paginacion y el boton de
  anular vive en cada fila. No era un problema de datos ni de permisos.
- Junio tiene 149 egresos administrativos solo de ese tipo, asi que el corte
  actuaba siempre en ese mes.
- El aviso de truncamiento que ya existia no servia: comparaba `filtered_count`
  (que EXCLUYE anulados) contra `len(items)` (que los INCLUYE), o sea dos
  conjuntos distintos. Ahora compara contra el total del mismo queryset.
- El filtro por mes ya acota el volumen, asi que se listan todos. Queda un tope
  de seguridad de 500 y, cuando actua, la pantalla lo dice.
- Test de regresion: con 121 movimientos en el mes, el del dia 2 tiene que estar
  con su boton de anular. Con el tope en 100 el test falla, o sea que reproduce
  exactamente lo que reporto la usuaria.
- Archivos: `treasury/views.py`,
  `treasury/tests_libro_efectivo_alcance.py` (nuevo, 2 tests),
  `docs/epics/EP-03-tesoreria-central.md`.
- Tests: suite completa 654 OK (4 skips). Sin migraciones. `compileall` OK.

## 2026-08-14 - Mismo corte silencioso en el listado de banco (US-3.18, parte 2)

- Se reviso si el patron de US-3.18 estaba en otro lado y aparecio en
  `bank_movements_list`: cortaba en 50 con el mismo orden por fecha descendente.
- Diferencia importante con el libro de efectivo: esta pantalla NO acota por mes.
  Sin filtros lista todo el historico (hay movimientos con id > 1300), asi que
  quitar el tope habria empeorado la cosa. El tope se queda.
- Lo que se arreglo es que fuera usable: de 50 a 300, orden explicito, y el aviso
  ahora dice QUE HACER ("filtra por fecha, cuenta o proveedor para llegar al
  resto") en vez de solo informar cuantos quedaron afuera.
- Aca el aviso viejo si comparaba conjuntos comparables, a diferencia del libro
  de efectivo; el problema era el tope de 50 y un mensaje sin salida.
- Pendiente real: ninguna de las dos pantallas tiene paginacion de verdad. Con
  los filtros que tienen alcanza para el trabajo diario, pero si aparece un caso
  que necesite recorrer el historico completo, hay que paginar.
- Archivos: `treasury/views.py`, `treasury/tests_libro_efectivo_alcance.py`
  (+2 tests, 4 en total).
- Tests: suite completa 656 OK (4 skips). Sin migraciones. `compileall` OK.
