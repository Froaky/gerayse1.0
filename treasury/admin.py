from decimal import Decimal

from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.forms.models import BaseInlineFormSet

from .models import (
    AcreditacionTarjeta,
    CajaCentral,
    CambioRubro,
    CategoriaCuentaPagar,
    ClaveReparto,
    ClaveRepartoSucursal,
    CierreMensualTesoreria,
    CompromisoEspecial,
    CuentaBancaria,
    CuentaPorPagar,
    DescuentoAcreditacion,
    LotePOS,
    MovimientoBancario,
    MovimientoCajaCentral,
    ObjetivoRubroEconomico,
    PagoTesoreria,
    Proveedor,
    SaldoInicialCuentaBancaria,
)


class TreasuryNoDeleteAdminMixin:
    def has_delete_permission(self, request, obj=None):
        return False

    def delete_model(self, request, obj):
        raise PermissionDenied("El borrado fisico esta deshabilitado para tesoreria.")

    def delete_queryset(self, request, queryset):
        raise PermissionDenied("El borrado masivo esta deshabilitado para tesoreria.")


class TreasuryReadOnlyAdminMixin(TreasuryNoDeleteAdminMixin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CajaCentral)
class CajaCentralAdmin(admin.ModelAdmin):
    list_display = ("nombre", "sucursal", "activo", "creado_en")
    list_filter = ("activo", "sucursal")
    search_fields = ("nombre", "sucursal__nombre", "sucursal__codigo")
    autocomplete_fields = ("sucursal",)


@admin.register(MovimientoCajaCentral)
class MovimientoCajaCentralAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("fecha", "caja_central", "tipo", "monto", "concepto", "creado_por", "creado_en")
    list_filter = ("tipo", "fecha", "caja_central")
    search_fields = ("concepto", "observaciones", "caja_central__nombre")
    autocomplete_fields = ("caja_central", "creado_por")


@admin.register(Proveedor)
class ProveedorAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        "razon_social",
        "identificador_fiscal",
        "contacto",
        "activo",
        "es_interno",
        "sucursal_vendedora",
        "creado_en",
    )
    list_filter = ("activo", "es_interno")
    search_fields = ("razon_social", "identificador_fiscal", "contacto", "email")
    autocomplete_fields = ("creado_por",)
    # US-3.20: lo marca el comando de regularizacion, que deja informe y lote.
    # Tildarlo a mano haria que las facturas del proveedor se den por pagadas
    # sin mover fondos, sin rastro de quien lo decidio.
    readonly_fields = ("es_interno",)


@admin.register(CategoriaCuentaPagar)
class CategoriaCuentaPagarAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    list_display = ("nombre", "rubro_operativo", "activo", "creado_en")
    list_filter = ("activo", "rubro_operativo")
    search_fields = ("nombre", "rubro_operativo__nombre")
    autocomplete_fields = ("rubro_operativo", "creado_por")


@admin.register(ObjetivoRubroEconomico)
class ObjetivoRubroEconomicoAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    list_display = ("rubro_operativo", "sucursal", "porcentaje_objetivo", "vigencia_desde", "vigencia_hasta", "activo")
    list_filter = ("activo", "sucursal", "vigencia_desde")
    search_fields = ("rubro_operativo__nombre", "sucursal__nombre", "sucursal__codigo")
    autocomplete_fields = ("rubro_operativo", "sucursal", "creado_por", "actualizado_por")


@admin.register(CuentaBancaria)
class CuentaBancariaAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    list_display = ("nombre", "banco", "tipo_cuenta", "numero_cuenta", "empresa", "activa")
    list_filter = ("activa", "tipo_cuenta", "banco", "empresa")
    search_fields = ("nombre", "banco", "numero_cuenta", "alias", "cbu")
    autocomplete_fields = ("creado_por",)


@admin.register(SaldoInicialCuentaBancaria)
class SaldoInicialCuentaBancariaAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("cuenta_bancaria", "fecha_referencia", "importe", "importe_anterior", "creado_por", "actualizado_por")
    list_filter = ("fecha_referencia", "cuenta_bancaria")
    search_fields = ("cuenta_bancaria__nombre", "cuenta_bancaria__banco", "motivo", "motivo_correccion")
    autocomplete_fields = ("cuenta_bancaria", "creado_por", "actualizado_por")


@admin.register(CuentaPorPagar)
class CuentaPorPagarAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "proveedor",
        "categoria",
        "rubro_operativo",
        "concepto",
        "periodo_referencia",
        "fecha_vencimiento",
        "importe_total",
        "saldo_pendiente",
        "estado",
    )
    list_filter = ("estado", "categoria__rubro_operativo", "categoria", "periodo_referencia", "fecha_vencimiento")
    search_fields = (
        "proveedor__razon_social",
        "concepto",
        "referencia_comprobante",
        "categoria__rubro_operativo__nombre",
    )
    autocomplete_fields = ("proveedor", "categoria", "creado_por", "anulada_por")
    readonly_fields = (
        "proveedor",
        "categoria",
        "concepto",
        "referencia_comprobante",
        "fecha_emision",
        "fecha_vencimiento",
        "periodo_referencia",
        "importe_total",
        "saldo_pendiente",
        "estado",
        "observaciones",
        "creado_por",
        "creado_en",
        "actualizado_en",
        "anulada_por",
        "anulada_en",
        "motivo_anulacion",
    )

    @admin.display(description="Rubro")
    def rubro_operativo(self, obj):
        return obj.categoria.rubro_label


@admin.register(CompromisoEspecial)
class CompromisoEspecialAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    list_display = ("tipo", "concepto", "estado", "monto_estimado", "vencimiento", "sucursal", "requiere_autorizacion")
    list_filter = ("tipo", "estado", "requiere_autorizacion", "sucursal")
    search_fields = ("concepto", "organismo", "beneficiario", "expediente", "sustento_referencia")
    autocomplete_fields = (
        "cuenta_por_pagar",
        "sucursal",
        "autorizado_por",
        "creado_por",
        "actualizado_por",
    )


@admin.register(PagoTesoreria)
class PagoTesoreriaAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "cuenta_por_pagar",
        "cuenta_bancaria",
        "medio_pago",
        "fecha_pago",
        "monto",
        "estado",
        "estado_bancario",
    )
    list_filter = ("estado", "estado_bancario", "medio_pago", "fecha_pago", "cuenta_bancaria")
    search_fields = ("referencia", "cuenta_por_pagar__concepto", "cuenta_por_pagar__proveedor__razon_social")
    autocomplete_fields = ("cuenta_por_pagar", "cuenta_bancaria", "creado_por", "anulado_por")
    readonly_fields = (
        "cuenta_por_pagar",
        "cuenta_bancaria",
        "medio_pago",
        "fecha_pago",
        "fecha_diferida",
        "monto",
        "referencia",
        "observaciones",
        "estado",
        "estado_bancario",
        "observacion_bancaria",
        "creado_por",
        "creado_en",
        "anulado_por",
        "anulado_en",
        "motivo_anulacion",
    )


@admin.register(MovimientoBancario)
class MovimientoBancarioAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("fecha", "cuenta_bancaria", "tipo", "estado", "origen", "monto", "concepto", "facturas_pagadas")
    list_filter = ("estado", "tipo", "origen", "fecha", "cuenta_bancaria")
    search_fields = ("concepto", "referencia", "observaciones")
    autocomplete_fields = ("cuenta_bancaria", "creado_por")

    @admin.display(description="Facturas pagadas")
    def facturas_pagadas(self, obj):
        # US-4.10: un movimiento puede pagar varias facturas.
        return obj.pagos.count()


@admin.register(LotePOS)
class LotePOSAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("fecha_lote", "operador", "terminal", "cuenta_bancaria", "total_lote")
    list_filter = ("fecha_lote", "operador", "cuenta_bancaria")
    search_fields = ("operador", "terminal", "observaciones")
    autocomplete_fields = ("cuenta_bancaria", "creado_por")


@admin.register(AcreditacionTarjeta)
class AcreditacionTarjetaAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("fecha_acreditacion", "cuenta_bancaria", "canal", "monto_acreditado")
    list_filter = ("movimiento_bancario__fecha", "movimiento_bancario__cuenta_bancaria", "canal")
    search_fields = ("canal", "referencia_externa", "observaciones")
    autocomplete_fields = ("movimiento_bancario", "lote_pos", "creado_por")


@admin.register(DescuentoAcreditacion)
class DescuentoAcreditacionAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("acreditacion", "tipo", "monto", "descripcion")
    list_filter = ("tipo",)
    search_fields = ("descripcion", "acreditacion__referencia_externa", "acreditacion__canal")
    autocomplete_fields = ("acreditacion", "creado_por")


@admin.register(CierreMensualTesoreria)
class CierreMensualTesoreriaAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    """VALVULA DE ESCAPE. Un mes cerrado bloquea abrir cajas con fecha de ese
    periodo, y no hay pantalla de reapertura. Si se cerro un mes por error, un
    superusuario puede destildar 'cerrado' aca para desbloquear la operacion.
    Es una herramienta de emergencia, no de uso diario: el resto de los campos
    (saldos congelados) queda de solo lectura para no falsear la foto."""

    list_display = ("mes", "cerrado", "saldo_final_efectivo", "cerrado_por", "cerrado_en")
    list_filter = ("cerrado",)
    ordering = ("-mes",)
    readonly_fields = (
        "mes",
        "saldo_inicial_efectivo",
        "saldo_final_efectivo",
        "saldos_bancarios_json",
        "sucursal",
        "cerrado_por",
        "cerrado_en",
    )
    fields = readonly_fields + ("cerrado", "observaciones")

    def has_add_permission(self, request):
        # El cierre se crea unicamente desde el servicio close_treasury_month.
        return False



class ClaveRepartoSucursalFormSet(BaseInlineFormSet):
    """Una clave tiene que sumar 100 % y usar sucursales de su empresa: si no,
    repartir un egreso dejaria plata sin imputar o en otra empresa."""

    def clean(self):
        super().clean()
        total = Decimal("0")
        filas = 0
        empresa_id = self.instance.empresa_id
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            filas += 1
            total += form.cleaned_data.get("porcentaje") or Decimal("0")
            sucursal = form.cleaned_data.get("sucursal")
            if sucursal is not None and empresa_id and sucursal.empresa_id != empresa_id:
                raise ValidationError(f"La sucursal {sucursal} no es de la empresa de la clave.")
        if filas and total != Decimal("100"):
            raise ValidationError(f"Los porcentajes suman {total} % y tienen que sumar 100 %.")
        if not filas:
            raise ValidationError("La clave necesita al menos una sucursal.")


class ClaveRepartoSucursalInline(admin.TabularInline):
    model = ClaveRepartoSucursal
    formset = ClaveRepartoSucursalFormSet
    extra = 0
    min_num = 1
    fields = ("sucursal", "porcentaje")


@admin.register(ClaveReparto)
class ClaveRepartoAdmin(TreasuryNoDeleteAdminMixin, admin.ModelAdmin):
    """Claves para repartir egresos entre sucursales (impuestos, sueldos de
    estructura). Sin borrado: se desactivan."""

    list_display = ("nombre", "empresa", "activa", "creado_en")
    list_filter = ("activa", "empresa")
    inlines = (ClaveRepartoSucursalInline,)


@admin.register(CambioRubro)
class CambioRubroAdmin(TreasuryReadOnlyAdminMixin, admin.ModelAdmin):
    """Registros pasados a otro rubro desde la composicion del rubro. Solo
    lectura: es el rastro, no se carga ni se corrige a mano."""

    list_display = ("creado_en", "origen", "registro_id", "descripcion", "importe", "rubro_anterior", "rubro_nuevo", "creado_por")
    list_filter = ("origen", "rubro_anterior", "rubro_nuevo")
    search_fields = ("descripcion",)
