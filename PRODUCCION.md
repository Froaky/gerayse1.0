# Notas para puesta en produccion

## Boton "Reiniciar datos" — ahora gateado por entorno (no requiere borrar codigo)

El reinicio destructivo de datos operativos (`cashops:reset_operational_data`) borra TODO
el estado operativo/financiero (cajas, movimientos, cierres, cuentas por pagar, efectivo
central, etc.) sin scope de empresa. Es una herramienta de testing.

Desde 2026-07-03 esta protegido por el setting `ENABLE_DANGER_RESET`:

- Por defecto sigue a `DEBUG` (`ENABLE_DANGER_RESET = env.bool("ENABLE_DANGER_RESET", default=DEBUG)`).
- En produccion, con `DEBUG=False`, la vista responde **404** y el boton no se renderiza
  en ningun template (menu Config, Empresas, Disponibilidades).
- Ya **no** hace falta borrar codigo a mano antes del deploy.

### Como habilitarlo puntualmente en un entorno controlado

Setear la variable de entorno `ENABLE_DANGER_RESET=True`. Volver a `False` (o quitarla)
para dejarlo inaccesible.

### Verificacion en produccion

Confirmar en el entorno productivo que:

- `DEBUG=False`.
- `ENABLE_DANGER_RESET` NO esta seteada en `True`.
- `GET /config/reiniciar/` responde 404.

---

_Nota actualizada el 2026-07-03: el boton dejo de depender de una eliminacion manual de codigo
y pasa a estar controlado por entorno (`ENABLE_DANGER_RESET`)._

---

## Aviso de vencimiento del servicio (cartel al administrador)

El alojamiento vence el **9 de cada mes**. Del 2 al 9 aparece arriba de todas las
pantallas un cartel que informa la fecha y pide regularizar el saldo del mes:

| Dias | Tono | Ejemplo |
|---|---|---|
| del 2 al 5 (faltan 7 a 4) | ambar | "El servicio de alojamiento de Gerayse vence el 9 de septiembre de 2026. Quedan 6 dias. Para evitar la interrupcion del sistema, regularice el saldo del mes antes de esa fecha." |
| del 6 al 9 (faltan 3 a 0) | rojo | mismo texto; el dia 9 dice "vence hoy, 9 de septiembre de 2026". |
| desde el 10, si el mes no figura pagado | rojo | "El servicio de alojamiento de Gerayse se encuentra vencido." todos los dias, hasta registrar el pago (ver "Mes pagado" abajo). |
| desde el 10, con el mes pagado | nada | Vuelve el 2 del mes siguiente. |

El aviso del 2 al 9 lo ve SOLO el administrador (superusuario o rol
`ADMIN`/`ADMINISTRADOR`): cajeros y tesoreria no lo ven. El de vencido lo ven tambien
quienes leen tesoreria. Trato de usted, sin nombres propios. Habla del "servicio de
alojamiento", nunca de "la base de datos": es un aviso de continuidad del servicio, no
una amenaza sobre los datos del cliente.

**No hay nada que configurar.** Se activa solo, todos los meses, con el deploy. La
variable `SERVICE_NOTICE_DUE_DAY` (default `9`) existe unicamente para dos casos:

- apagarlo (por ejemplo si pagan varios meses por adelantado): `SERVICE_NOTICE_DUE_DAY=0`;
- correr el dia si cambia el vencimiento: `SERVICE_NOTICE_DUE_DAY=15`.

Railway reinicia el servicio al cambiar variables; no hace falta deploy. Un dia que el
mes no tiene (31 en febrero) se corre al ultimo dia del mes.

**Apagarlo desde el sistema (sin tocar Railway).** Un superusuario entra a `/admin/` ->
"Configuracion del sistema" y destilda "Mostrar aviso de vencimiento del servicio".
Aplica de inmediato a todos los administradores; volver a tildarlo lo reactiva. Es un
modelo nuevo (`core.ConfiguracionSistema`, una sola fila) y lleva migracion
`core/0001`: crea una tabla vacia, no toca datos existentes. Sin fila vale el default
(activo). Ojo: `SERVICE_NOTICE_DUE_DAY=0` sigue apagandolo por entorno y manda sobre el
interruptor, asi que para que el interruptor mande hay que dejar la variable en `9` (o
borrarla).

**Mes pagado (desde 10/12/2026).** En `/admin/` -> "Configuracion del sistema" esta
"Ultimo mes pagado" (desplegable de meses). Desde el dia siguiente al vencimiento, si
ese mes no figura pagado, sale solo y todos los dias, en rojo y arriba de todas las
pantallas: "El servicio de alojamiento de Gerayse se encuentra vencido." Cuando pagan,
se elige el mes y el cartel se va. Si se registra antes del 9, ese mes no sale ni el
aviso del 2 al 9 ni el de vencido.

- Sin ningun mes registrado, todo vencimiento pasado cuenta como impago: al desplegar,
  si diciembre ya esta pagado, hay que elegir "Diciembre de 2026" enseguida.
- Lo ven el administrador y todo usuario con lectura de tesoreria. Los cajeros no.
- Depende del aviso mensual: con `SERVICE_NOTICE_DUE_DAY=0` o con "Mostrar aviso de
  vencimiento del servicio" destildado, no sale solo. En la base de demo conviene
  destildarlo o registrar un mes, para que no salga en rojo frente a un prospecto.
- Migracion `core/0003`: agrega la columna vacia; no toca datos.

**Servicio vencido (tilde manual).** El tilde "Servicio vencido" del mismo formulario
fuerza el cartel rojo todos los dias, aunque el mes figure pagado y aunque el aviso
mensual este apagado, hasta destildarlo.

- No tiene fecha a proposito: si queda tildado mas de un mes, no dice un mes equivocado.
- No bloquea ninguna operacion.
- Migracion `core/0002`: agrega la columna con default destildado; no toca datos.
- Ojo: el mes pagado y el tilde los puede cambiar cualquier superusuario, incluida la
  cuenta `admin` compartida.
