from datetime import date

from django import forms
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from .models import ConfiguracionSistema
from .service_notice import MESES

MESES_ATRAS = 4     # para registrar tarde un pago atrasado
MESES_ADELANTE = 2  # y para registrar un pago adelantado


def _sumar_meses(primero_de_mes: date, cantidad: int) -> date:
    indice = primero_de_mes.year * 12 + primero_de_mes.month - 1 + cantidad
    return date(indice // 12, indice % 12 + 1, 1)


def opciones_de_mes_pagado(hoy: date, actual: date | None) -> list[tuple[str, str]]:
    """Meses para elegir el ultimo pagado: unos meses atras y unos adelante del actual.

    Si el valor guardado quedo fuera de ese rango, se agrega para no perderlo al guardar.
    """
    este_mes = hoy.replace(day=1)
    meses = {_sumar_meses(este_mes, k) for k in range(-MESES_ATRAS, MESES_ADELANTE + 1)}
    if actual:
        meses.add(actual.replace(day=1))
    opciones = [("", "Ninguno registrado")]
    for mes in sorted(meses):
        opciones.append((mes.isoformat(), f"{MESES[mes.month - 1].capitalize()} de {mes.year}"))
    return opciones


class ConfiguracionSistemaForm(forms.ModelForm):
    mes_pagado = forms.TypedChoiceField(
        required=False, coerce=date.fromisoformat, empty_value=None
    )

    class Meta:
        model = ConfiguracionSistema
        fields = ("mes_pagado", "aviso_vencimiento_activo", "servicio_vencido")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo_modelo = ConfiguracionSistema._meta.get_field("mes_pagado")
        actual = self.instance.mes_pagado
        campo = self.fields["mes_pagado"]
        campo.label = campo_modelo.verbose_name
        campo.help_text = campo_modelo.help_text
        campo.choices = opciones_de_mes_pagado(timezone.localdate(), actual)
        self.initial["mes_pagado"] = actual.replace(day=1).isoformat() if actual else ""


@admin.register(ConfiguracionSistema)
class ConfiguracionSistemaAdmin(admin.ModelAdmin):
    """Una sola fila, solo para superusuarios: se edita, no se agrega ni se borra."""

    form = ConfiguracionSistemaForm
    fields = ("mes_pagado", "aviso_vencimiento_activo", "servicio_vencido")

    def changelist_view(self, request, extra_context=None):
        # Con una sola fila, el listado sobra: se entra directo a editarla.
        if not self.has_change_permission(request):
            return super().changelist_view(request, extra_context)
        configuracion = ConfiguracionSistema.cargar()
        return redirect(reverse("admin:core_configuracionsistema_change", args=[configuracion.pk]))

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return (
            request.user.is_active
            and request.user.is_superuser
            and not ConfiguracionSistema.objects.exists()
        )

    def has_delete_permission(self, request, obj=None):
        return False
