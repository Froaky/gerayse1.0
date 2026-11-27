"""Ayuda de cada pantalla: a qué parte de qué guía lleva el botón «Ayuda» del menú.

La pantalla se identifica por el nombre de su URL (`asistencia:horarios`). Una
misma pantalla puede tener una guía distinta según quién la mira: en Horarios, la
administración va a su guía y el encargado a la suya. Una pantalla que no está
acá lleva a la portada de las guías.

Cuando se suma una pantalla a un módulo que ya tiene guía, se suma acá en el
mismo cambio (hay un test que lo exige).
"""

from django.urls import reverse

from asistencia.permissions import can_administrar, can_cargar_horarios

from .guias import guia_por_slug

ADMINISTRACION, ENCARGADO, CAJERO = "administracion", "encargado", "cajero"

_ASISTENCIA_ADMIN = "asistencia-administracion"
_ASISTENCIA_ENCARGADOS = "asistencia-encargados"
_ASISTENCIA_CAJEROS = "asistencia-cajeros"


def _administracion(ancla: str) -> dict:
    return {ADMINISTRACION: (_ASISTENCIA_ADMIN, ancla)}


# {pantalla: {quién la mira: (guía, sección)}}
AYUDA_POR_PANTALLA = {
    "asistencia:inicio": {
        ADMINISTRACION: (_ASISTENCIA_ADMIN, ""),
        ENCARGADO: (_ASISTENCIA_ENCARGADOS, ""),
        CAJERO: (_ASISTENCIA_CAJEROS, ""),
    },
    "asistencia:fichar": {
        ADMINISTRACION: (_ASISTENCIA_ADMIN, "fichar"),
        ENCARGADO: (_ASISTENCIA_CAJEROS, "fichar"),
        CAJERO: (_ASISTENCIA_CAJEROS, "fichar"),
    },
    "asistencia:horarios": {
        ADMINISTRACION: (_ASISTENCIA_ADMIN, "horarios"),
        ENCARGADO: (_ASISTENCIA_ENCARGADOS, "cargar"),
    },
    "asistencia:reglas": _administracion("horarios"),
    "asistencia:empleado_list": _administracion("personal"),
    "asistencia:empleado_create": _administracion("personal"),
    "asistencia:empleado_update": _administracion("personal"),
    "asistencia:empleado_baja": _administracion("personal"),
    "asistencia:empleado_reactivar": _administracion("personal"),
    "asistencia:empleado_importar": _administracion("personal"),
    "asistencia:empleado_importar_confirmar": _administracion("personal"),
    "asistencia:carnets": _administracion("carnets"),
    "asistencia:carnets_celular": _administracion("carnets"),
    "asistencia:carnet_empleado": _administracion("carnets"),
    "asistencia:carnet_celular": _administracion("carnets"),
    "asistencia:carnet_anular": _administracion("carnets"),
    "asistencia:por_local": _administracion("por-local"),
    "asistencia:marca_list": _administracion("correcciones"),
    "asistencia:marca_create": _administracion("correcciones"),
    "asistencia:marca_anular": _administracion("correcciones"),
    "asistencia:excel": _administracion("excel"),
}


def quien_mira(usuario) -> str:
    if can_administrar(usuario):
        return ADMINISTRACION
    if can_cargar_horarios(usuario):
        return ENCARGADO
    return CAJERO


def url_de_la_guia(slug: str, ancla: str = "") -> str:
    base = reverse("ayuda:guia", args=[slug])
    return f"{base}#{ancla}" if ancla else base


def ayuda_de_la_pantalla(pantalla: str, usuario) -> str:
    """La URL de la ayuda de una pantalla para ese usuario; la portada si no tiene."""
    destino = AYUDA_POR_PANTALLA.get(pantalla, {}).get(quien_mira(usuario))
    if destino is None or guia_por_slug(destino[0]) is None:
        return reverse("ayuda:portada")
    return url_de_la_guia(*destino)
