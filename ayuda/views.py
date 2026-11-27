"""/docs/: guías de uso de Gerayse. Públicas: no piden login ni leen datos."""

from django.http import Http404
from django.shortcuts import render
from django.templatetags.static import static
from django.utils.safestring import mark_safe

from .busqueda import buscar as buscar_en_guias
from .busqueda import preguntas
from .guias import GUIAS, MODULOS, guia_por_slug, guias_del_modulo, hoja_de_la_marca
from .novedades import por_mes, ultimas

LARGO_MAXIMO_DE_LA_BUSQUEDA = 100

# La entrada por rol de la portada: (el `para` de las guías, qué hace esa persona).
ROLES = [
    ("Cajeros", "Abrís y cerrás tu caja, cargás las ventas y los gastos del turno y fichás al personal con el carnet."),
    ("Encargados de local", "Cargás los horarios de la semana de tu local."),
    ("Administración", "Validás los cierres, llevás la tesorería y seguís la asistencia de todos los locales."),
]


def _contexto(request, **extra) -> dict:
    return {
        # La hoja es un archivo del repo (docs/marca/), no algo que escriba un usuario.
        "hoja": mark_safe(hoja_de_la_marca()),
        # Para la vista previa del enlace (WhatsApp y demás): direcciones completas.
        "url_completa": request.build_absolute_uri(request.path),
        "imagen_de_vista_previa": request.build_absolute_uri(static("ayuda/vista-previa.png")),
        **extra,
    }


def portada(request):
    por_guia = {}
    for pregunta in preguntas():
        por_guia.setdefault(pregunta.guia.slug, []).append(pregunta)
    return render(
        request,
        "ayuda/portada.html",
        _contexto(
            request,
            seccion="portada",
            roles=[(rol, que_hace, [guia for guia in GUIAS if guia.para == rol]) for rol, que_hace in ROLES],
            modulos={modulo.slug: modulo for modulo in MODULOS},
            guias_por_modulo={modulo.slug: guias_del_modulo(modulo.slug) for modulo in MODULOS},
            guias=GUIAS,
            preguntas_por_guia=[(guia, por_guia[guia.slug]) for guia in GUIAS if guia.slug in por_guia],
            novedades=ultimas(3),
        ),
    )


def guia(request, slug):
    elegida = guia_por_slug(slug)
    if elegida is None:
        raise Http404("No hay una guía con ese nombre.")
    return render(
        request,
        elegida.template,
        _contexto(
            request,
            seccion="guia",
            guia=elegida,
            titulo_de_vista_previa=f"{elegida.titulo} | Gerayse",
            descripcion_de_vista_previa=elegida.resumen,
        ),
    )


def buscar(request):
    consulta = request.GET.get("q", "").strip()[:LARGO_MAXIMO_DE_LA_BUSQUEDA]
    return render(
        request,
        "ayuda/buscar.html",
        _contexto(request, seccion="buscar", q=consulta, resultados=buscar_en_guias(consulta) if consulta else []),
    )


def novedades(request):
    return render(
        request,
        "ayuda/novedades.html",
        _contexto(
            request,
            seccion="novedades",
            meses=por_mes(),
            titulo_de_vista_previa="Novedades de Gerayse",
            descripcion_de_vista_previa="Qué cambió en el sistema y cuándo.",
        ),
    )
