from django.urls import path

from . import views

app_name = "ayuda"

# Las páginas con nombre fijo van antes que `<slug>/`: una guía no puede llamarse
# "buscar" ni "novedades" (hay un test).
urlpatterns = [
    path("", views.portada, name="portada"),
    path("buscar/", views.buscar, name="buscar"),
    path("novedades/", views.novedades, name="novedades"),
    path("<slug:slug>/", views.guia, name="guia"),
]
