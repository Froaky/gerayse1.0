"""/docs/: guías de uso de Gerayse. Públicas: no piden login ni leen datos."""

from django.http import Http404
from django.shortcuts import render
from django.utils.safestring import mark_safe

from .busqueda import buscar as buscar_en_guias
from .busqueda import preguntas
from .guias import GUIAS, MODULOS, guia_por_slug, guias_del_modulo, hoja_de_la_marca

LARGO_MAXIMO_DE_LA_BUSQUEDA = 100


def _contexto(**extra) -> dict:
    # La hoja es un archivo del repo (docs/marca/), no algo que escriba un usuario.
    return {"hoja": mark_safe(hoja_de_la_marca()), **extra}


def portada(request):
    por_guia = {}
    for pregunta in preguntas():
        por_guia.setdefault(pregunta.guia.slug, []).append(pregunta)
    return render(
        request,
        "ayuda/portada.html",
        _contexto(
            seccion="portada",
            modulos=[(modulo, guias_del_modulo(modulo.slug)) for modulo in MODULOS],
            guias=GUIAS,
            preguntas_por_guia=[(guia, por_guia[guia.slug]) for guia in GUIAS if guia.slug in por_guia],
        ),
    )


def guia(request, slug):
    elegida = guia_por_slug(slug)
    if elegida is None:
        raise Http404("No hay una guía con ese nombre.")
    return render(request, elegida.template, _contexto(seccion="guia", guia=elegida))


def buscar(request):
    consulta = request.GET.get("q", "").strip()[:LARGO_MAXIMO_DE_LA_BUSQUEDA]
    return render(
        request,
        "ayuda/buscar.html",
        _contexto(seccion="buscar", q=consulta, resultados=buscar_en_guias(consulta) if consulta else []),
    )
