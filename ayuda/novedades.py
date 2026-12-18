"""Novedades de Gerayse: qué cambió en el sistema y cuándo, contado para quien lo usa.

Se publica en /docs/novedades/ (sitio público). Cada entrada lleva la fecha en
que el cambio quedó disponible para todos, no la fecha en que se programó. Va lo
que alguien que usa el sistema puede ver o hacer distinto; arreglos internos no.

Como todo /docs/: sin nombres de clientes, de empleados ni montos reales.
"""

from dataclasses import dataclass
from datetime import date

from .guias import MODULOS, guia_por_slug
from .pantallas import url_de_la_guia

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
GENERAL = "general"
_NOMBRE_DEL_MODULO = {modulo.slug: modulo.nombre for modulo in MODULOS} | {GENERAL: "Todo el sistema"}


@dataclass(frozen=True)
class Novedad:
    fecha: date
    modulo: str  # slug de un módulo de `MODULOS`, o GENERAL
    titulo: str
    texto: str
    guia: str = ""  # slug de la guía donde se explica, si hay
    ancla: str = ""

    @property
    def fecha_larga(self) -> str:
        return f"{self.fecha.day} de {MESES[self.fecha.month - 1]} de {self.fecha.year}"

    @property
    def mes(self) -> str:
        return f"{MESES[self.fecha.month - 1].capitalize()} de {self.fecha.year}"

    @property
    def modulo_nombre(self) -> str:
        return _NOMBRE_DEL_MODULO[self.modulo]

    @property
    def url(self) -> str:
        """Dónde se explica; vacío si todavía no hay guía de ese módulo."""
        if not self.guia or guia_por_slug(self.guia) is None:
            return ""
        return url_de_la_guia(self.guia, self.ancla)


# De la más nueva a la más vieja.
NOVEDADES = [
    Novedad(
        date(2026, 12, 18),
        "tesoreria",
        "Nuevo Inicio de tesorería, Devengado y Percibido",
        "Al entrar ves las Disponibilidades a la fecha: caja fuerte, banco, el total y lo "
        "pendiente de acreditación. En Devengado y Percibido tenés, en cuadros, las ventas, los "
        "gastos, la deuda pendiente y el margen del período, y lo que se movió de verdad en "
        "caja y en banco. Podés tildar varias sucursales a la vez. El tablero de siempre sigue "
        "en Ver análisis completo.",
        "tesoreria-administracion",
        "inicio",
    ),
    Novedad(
        date(2026, 12, 18),
        "tesoreria",
        "Ver composición de cada número y libro de Tesorería",
        "Cada cuadro de Devengado y Percibido tiene Ver composición, que abre el detalle "
        "renglón por renglón: fecha, sucursal, concepto, rubro, proveedor, importe, estado del "
        "pago, de dónde salió la plata y comprobante. La pantalla Tesorería suma el libro de "
        "ingresos y egresos de la caja fuerte, con el saldo acumulado.",
        "tesoreria-administracion",
        "inicio",
    ),
    Novedad(
        date(2026, 12, 11),
        "tesoreria",
        "Modificar rubro desde la composición",
        "En Ver composición de un rubro, cada registro tiene el botón Modificar rubro: elegís "
        "el rubro correcto y pasa ahí con todo lo demás igual (importe, fecha, local, mes y "
        "pagos). Sirve para facturas ya pagadas, gastos de caja y egresos de caja fuerte o banco.",
        "tesoreria-administracion",
        "inicio",
    ),
    Novedad(
        date(2026, 12, 7),
        "caja",
        "Seguimiento de cajas más rápido",
        "Seguimiento ahora muestra las cajas de a 50, las más nuevas primero, y abre mucho más "
        "rápido. Con Siguiente pasás a las anteriores; los filtros de estado, fechas y locales "
        "se mantienen al cambiar de página.",
        "caja-cajeros",
        "seguimiento",
    ),
    Novedad(
        date(2026, 11, 30),
        "asistencia",
        "Cargar horarios de días pasados",
        "Administración puede habilitar que los encargados carguen los horarios de días que ya "
        "pasaron, desde una fecha. Sirve para completar un mes que arrancó sin horarios. Cuando "
        "terminan, se vuelve a cerrar.",
        "asistencia-administracion",
        "horarios",
    ),
    Novedad(
        date(2026, 11, 27),
        "caja",
        "Guía de caja para cajeros",
        "El turno completo, paso a paso y con las pantallas: abrir la caja, cargar ventas y "
        "gastos, traspasos, el cierre y qué hacer si te devuelven una caja rechazada.",
        "caja-cajeros",
    ),
    Novedad(
        date(2026, 11, 27),
        "tesoreria",
        "Guía de tesorería para la administración",
        "Validar las cajas de los locales, proveedores y deudas, pagos, bancos, caja fuerte, "
        "tarjetas, el cierre del mes y los reportes, con las pantallas de cada paso.",
        "tesoreria-administracion",
    ),
    Novedad(
        date(2026, 11, 27),
        GENERAL,
        "Guías de uso con buscador",
        "Las guías de uso ahora están en una sola página, abierta a cualquiera, con buscador y "
        "preguntas frecuentes. Desde el sistema, el botón Ayuda del menú abre la guía de la "
        "pantalla que estás mirando.",
    ),
    Novedad(
        date(2026, 11, 25),
        "asistencia",
        "Horarios de la semana, llegadas tarde y faltas",
        "Cada local carga a qué hora entra cada persona en una grilla por semana, con sus "
        "francos. Con eso, el Excel del mes marca las llegadas tarde y las faltas. Los días sin "
        "horario cargado no cuentan como falta ni como llegada tarde.",
        "asistencia-administracion",
        "horarios",
    ),
    Novedad(
        date(2026, 11, 25),
        "asistencia",
        "Resumen del mes y horas extra en el Excel",
        "El Excel del mes suma una hoja Resumen con las horas trabajadas, las horas extra, las "
        "llegadas tarde y las faltas de cada persona. La jornada diaria y la tolerancia de "
        "llegadas tarde se definen por empresa.",
        "asistencia-administracion",
        "excel",
    ),
    Novedad(
        date(2026, 11, 13),
        "caja",
        "Un cajero puede abrir caja en más de un local",
        "A un cajero fijo se le pueden tildar otros locales donde trabaja. Abre caja y ficha "
        "asistencia en cualquiera de ellos, y al abrir elige en cuál está.",
        "caja-cajeros",
        "varios-locales",
    ),
    Novedad(
        date(2026, 11, 5),
        "tesoreria",
        "Egresos en efectivo, uno por uno",
        "En Reportes hay una pantalla con todo lo que salió en efectivo, de la caja fuerte y de "
        "las cajas de los locales, operación por operación. Se filtra por fecha, sucursal y "
        "rubro, y se baja a Excel con una columna para ir tildando lo conciliado.",
        "tesoreria-administracion",
        "reportes",
    ),
    Novedad(
        date(2026, 11, 5),
        "tesoreria",
        "Repartir un egreso entre sucursales",
        "Un egreso de tesorería o un débito del banco se puede repartir entre sucursales con una "
        "clave de reparto, que dice qué porcentaje le toca a cada una. El sistema registra la "
        "parte de cada sucursal.",
        "tesoreria-administracion",
        "bancos",
    ),
    Novedad(
        date(2026, 10, 27),
        "asistencia",
        "Carnets para el celular",
        "Además del carnet impreso, cada persona puede tener el suyo en el celular. Se bajan de a "
        "uno o varios juntos, listos para mandar por WhatsApp.",
        "asistencia-administracion",
        "carnets",
    ),
    Novedad(
        date(2026, 10, 26),
        "asistencia",
        "Asistencia del personal con carnets QR",
        "Módulo nuevo. Cada persona tiene un carnet con QR que el cajero escanea con la cámara "
        "del celular al entrar y al salir. Administración ve quién está trabajando en cada "
        "local, corrige las marcas olvidadas y baja el Excel del mes.",
        "asistencia-administracion",
    ),
    Novedad(
        date(2026, 10, 26),
        GENERAL,
        "Más cómodo en el celular",
        "El menú se pliega, los botones y los campos son más grandes y los listados y las cifras "
        "se acomodan al ancho de la pantalla. En la computadora no cambia nada.",
    ),
    Novedad(
        date(2026, 10, 14),
        "tesoreria",
        "Reportes en PDF",
        "La situación económica, la situación financiera y el desglose de deudas se bajan en "
        "PDF, por empresa, por sucursal o en general.",
        "tesoreria-administracion",
        "reportes",
    ),
]


def ultimas(cuantas: int) -> list[Novedad]:
    return NOVEDADES[:cuantas]


def por_mes() -> list[tuple[str, list[Novedad]]]:
    """Las novedades agrupadas por mes, en el orden en que están cargadas."""
    grupos: list[tuple[str, list[Novedad]]] = []
    for novedad in NOVEDADES:
        if grupos and grupos[-1][0] == novedad.mes:
            grupos[-1][1].append(novedad)
        else:
            grupos.append((novedad.mes, [novedad]))
    return grupos
