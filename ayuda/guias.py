"""Las guías de uso que se publican en /docs/ (sitio público, sin login).

Cada guía es un template de `ayuda/templates/ayuda/guias/`. Es la única copia:
cuando cambia una pantalla, se actualiza su guía en el mismo cambio. Para el PDF
se imprime la página desde el navegador (la hoja ya trae el modo impresión).

Todo lo que se publica acá lo puede leer cualquiera: ejemplos con datos
inventados, nunca nombres de clientes, empleados ni montos reales.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings

# La hoja de estilos de la marca es una sola (docs/marca/). La página la mete
# inline, como hace docs/marca/armar.py con los documentos.
HOJA_DE_LA_MARCA = Path(settings.BASE_DIR) / "docs" / "marca" / "gerayse-documento.css"


@dataclass(frozen=True)
class Modulo:
    slug: str
    nombre: str
    que_hace: str


@dataclass(frozen=True)
class Guia:
    slug: str
    titulo: str
    modulo: str
    para: str
    resumen: str
    actualizada: str

    @property
    def nombre_corto(self) -> str:
        """"Guía para cajeros", sin el módulo adelante."""
        corto = self.titulo.split(": ", 1)[-1]
        return corto[:1].upper() + corto[1:]

    @property
    def template(self) -> str:
        return f"ayuda/guias/{self.slug}.html"


MODULOS = [
    Modulo(
        "caja",
        "Caja de los locales",
        "Cada cajero abre su caja, carga las ventas por medio de cobro, los gastos y las facturas "
        "a pagar del turno, y la cierra contando el efectivo. Administración valida cada cierre "
        "(o lo devuelve con el motivo), ve las diferencias y sigue las cajas de todos los locales "
        "en el momento, con alertas por rubro.",
    ),
    Modulo(
        "tesoreria",
        "Tesorería",
        "Proveedores, deudas y pagos (transferencia, cheque, e-cheq o efectivo, de a una factura "
        "o varias juntas), cuentas bancarias con sus movimientos, caja fuerte por empresa, "
        "ventas con tarjeta contra lo acreditado, disponibilidades y cierre del mes, y reportes "
        "en PDF con la situación económica y financiera por período.",
    ),
    Modulo(
        "asistencia",
        "Asistencia del personal",
        "Carnets con QR que el cajero escanea al entrar y al salir, quién está trabajando en cada "
        "local, horarios de la semana, llegadas tarde, faltas y horas extra, y el Excel del mes "
        "listo para sueldos.",
    ),
]

GUIAS = [
    Guia(
        "caja-cajeros",
        "Caja: guía para cajeros",
        "caja",
        "Cajeros",
        "Abrir la caja, cargar ventas, egresos y facturas a pagar, traspasos, cierre contando el efectivo y validación.",
        "27 de noviembre de 2026",
    ),
    Guia(
        "tesoreria-administracion",
        "Tesorería: guía para la administración",
        "tesoreria",
        "Administración",
        "Validar las cajas, deudas y pagos a proveedores, bancos, caja fuerte, tarjetas, cierre del mes y reportes.",
        "27 de noviembre de 2026",
    ),
    Guia(
        "asistencia-administracion",
        "Asistencia: guía para la administración",
        "asistencia",
        "Administración",
        "Padrón, carnets, cómo va cada local, corregir marcas, horarios, reglas y el Excel del mes.",
        "30 de noviembre de 2026",
    ),
    Guia(
        "asistencia-encargados",
        "Asistencia: guía para encargados",
        "asistencia",
        "Encargados de local",
        "Cargar los horarios de la semana de tu local en la grilla.",
        "30 de noviembre de 2026",
    ),
    Guia(
        "asistencia-cajeros",
        "Asistencia: guía para cajeros",
        "asistencia",
        "Cajeros",
        "Fichar la entrada y la salida escaneando el carnet.",
        "26 de octubre de 2026",
    ),
]

_POR_SLUG = {guia.slug: guia for guia in GUIAS}


def guia_por_slug(slug: str) -> Guia | None:
    return _POR_SLUG.get(slug)


def guias_del_modulo(modulo: str) -> list[Guia]:
    return [guia for guia in GUIAS if guia.modulo == modulo]


@lru_cache(maxsize=1)
def hoja_de_la_marca() -> str:
    return HOJA_DE_LA_MARCA.read_text(encoding="utf-8")
