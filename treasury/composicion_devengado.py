"""Composicion de los cuadros de Devengado: de donde sale cada importe.

Tres lecturas, una por cuadro de la pantalla gerencial:

- Ventas del periodo: las ventas de las cajas, por caja y medio de cobro, mas
  las ventas internas que no se eliminan al consolidar.
- Gastos del periodo: egresos de caja, egresos de Tesoreria (caja fuerte y
  banco) y facturas del periodo, pagadas o no, comprobante por comprobante.
- Deuda pendiente sin pagar: las facturas del periodo con saldo.

Solo lee. Las consultas son las mismas de `build_economic_period_snapshot`
(mismos filtros y mismas exclusiones), y hay tests que comparan los totales de
aca contra los del cuadro: si una regla cambia alla, tiene que cambiar aca.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Q, Sum

from .models import CuentaPorPagar, MovimientoBancario, MovimientoCajaCentral, PagoTesoreria
from .services import (
    _first_day_of_month,
    _first_day_of_next_month,
    _internal_sales,
    _mapped_bank_treasury_expenses,
    _mapped_central_treasury_expenses,
)

CERO = Decimal("0.00")
CAJA_SUCURSAL = "Caja de sucursal"
# Los nombres del pedido: "Banco, Tesoreria o Caja de Sucursal".
CAJA_FUERTE = "Tesorería"
BANCO = "Banco"
SIN_PAGO = "Sin pagar"
SIN_MOVIMIENTO = "Sin movimiento de fondos"
VENTA_INTERNA = "Venta interna"


@dataclass(frozen=True)
class FilaGasto:
    fecha: date
    sucursal: object | None
    concepto: str
    rubro: str
    proveedor: str
    importe: Decimal
    estado_pago: str
    fecha_pago: date | None
    origen_fondos: str
    medio_pago: str
    comprobante: str
    # El grupo del rubro (MATERIA PRIMA, etc.), cuando el rubro tiene uno. Para
    # la administracion el grupo es el "rubro" y el rubro, el "subrubro".
    grupo: str = ""
    # Para armar el enlace en pantalla sin que este modulo conozca las URLs.
    caja_id: int | None = None
    cuenta_por_pagar_id: int | None = None


def _grupo_de(rubro) -> str:
    return rubro.grupo.nombre if rubro.grupo_id else ""


@dataclass(frozen=True)
class FilaVenta:
    fecha: date
    sucursal: object | None
    medio: str
    rubro: str
    concepto: str
    importe: Decimal
    comprobante: str
    caja_id: int | None = None
    cuenta_por_pagar_id: int | None = None


def _periodo(date_from, date_to):
    if date_to < date_from:
        raise ValidationError({"fecha_hasta": "La fecha hasta no puede ser anterior a la fecha desde."})
    period_from = _first_day_of_month(date_from)
    return period_from, _first_day_of_next_month(_first_day_of_month(date_to))


def _por_alcance(queryset, campo_sucursal, *, sucursales, empresa_ids, admite_sin_sucursal=False):
    """El mismo corte por sucursales o empresas que usa la lectura economica."""
    if sucursales is not None:
        return queryset.filter(**{f"{campo_sucursal}__in": sucursales})
    if empresa_ids is None:
        return queryset
    if admite_sin_sucursal:
        if not empresa_ids:
            return queryset.none()
        return queryset.filter(
            Q(**{f"{campo_sucursal}__empresa_id__in": empresa_ids}) | Q(**{f"{campo_sucursal}__isnull": True})
        )
    return queryset.filter(**{f"{campo_sucursal}__empresa_id__in": empresa_ids})


def _facturas_del_periodo(*, period_from, period_end_exclusive, sucursales, empresa_ids):
    facturas = CuentaPorPagar.objects.exclude(estado=CuentaPorPagar.Estado.ANULADA).filter(
        periodo_referencia__gte=period_from,
        periodo_referencia__lt=period_end_exclusive,
        categoria__rubro_operativo__isnull=False,
    )
    return _por_alcance(facturas, "sucursal", sucursales=sucursales, empresa_ids=empresa_ids, admite_sin_sucursal=True)


def _ventas_internas_eliminadas(*, period_from, period_end_exclusive, sucursales, empresa_ids):
    """Facturas internas cuyo vendedor y comprador estan los dos en la consulta."""
    internas = _internal_sales(
        period_from=period_from,
        period_end_exclusive=period_end_exclusive,
        sucursales=sucursales,
        empresa_ids=empresa_ids,
    )
    if sucursales is not None:
        internas = internas.filter(sucursal__in=sucursales)
    return internas


def _estado_de_pago(factura) -> str:
    if factura.estado == CuentaPorPagar.Estado.PAGADA:
        return "Pagada"
    if factura.estado_visible == "VENCIDA":
        return "Vencida" if factura.estado == CuentaPorPagar.Estado.PENDIENTE else "Parcial, vencida"
    return factura.get_estado_display()


def _datos_del_pago(factura) -> tuple[date | None, str, str]:
    """(fecha del ultimo pago, origen de los fondos, medio de pago) de una factura."""
    pagos = [pago for pago in factura.pagos.all() if pago.estado == PagoTesoreria.Estado.REGISTRADO]
    if not pagos:
        return None, SIN_PAGO, ""
    origenes, medios = [], []
    for pago in pagos:
        if pago.medio_pago in PagoTesoreria.MEDIOS_SIN_MOVIMIENTO:
            origen = SIN_MOVIMIENTO
        elif pago.medio_pago == PagoTesoreria.MedioPago.EFECTIVO:
            origen = CAJA_FUERTE
        else:
            origen = BANCO
        if origen not in origenes:
            origenes.append(origen)
        medio = pago.get_medio_pago_display()
        if medio not in medios:
            medios.append(medio)
    return max(pago.fecha_pago for pago in pagos), " y ".join(origenes), ", ".join(medios)


def _subtotales(filas, clave) -> list[dict]:
    grupos: dict[str, dict] = {}
    for fila in filas:
        nombre = clave(fila)
        grupo = grupos.setdefault(nombre, {"nombre": nombre, "total": CERO, "cantidad": 0})
        grupo["total"] += fila.importe
        grupo["cantidad"] += 1
    return sorted(grupos.values(), key=lambda grupo: (-grupo["total"], grupo["nombre"]))


def _nombre_sucursal(fila) -> str:
    return fila.sucursal.nombre if fila.sucursal is not None else "Sin sucursal"


def leer_gastos_del_periodo(
    *, date_from, date_to, empresa_ids=None, sucursales=None, solo_pendientes=False
) -> dict:
    """Los gastos del periodo, comprobante por comprobante.

    Con `solo_pendientes` quedan las facturas del periodo con saldo y el importe
    de cada fila es ese saldo: es la composicion de "Deuda pendiente sin pagar".
    """
    from cashops.models import Caja, MovimientoCaja

    period_from, period_end_exclusive = _periodo(date_from, date_to)
    alcance = dict(sucursales=sucursales, empresa_ids=empresa_ids)
    filas: list[FilaGasto] = []

    facturas = _facturas_del_periodo(period_from=period_from, period_end_exclusive=period_end_exclusive, **alcance)
    eliminado = CERO
    if solo_pendientes:
        facturas = facturas.filter(saldo_pendiente__gt=0)
    else:
        internas = _ventas_internas_eliminadas(
            period_from=period_from, period_end_exclusive=period_end_exclusive, **alcance
        )
        eliminado = internas.aggregate(total=Sum("importe_total"))["total"] or CERO
        facturas = facturas.exclude(pk__in=internas.values("pk"))

    facturas = facturas.select_related(
        "proveedor", "sucursal", "categoria__rubro_operativo__grupo"
    ).prefetch_related("pagos")
    for factura in facturas.order_by("fecha_emision", "id"):
        fecha_pago, origen, medio = _datos_del_pago(factura)
        filas.append(
            FilaGasto(
                fecha=factura.fecha_emision,
                sucursal=factura.sucursal,
                concepto=factura.concepto,
                rubro=factura.categoria.rubro_operativo.nombre,
                proveedor=factura.proveedor.razon_social,
                importe=factura.saldo_pendiente if solo_pendientes else factura.importe_total,
                estado_pago=_estado_de_pago(factura),
                fecha_pago=fecha_pago,
                origen_fondos=origen,
                medio_pago=medio,
                comprobante=factura.referencia_comprobante or f"Factura #{factura.pk}",
                grupo=_grupo_de(factura.categoria.rubro_operativo),
                cuenta_por_pagar_id=factura.pk,
            )
        )

    if not solo_pendientes:
        gastos_de_caja = (
            MovimientoCaja.objects.filter(
                caja__fecha_operativa__gte=date_from,
                caja__fecha_operativa__lte=date_to,
                tipo=MovimientoCaja.Tipo.GASTO,
                rubro_operativo__isnull=False,
                estado=MovimientoCaja.Estado.REGISTRADO,
            )
            .exclude(caja__estado=Caja.Estado.ANULADA)
            .exclude(caja__validacion_estado__in=Caja.VALIDACION_BLOQUEA_TOTALES)
        )
        gastos_de_caja = _por_alcance(gastos_de_caja, "caja__sucursal", **alcance)
        for gasto in gastos_de_caja.select_related("caja__sucursal", "rubro_operativo__grupo").order_by(
            "caja__fecha_operativa", "id"
        ):
            filas.append(
                FilaGasto(
                    fecha=gasto.caja.fecha_operativa,
                    sucursal=gasto.caja.sucursal,
                    concepto=gasto.observacion or gasto.categoria or "Egreso de caja",
                    rubro=gasto.rubro_operativo.nombre,
                    proveedor=gasto.categoria,
                    importe=gasto.monto,
                    estado_pago="Pagado",
                    fecha_pago=gasto.caja.fecha_operativa,
                    origen_fondos=CAJA_SUCURSAL,
                    medio_pago="Efectivo",
                    comprobante=f"Caja #{gasto.caja_id}",
                    grupo=_grupo_de(gasto.rubro_operativo),
                    caja_id=gasto.caja_id,
                )
            )

        de_caja_fuerte = _mapped_central_treasury_expenses(
            MovimientoCajaCentral.objects.filter(
                periodo_pago__gte=period_from,
                periodo_pago__lt=period_end_exclusive,
                rubro_operativo__isnull=False,
                sucursal_gasto__isnull=False,
            )
        )
        de_caja_fuerte = _por_alcance(de_caja_fuerte, "sucursal_gasto", **alcance)
        for egreso in de_caja_fuerte.select_related("sucursal_gasto", "rubro_operativo__grupo").order_by("fecha", "id"):
            filas.append(
                FilaGasto(
                    fecha=egreso.fecha,
                    sucursal=egreso.sucursal_gasto,
                    concepto=egreso.concepto,
                    rubro=egreso.rubro_operativo.nombre,
                    proveedor="",
                    importe=egreso.monto,
                    estado_pago="Pagado",
                    fecha_pago=egreso.fecha,
                    origen_fondos=CAJA_FUERTE,
                    medio_pago="Efectivo",
                    comprobante=f"Movimiento #{egreso.pk}",
                    grupo=_grupo_de(egreso.rubro_operativo),
                )
            )

        de_banco = _mapped_bank_treasury_expenses(
            MovimientoBancario.objects.filter(periodo_pago__gte=period_from, periodo_pago__lt=period_end_exclusive)
        )
        de_banco = _por_alcance(de_banco, "sucursal_gasto", **alcance)
        for debito in de_banco.select_related("sucursal_gasto", "rubro_operativo__grupo", "proveedor", "cuenta_bancaria").order_by(
            "fecha", "id"
        ):
            filas.append(
                FilaGasto(
                    fecha=debito.fecha,
                    sucursal=debito.sucursal_gasto,
                    concepto=debito.concepto,
                    rubro=debito.rubro_operativo.nombre,
                    proveedor=debito.proveedor.razon_social if debito.proveedor_id else "",
                    importe=debito.monto,
                    estado_pago="Pagado",
                    fecha_pago=debito.fecha,
                    origen_fondos=BANCO,
                    medio_pago=debito.get_clase_display(),
                    comprobante=debito.referencia or f"Movimiento #{debito.pk}",
                    grupo=_grupo_de(debito.rubro_operativo),
                )
            )

    filas.sort(key=lambda fila: (fila.fecha, _nombre_sucursal(fila), fila.rubro, fila.comprobante))
    return {
        "date_from": date_from,
        "date_to": date_to,
        "period_from": period_from,
        "solo_pendientes": solo_pendientes,
        "filas": filas,
        "cantidad": len(filas),
        "total": sum((fila.importe for fila in filas), CERO),
        "eliminado": eliminado,
        "por_rubro": _subtotales(filas, lambda fila: fila.rubro),
        # Solo si hay rubros agrupados; los que no tienen grupo van con su nombre.
        "por_grupo": _subtotales(filas, lambda fila: fila.grupo or fila.rubro) if any(f.grupo for f in filas) else [],
        "por_origen": _subtotales(filas, lambda fila: fila.origen_fondos),
    }


def leer_ventas_del_periodo(*, date_from, date_to, empresa_ids=None, sucursales=None) -> dict:
    """Las ventas del periodo, por caja y medio de cobro."""
    from cashops.models import Caja, CanalIngreso, MovimientoCaja, Sucursal
    from cashops.services import get_income_channel_map

    period_from, period_end_exclusive = _periodo(date_from, date_to)
    alcance = dict(sucursales=sucursales, empresa_ids=empresa_ids)

    canales = get_income_channel_map()
    excluidos = set(CanalIngreso.objects.filter(activo=True, excluir_de_totales=True).values_list("codigo", flat=True))
    incluidos = [codigo for codigo in canales if codigo not in excluidos]
    digitales = [codigo for codigo in incluidos if codigo != MovimientoCaja.Tipo.INGRESO_EFECTIVO]
    ventas = (
        MovimientoCaja.objects.filter(
            caja__fecha_operativa__gte=date_from,
            caja__fecha_operativa__lte=date_to,
            estado=MovimientoCaja.Estado.REGISTRADO,
            sentido=MovimientoCaja.Sentido.INGRESO,
        )
        .filter(
            Q(tipo__in=digitales) | Q(tipo=MovimientoCaja.Tipo.INGRESO_EFECTIVO, rubro_operativo__isnull=False)
        )
        .exclude(caja__estado=Caja.Estado.ANULADA)
        .exclude(caja__validacion_estado__in=Caja.VALIDACION_BLOQUEA_TOTALES)
    )
    ventas = _por_alcance(ventas, "caja__sucursal", **alcance)

    renglones = list(
        ventas.order_by()
        .values("caja_id", "caja__fecha_operativa", "caja__sucursal_id", "tipo", "rubro_operativo__nombre")
        .annotate(total=Sum("monto"))
    )
    sucursales_por_id = Sucursal.objects.in_bulk({renglon["caja__sucursal_id"] for renglon in renglones})
    filas = [
        FilaVenta(
            fecha=renglon["caja__fecha_operativa"],
            sucursal=sucursales_por_id.get(renglon["caja__sucursal_id"]),
            medio=canales.get(renglon["tipo"], renglon["tipo"]),
            rubro=renglon["rubro_operativo__nombre"] or "",
            concepto="Ventas de la caja",
            importe=renglon["total"] or CERO,
            comprobante=f"Caja #{renglon['caja_id']}",
            caja_id=renglon["caja_id"],
        )
        for renglon in renglones
    ]

    internas = _internal_sales(period_from=period_from, period_end_exclusive=period_end_exclusive, **alcance)
    eliminadas = _ventas_internas_eliminadas(
        period_from=period_from, period_end_exclusive=period_end_exclusive, **alcance
    )
    eliminado = eliminadas.aggregate(total=Sum("importe_total"))["total"] or CERO
    internas = internas.exclude(pk__in=eliminadas.values("pk")).select_related(
        "proveedor__sucursal_vendedora", "sucursal"
    )
    for factura in internas.order_by("fecha_emision", "id"):
        filas.append(
            FilaVenta(
                fecha=factura.fecha_emision,
                sucursal=factura.proveedor.sucursal_vendedora,
                medio=VENTA_INTERNA,
                rubro="",
                concepto=f"Venta interna a {factura.sucursal.nombre}",
                importe=factura.importe_total,
                comprobante=factura.referencia_comprobante or f"Factura #{factura.pk}",
                cuenta_por_pagar_id=factura.pk,
            )
        )

    filas.sort(key=lambda fila: (fila.fecha, _nombre_sucursal(fila), fila.medio, fila.comprobante))
    return {
        "date_from": date_from,
        "date_to": date_to,
        "filas": filas,
        "cantidad": len(filas),
        "total": sum((fila.importe for fila in filas), CERO),
        "eliminado": eliminado,
        "por_medio": _subtotales(filas, lambda fila: fila.medio),
        "por_sucursal": _subtotales(filas, _nombre_sucursal),
    }
