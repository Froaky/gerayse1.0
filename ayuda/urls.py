from django.urls import path

from . import views

app_name = "ayuda"

urlpatterns = [
    path("", views.portada, name="portada"),
    path("buscar/", views.buscar, name="buscar"),
    path("<slug:slug>/", views.guia, name="guia"),
]
