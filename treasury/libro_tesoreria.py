"""Libro de ingresos y egresos de Tesoreria (caja fuerte), con saldo acumulado.

Es la tabla que se ve en la pantalla de Tesoreria. Solo lee: los movimientos son
los de `MovimientoCajaCentral` (los mismos del libro de Efectivo central), en
orden de fecha y con el saldo despues de cada uno.

- Sin sucursales elegidas, el saldo acumulado arranca del saldo real de la caja
  fuerte al dia anterior al periodo y termina en el saldo real al cierre.
- Con sucursales elegidas no hay "saldo de caja fuerte de un local": el acumulado
  arranca en cero y es el neto de lo que entro y salio por esos locales.

El saldo es el real (puede ser negativo). La regla de mostrar la caja fuerte en
cero con su descubierto es solo de las tarjetas de saldo, no del libro.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q

from .models import MovimientoCajaCentral
from .services import CENTRAL_CASH_IN_TYPES, _central_cash_balance_until, scope_central_cash_movements

CERO = Decimal("0.00")


@dataclass(frozen=True)
class RenglonLibro:
    fecha: date
    sucursal: object | None
    concepto: str
    tipo: str
    rubro: str
    tercero: str
    ingreso: Decimal | None
    egreso: Decimal | None
    saldo: Decimal
    # Para armar el enlace en pantalla sin que este modulo conozca las URLs.
    cuenta_por_pagar_id: int | None = None


def leer_libro_tesoreria(*, date_from, date_to, empresa_ids=None, sucursales=None) -> dict:
    movimientos = scope_central_cash_movements(
        MovimientoCajaCentral.objects.filter(fecha__gte=date_from, fecha__lte=date_to),
        empresa_ids=empresa_ids,
    )
    if sucursales is not None:
        # El pago de una factura no guarda sucursal: es la de la factura.
        movimientos = movimientos.filter(
            Q(sucursal_gasto__in=sucursales)
            | Q(sucursal_origen__in=sucursales)
            | Q(sucursal_gasto__isnull=True, pago_tesoreria__cuenta_por_pagar__sucursal__in=sucursales)
        )
        saldo_anterior = CERO
    else:
        saldo_anterior = _central_cash_balance_until(
            reference_date=date_from - timedelta(days=1), empresa_ids=empresa_ids
        )

    movimientos = movimientos.select_related(
        "sucursal_gasto",
        "sucursal_origen",
        "rubro_operativo",
        "pago_tesoreria__cuenta_por_pagar__proveedor",
        "pago_tesoreria__cuenta_por_pagar__sucursal",
        "pago_tesoreria__cuenta_por_pagar__categoria__rubro_operativo",
    )
    renglones = []
    saldo = saldo_anterior
    total_ingresos = total_egresos = CERO
    for movimiento in movimientos.order_by("fecha", "id"):
        deuda = movimiento.pago_tesoreria.cuenta_por_pagar if movimiento.pago_tesoreria_id else None
        es_ingreso = movimiento.tipo in CENTRAL_CASH_IN_TYPES
        if es_ingreso:
            saldo += movimiento.monto
            total_ingresos += movimiento.monto
        else:
            saldo -= movimiento.monto
            total_egresos += movimiento.monto
        rubro = movimiento.rubro_operativo or (deuda.categoria.rubro_operativo if deuda is not None else None)
        renglones.append(
            RenglonLibro(
                fecha=movimiento.fecha,
                sucursal=movimiento.sucursal_gasto
                or movimiento.sucursal_origen
                or (deuda.sucursal if deuda is not None else None),
                concepto=movimiento.concepto,
                tipo=movimiento.get_tipo_display(),
                rubro=rubro.nombre if rubro is not None else "",
                tercero=deuda.proveedor.razon_social if deuda is not None else "",
                ingreso=movimiento.monto if es_ingreso else None,
                egreso=None if es_ingreso else movimiento.monto,
                saldo=saldo,
                cuenta_por_pagar_id=deuda.pk if deuda is not None else None,
            )
        )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "por_sucursal": sucursales is not None,
        "saldo_anterior": saldo_anterior,
        "renglones": renglones,
        "cantidad": len(renglones),
        "total_ingresos": total_ingresos,
        "total_egresos": total_egresos,
        "neto": total_ingresos - total_egresos,
        "saldo_final": saldo,
    }
