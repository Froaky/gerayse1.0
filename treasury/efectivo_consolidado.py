"""Efectivo consolidado: las cajas de las sucursales mas Tesoreria (caja fuerte).

Es la lectura de "Caja ingresos / Caja egresos / Caja neto" de Percibido. Junta
los dos lugares donde hay efectivo y no cuenta dos veces la plata que solo pasa
de uno a otro:

- Lo que una caja le entrega a la caja fuerte al cerrar (INGRESO_CAJA, o el
  ajuste de un cierre negativo) ya esta contado como ingreso en esa caja.
- Lo que una caja le pasa a otra del mismo local no entra ni sale del efectivo.
- Mirando todas las sucursales, lo que un local le pasa a otro tampoco. Con
  sucursales elegidas si se cuenta: para ese local es plata que entro o salio.

Lo que va o viene del banco (depositos y retiros) NO es ingreso ni egreso: es
plata que cambia de lugar, y sumada a "Caja egresos" lo inflaba. Va aparte, y
"Caja neto" si la cuenta, asi el neto sigue siendo lo que de verdad vario el
efectivo y cierra con el arqueo:

    Caja neto = ingresos - egresos - depositos al banco + retiros del banco

Solo lee. La lista y los totales salen de las mismas consultas, asi el cuadro
de la lectura gerencial coincide siempre con su composicion.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Q, Sum

from .models import MovimientoCajaCentral
from .services import CENTRAL_CASH_IN_TYPES, CENTRAL_CASH_OUT_TYPES, scope_central_cash_movements

CAJA_SUCURSAL = "caja_sucursal"
TESORERIA = "tesoreria"
ORIGENES = {CAJA_SUCURSAL: "Caja de sucursal", TESORERIA: "Tesorería"}
INGRESO = "ingreso"
EGRESO = "egreso"
SIN_RUBRO = "Sin rubro"
TIPOS_CON_BANCO = (MovimientoCajaCentral.Tipo.DEPOSITO_BANCO, MovimientoCajaCentral.Tipo.RETIRO_BANCO)
CERO = Decimal("0.00")


@dataclass(frozen=True)
class MovimientoEfectivo:
    fecha: date
    origen: str
    sentido: str
    sucursal: object | None
    tipo: str
    concepto: str
    rubro: object | None
    tercero: str
    comprobante: str
    importe: Decimal
    # Un gasto lleva rubro; un deposito al banco o un cobro en efectivo no.
    es_gasto: bool = False
    # Deposito o retiro del banco: mueve el efectivo, no es ingreso ni egreso.
    con_banco: bool = False
    # Para armar el enlace en pantalla sin que este modulo conozca las URLs.
    caja_id: int | None = None
    cuenta_por_pagar_id: int | None = None

    @property
    def origen_label(self) -> str:
        return ORIGENES[self.origen]

    @property
    def rubro_label(self) -> str:
        """El rubro; si no es un gasto, la clase de movimiento (asi el subtotal
        no junta depositos y cobros bajo "Sin rubro")."""
        if self.rubro is not None:
            return self.rubro.nombre
        return SIN_RUBRO if self.es_gasto else self.tipo

    @property
    def ingreso(self) -> Decimal | None:
        return self.importe if self.sentido == INGRESO else None

    @property
    def egreso(self) -> Decimal | None:
        return self.importe if self.sentido == EGRESO else None


def _movimientos_de_cajas(*, date_from, date_to, empresa_ids, sucursales):
    from cashops.models import Caja, MovimientoCaja

    movimientos = (
        MovimientoCaja.objects.filter(
            caja__fecha_operativa__gte=date_from,
            caja__fecha_operativa__lte=date_to,
            impacta_saldo_caja=True,
            estado=MovimientoCaja.Estado.REGISTRADO,
        )
        .exclude(caja__estado=Caja.Estado.ANULADA)
        .exclude(caja__validacion_estado__in=Caja.VALIDACION_BLOQUEA_TOTALES)
        .exclude(
            tipo__in=[
                MovimientoCaja.Tipo.APERTURA,
                MovimientoCaja.Tipo.TRANSFERENCIA_SALIDA,
                MovimientoCaja.Tipo.TRANSFERENCIA_ENTRADA,
            ]
        )
    )
    if sucursales is not None:
        return movimientos.filter(caja__sucursal__in=sucursales)
    movimientos = movimientos.exclude(
        tipo__in=[
            MovimientoCaja.Tipo.TRANSFERENCIA_SUCURSAL_SALIDA,
            MovimientoCaja.Tipo.TRANSFERENCIA_SUCURSAL_ENTRADA,
        ]
    )
    if empresa_ids is not None:
        movimientos = movimientos.filter(caja__sucursal__empresa_id__in=empresa_ids)
    return movimientos


def _movimientos_de_tesoreria(*, date_from, date_to, empresa_ids, sucursales):
    movimientos = scope_central_cash_movements(
        MovimientoCajaCentral.objects.filter(fecha__gte=date_from, fecha__lte=date_to),
        empresa_ids=empresa_ids,
    )
    # Lo que llego desde una caja ya esta contado en esa caja.
    movimientos = movimientos.exclude(tipo=MovimientoCajaCentral.Tipo.INGRESO_CAJA).exclude(
        caja_cierre__isnull=False
    )
    if sucursales is not None:
        # El pago de una factura no guarda sucursal: es la de la factura.
        movimientos = movimientos.filter(
            Q(sucursal_gasto__in=sucursales)
            | Q(sucursal_origen__in=sucursales)
            | Q(sucursal_gasto__isnull=True, pago_tesoreria__cuenta_por_pagar__sucursal__in=sucursales)
        )
    return movimientos


def totales_efectivo_consolidado(*, date_from, date_to, empresa_ids=None, sucursales=None) -> dict:
    """Ingresos, egresos y neto de efectivo del periodo, con su apertura por origen.

    Los depositos y retiros del banco van aparte (`depositos_banco`,
    `retiros_banco`): no estan en ingresos ni en egresos, y si en el neto.
    """
    from cashops.models import MovimientoCaja

    alcance = dict(date_from=date_from, date_to=date_to, empresa_ids=empresa_ids, sucursales=sucursales)
    cajas = _movimientos_de_cajas(**alcance).aggregate(
        ingresos=Sum("monto", filter=Q(sentido=MovimientoCaja.Sentido.INGRESO)),
        egresos=Sum("monto", filter=Q(sentido=MovimientoCaja.Sentido.EGRESO)),
    )
    tesoreria = _movimientos_de_tesoreria(**alcance).aggregate(
        ingresos=Sum("monto", filter=Q(tipo__in=CENTRAL_CASH_IN_TYPES) & ~Q(tipo__in=TIPOS_CON_BANCO)),
        egresos=Sum("monto", filter=Q(tipo__in=CENTRAL_CASH_OUT_TYPES) & ~Q(tipo__in=TIPOS_CON_BANCO)),
        depositos=Sum("monto", filter=Q(tipo=MovimientoCajaCentral.Tipo.DEPOSITO_BANCO)),
        retiros=Sum("monto", filter=Q(tipo=MovimientoCajaCentral.Tipo.RETIRO_BANCO)),
    )
    ingresos_cajas = cajas["ingresos"] or CERO
    egresos_cajas = cajas["egresos"] or CERO
    ingresos_tesoreria = tesoreria["ingresos"] or CERO
    egresos_tesoreria = tesoreria["egresos"] or CERO
    depositos_banco = tesoreria["depositos"] or CERO
    retiros_banco = tesoreria["retiros"] or CERO
    ingresos = ingresos_cajas + ingresos_tesoreria
    egresos = egresos_cajas + egresos_tesoreria
    return {
        "ingresos_cajas": ingresos_cajas,
        "egresos_cajas": egresos_cajas,
        "ingresos_tesoreria": ingresos_tesoreria,
        "egresos_tesoreria": egresos_tesoreria,
        "ingresos": ingresos,
        "egresos": egresos,
        "depositos_banco": depositos_banco,
        "retiros_banco": retiros_banco,
        "hay_banco": bool(depositos_banco or retiros_banco),
        "neto_antes_de_banco": ingresos - egresos,
        "neto": ingresos - egresos - depositos_banco + retiros_banco,
    }


def _de_cajas(alcance) -> list[MovimientoEfectivo]:
    from cashops.models import MovimientoCaja
    from cashops.services import get_cash_movement_type_label

    movimientos = _movimientos_de_cajas(**alcance).select_related("caja__sucursal", "rubro_operativo")
    return [
        MovimientoEfectivo(
            fecha=movimiento.caja.fecha_operativa,
            origen=CAJA_SUCURSAL,
            sentido=INGRESO if movimiento.sentido == MovimientoCaja.Sentido.INGRESO else EGRESO,
            sucursal=movimiento.caja.sucursal,
            tipo=get_cash_movement_type_label(movimiento.tipo),
            concepto=movimiento.observacion or get_cash_movement_type_label(movimiento.tipo),
            rubro=movimiento.rubro_operativo,
            tercero=movimiento.categoria or "",
            comprobante=f"Caja #{movimiento.caja_id}",
            importe=movimiento.monto,
            es_gasto=movimiento.tipo == MovimientoCaja.Tipo.GASTO,
            caja_id=movimiento.caja_id,
        )
        for movimiento in movimientos.order_by("caja__fecha_operativa", "id")
    ]


def _de_tesoreria(alcance) -> list[MovimientoEfectivo]:
    movimientos = _movimientos_de_tesoreria(**alcance).select_related(
        "sucursal_gasto",
        "sucursal_origen",
        "rubro_operativo",
        "pago_tesoreria__cuenta_por_pagar__proveedor",
        "pago_tesoreria__cuenta_por_pagar__sucursal",
        "pago_tesoreria__cuenta_por_pagar__categoria__rubro_operativo",
    )
    filas = []
    for movimiento in movimientos.order_by("fecha", "id"):
        deuda = movimiento.pago_tesoreria.cuenta_por_pagar if movimiento.pago_tesoreria_id else None
        filas.append(
            MovimientoEfectivo(
                fecha=movimiento.fecha,
                origen=TESORERIA,
                sentido=INGRESO if movimiento.tipo in CENTRAL_CASH_IN_TYPES else EGRESO,
                sucursal=movimiento.sucursal_gasto
                or movimiento.sucursal_origen
                or (deuda.sucursal if deuda is not None else None),
                tipo=movimiento.get_tipo_display(),
                concepto=movimiento.concepto,
                rubro=movimiento.rubro_operativo or (deuda.categoria.rubro_operativo if deuda is not None else None),
                tercero=deuda.proveedor.razon_social if deuda is not None else "",
                comprobante=(deuda.referencia_comprobante or f"Factura #{deuda.pk}")
                if deuda is not None
                else f"Movimiento #{movimiento.pk}",
                importe=movimiento.monto,
                es_gasto=movimiento.tipo
                in (MovimientoCajaCentral.Tipo.EGRESO_PAGO, MovimientoCajaCentral.Tipo.EGRESO_ADMIN),
                con_banco=movimiento.tipo in TIPOS_CON_BANCO,
                cuenta_por_pagar_id=deuda.pk if deuda is not None else None,
            )
        )
    return filas


def leer_efectivo_consolidado(*, date_from, date_to, empresa_ids=None, sucursales=None, sentido="") -> dict:
    """Los movimientos de efectivo del periodo, uno por uno, y sus subtotales.

    `sentido` ("ingreso" o "egreso") acota la LISTA y los subtotales; los
    totales de cabecera son siempre los del periodo completo.

    Los depositos y retiros del banco figuran solo en la lista completa (la de
    "Caja neto") y nunca en los subtotales de ingresos y egresos: tienen los
    suyos (`total_depositos`, `total_retiros`).
    """
    alcance = dict(date_from=date_from, date_to=date_to, empresa_ids=empresa_ids, sucursales=sucursales)
    totales = totales_efectivo_consolidado(**alcance)
    movimientos = _de_cajas(alcance) + _de_tesoreria(alcance)
    if sentido in (INGRESO, EGRESO):
        movimientos = [m for m in movimientos if m.sentido == sentido and not m.con_banco]
    movimientos.sort(key=lambda m: (m.fecha, m.origen, m.sucursal.nombre if m.sucursal else "", m.comprobante))

    por_origen = {clave: {"origen": etiqueta, "ingresos": CERO, "egresos": CERO} for clave, etiqueta in ORIGENES.items()}
    por_rubro: dict[str, dict] = {}
    for movimiento in movimientos:
        if movimiento.con_banco:
            continue
        columna = "ingresos" if movimiento.sentido == INGRESO else "egresos"
        por_origen[movimiento.origen][columna] += movimiento.importe
        fila = por_rubro.setdefault(
            movimiento.rubro_label, {"rubro": movimiento.rubro_label, "ingresos": CERO, "egresos": CERO, "cantidad": 0}
        )
        fila[columna] += movimiento.importe
        fila["cantidad"] += 1

    return {
        "date_from": date_from,
        "date_to": date_to,
        "sentido": sentido if sentido in (INGRESO, EGRESO) else "",
        # Hay depositos o retiros del banco EN LA LISTA (solo en la completa).
        "hay_banco": any(m.con_banco for m in movimientos),
        "totales": totales,
        "movimientos": movimientos,
        "cantidad": len(movimientos),
        "total_ingresos": sum((m.importe for m in movimientos if m.sentido == INGRESO and not m.con_banco), CERO),
        "total_egresos": sum((m.importe for m in movimientos if m.sentido == EGRESO and not m.con_banco), CERO),
        "total_depositos": sum((m.importe for m in movimientos if m.sentido == EGRESO and m.con_banco), CERO),
        "total_retiros": sum((m.importe for m in movimientos if m.sentido == INGRESO and m.con_banco), CERO),
        "por_origen": list(por_origen.values()),
        "por_rubro": sorted(por_rubro.values(), key=lambda fila: (-(fila["ingresos"] + fila["egresos"]), fila["rubro"])),
    }
