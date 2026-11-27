from django import template

from ayuda.capturas import CAPTURAS
from ayuda.pantallas import ayuda_de_la_pantalla

register = template.Library()


@register.simple_tag(takes_context=True)
def ayuda_de_esta_pantalla(context) -> str:
    """Adónde lleva el botón «Ayuda» del menú desde la pantalla que se está viendo."""
    request = context.get("request")
    pantalla = getattr(getattr(request, "resolver_match", None), "view_name", "") or ""
    return ayuda_de_la_pantalla(pantalla, getattr(request, "user", None))


@register.inclusion_tag("ayuda/_captura.html")
def captura(nombre: str, leyenda: str = "") -> dict:
    """Una pantalla real del sistema (datos inventados), con su leyenda. Un
    nombre que no está en `CAPTURAS` rompe el render: mejor que una imagen rota."""
    return {"captura": CAPTURAS[nombre], "leyenda": leyenda}
