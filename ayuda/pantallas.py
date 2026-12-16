"""Ayuda de cada pantalla: a qué parte de qué guía lleva el botón «Ayuda» del menú.

La pantalla se identifica por el nombre de su URL (`asistencia:horarios`). Una
misma pantalla puede tener una guía distinta según quién la mira: en Horarios, la
administración va a su guía y el encargado a la suya; en la pantalla de Caja, el
cajero va a la guía de caja y la administración a la de tesorería. Una pantalla
que no está acá lleva a la portada de las guías.

Cuando se suma una pantalla, se suma acá en el mismo cambio, o se anota en
`SIN_AYUDA` si ninguna guía la explica (hay un test que lo exige).
"""

from django.urls import reverse

from asistencia.permissions import can_administrar, can_cargar_horarios
from cashops.permissions import can_validate_cash

from .guias import guia_por_slug

ADMINISTRACION, ENCARGADO, CAJERO = "administracion", "encargado", "cajero"

_ASISTENCIA_ADMIN = "asistencia-administracion"
_ASISTENCIA_ENCARGADOS = "asistencia-encargados"
_ASISTENCIA_CAJEROS = "asistencia-cajeros"
_CAJA = "caja-cajeros"
_TESORERIA = "tesoreria-administracion"


def _administracion(ancla: str) -> dict:
    return {ADMINISTRACION: (_ASISTENCIA_ADMIN, ancla)}


def _todos(guia: str, ancla: str) -> dict:
    """La misma parte de la misma guía, la mire quien la mire."""
    return {quien: (guia, ancla) for quien in (ADMINISTRACION, ENCARGADO, CAJERO)}


def _caja(ancla: str) -> dict:
    return _todos(_CAJA, ancla)


def _tesoreria(ancla: str) -> dict:
    return _todos(_TESORERIA, ancla)


def _caja_o_tesoreria(ancla_del_cajero: str, ancla_de_administracion: str) -> dict:
    """Pantallas que usan los dos: el cajero con su caja, la administración con todas."""
    return {
        CAJERO: (_CAJA, ancla_del_cajero),
        ADMINISTRACION: (_TESORERIA, ancla_de_administracion),
    }


# {pantalla: {quién la mira: (guía, sección)}}
AYUDA_POR_PANTALLA = {
    # Asistencia del personal.
    "asistencia:inicio": {
        ADMINISTRACION: (_ASISTENCIA_ADMIN, ""),
        ENCARGADO: (_ASISTENCIA_ENCARGADOS, ""),
        CAJERO: (_ASISTENCIA_CAJEROS, ""),
    },
    "asistencia:fichar": {
        ADMINISTRACION: (_ASISTENCIA_ADMIN, "fichar"),
        ENCARGADO: (_ASISTENCIA_CAJEROS, "fichar"),
        CAJERO: (_ASISTENCIA_CAJEROS, "fichar"),
    },
    "asistencia:horarios": {
        ADMINISTRACION: (_ASISTENCIA_ADMIN, "horarios"),
        ENCARGADO: (_ASISTENCIA_ENCARGADOS, "cargar"),
    },
    "asistencia:reglas": _administracion("horarios"),
    "asistencia:empleado_list": _administracion("personal"),
    "asistencia:empleado_create": _administracion("personal"),
    "asistencia:empleado_update": _administracion("personal"),
    "asistencia:empleado_baja": _administracion("personal"),
    "asistencia:empleado_reactivar": _administracion("personal"),
    "asistencia:empleado_importar": _administracion("personal"),
    "asistencia:empleado_importar_confirmar": _administracion("personal"),
    "asistencia:carnets": _administracion("carnets"),
    "asistencia:carnets_celular": _administracion("carnets"),
    "asistencia:carnet_empleado": _administracion("carnets"),
    "asistencia:carnet_celular": _administracion("carnets"),
    "asistencia:carnet_anular": _administracion("carnets"),
    "asistencia:por_local": _administracion("por-local"),
    "asistencia:marca_list": _administracion("correcciones"),
    "asistencia:marca_create": _administracion("correcciones"),
    "asistencia:marca_anular": _administracion("correcciones"),
    "asistencia:excel": _administracion("excel"),
    # Caja de los locales: lo del turno, en la guía de caja; controlar y corregir
    # las cajas, en la de tesorería (sección «Las cajas de los locales»).
    "cashops:dashboard": _caja_o_tesoreria("pantalla", "cajas"),
    "cashops:box_tracking": _caja_o_tesoreria("seguimiento", "cajas"),
    "cashops:box_detail": _caja_o_tesoreria("seguimiento", "cajas"),
    "cashops:box_open": _caja("abrir"),
    "cashops:register_sale": _caja("ventas"),
    "cashops:box_expense": _caja("egresos"),
    "cashops:box_expense_debt": _caja("deuda"),
    "cashops:transfer_boxes": _caja("traspasos"),
    "cashops:transfer_branches": _caja("traspasos"),
    "cashops:box_close": _caja("cierre"),
    "cashops:box_close_preview": _caja("cierre"),
    "cashops:box_validation_queue": _tesoreria("cajas"),
    "cashops:box_validate": _tesoreria("cajas"),
    "cashops:box_reject": _tesoreria("cajas"),
    "cashops:box_validation_undo": _tesoreria("cajas"),
    "cashops:box_declared_cash_edit": _tesoreria("cajas"),
    "cashops:box_income": _tesoreria("cajas"),
    "cashops:box_edit": _tesoreria("cajas"),
    "cashops:box_delete": _tesoreria("cajas"),
    "cashops:closed_box_movement_edit": _tesoreria("cajas"),
    "cashops:box_movement_delete": _tesoreria("cajas"),
    "cashops:box_debt_delete": _tesoreria("cajas"),
    "cashops:alert_panel": _tesoreria("cajas"),
    "cashops:resolve_alert": _tesoreria("cajas"),
    "cashops:management_matrix": _tesoreria("cajas"),
    "cashops:management_matrix_export": _tesoreria("cajas"),
    # Tesorería.
    "treasury:index": _tesoreria("inicio"),
    "treasury:dashboard": _tesoreria("inicio"),
    "treasury:inicio": _tesoreria("inicio"),
    "treasury:gerencial": _tesoreria("inicio"),
    "treasury:analisis": _tesoreria("inicio"),
    "treasury:composicion_efectivo": _tesoreria("inicio"),
    "treasury:composicion_ventas": _tesoreria("inicio"),
    "treasury:composicion_gastos": _tesoreria("inicio"),
    "treasury:economic_rubro_detail": _tesoreria("inicio"),
    "treasury:economic_rubro_change": _tesoreria("inicio"),
    "treasury:economic_grupo_detail": _tesoreria("inicio"),
    "treasury:proveedores_list": _tesoreria("proveedores"),
    "treasury:proveedores_create": _tesoreria("proveedores"),
    "treasury:proveedores_detail": _tesoreria("proveedores"),
    "treasury:proveedores_update": _tesoreria("proveedores"),
    "treasury:proveedores_toggle": _tesoreria("proveedores"),
    "treasury:categorias_list": _tesoreria("proveedores"),
    "treasury:categorias_create": _tesoreria("proveedores"),
    "treasury:categorias_update": _tesoreria("proveedores"),
    "treasury:categorias_toggle": _tesoreria("proveedores"),
    "treasury:cuentas_por_pagar_list": _tesoreria("deudas"),
    "treasury:cuentas_por_pagar_create": _tesoreria("deudas"),
    "treasury:cuentas_por_pagar_detail": _tesoreria("deudas"),
    "treasury:cuentas_por_pagar_update": _tesoreria("deudas"),
    "treasury:cuentas_por_pagar_annul": _tesoreria("deudas"),
    "treasury:compromisos_especiales_list": _tesoreria("deudas"),
    "treasury:compromisos_especiales_create": _tesoreria("deudas"),
    "treasury:compromisos_especiales_detail": _tesoreria("deudas"),
    "treasury:compromisos_especiales_decide": _tesoreria("deudas"),
    "treasury:pagos_list": _tesoreria("pagos"),
    "treasury:pagos_transferencia_create": _tesoreria("pagos"),
    "treasury:pagos_cheque_create": _tesoreria("pagos"),
    "treasury:pagos_echeq_create": _tesoreria("pagos"),
    "treasury:pagos_efectivo_create": _tesoreria("pagos"),
    "treasury:pagos_proveedor_create": _tesoreria("pagos"),
    "treasury:pagos_detail": _tesoreria("pagos"),
    "treasury:pagos_annul": _tesoreria("pagos"),
    # Pagar deudas con una transferencia se explica en «Pagar», no en «Bancos».
    "treasury:bank_movements_pay_debt": _tesoreria("pagos"),
    "treasury:bank_movements_list": _tesoreria("bancos"),
    "treasury:bank_movements_create": _tesoreria("bancos"),
    "treasury:bank_movements_detail": _tesoreria("bancos"),
    "treasury:bank_movements_edit_confirm": _tesoreria("bancos"),
    "treasury:bank_movements_update": _tesoreria("bancos"),
    "treasury:bank_movements_delete_confirm": _tesoreria("bancos"),
    "treasury:bank_movements_link": _tesoreria("bancos"),
    "treasury:bank_movements_imputation": _tesoreria("bancos"),
    "treasury:bank_movements_correct_method": _tesoreria("bancos"),
    "treasury:cuentas_bancarias_list": _tesoreria("bancos"),
    "treasury:cuentas_bancarias_create": _tesoreria("bancos"),
    "treasury:cuentas_bancarias_update": _tesoreria("bancos"),
    "treasury:cuentas_bancarias_toggle": _tesoreria("bancos"),
    "treasury:bank_initial_balances_list": _tesoreria("bancos"),
    "treasury:bank_initial_balances_create": _tesoreria("bancos"),
    "treasury:central_cash_list": _tesoreria("caja-fuerte"),
    "treasury:central_cash_create": _tesoreria("caja-fuerte"),
    "treasury:carga_inicial_caja_central": _tesoreria("caja-fuerte"),
    "treasury:egreso_tesoreria_create": _tesoreria("caja-fuerte"),
    "treasury:central_cash_annul_confirm": _tesoreria("caja-fuerte"),
    "treasury:arqueo_list": _tesoreria("caja-fuerte"),
    "treasury:arqueo_create": _tesoreria("caja-fuerte"),
    "treasury:pos_batches_list": _tesoreria("tarjetas"),
    "treasury:pos_batches_create": _tesoreria("tarjetas"),
    "treasury:card_accreditations_list": _tesoreria("tarjetas"),
    "treasury:card_accreditations_register": _tesoreria("tarjetas"),
    "treasury:bank_reconciliation": _tesoreria("tarjetas"),
    "treasury:disponibilidades": _tesoreria("cierre-mes"),
    "treasury:close_month": _tesoreria("cierre-mes"),
    "treasury:reportes": _tesoreria("reportes"),
    "treasury:reporte_pdf": _tesoreria("reportes"),
    "treasury:egresos_efectivo": _tesoreria("reportes"),
    "treasury:egresos_efectivo_excel": _tesoreria("reportes"),
}

# Pantallas de configuración de Caja que ninguna guía explica todavía: su botón
# «Ayuda» lleva a la portada. Están acá para que conste que no es un olvido.
SIN_AYUDA = {
    "cashops:operational_category_list",
    "cashops:operational_category_create",
    "cashops:operational_category_update",
    "cashops:operational_category_toggle",
    "cashops:rubro_group_list",
    "cashops:rubro_group_create",
    "cashops:rubro_group_update",
    "cashops:rubro_group_toggle",
    "cashops:operational_limit_list",
    "cashops:operational_limit_create",
    "cashops:operational_limit_update",
    "cashops:sucursal_list",
    "cashops:sucursal_create",
    "cashops:sucursal_update",
    "cashops:sucursal_toggle",
    "cashops:empresa_list",
    "cashops:empresa_create",
    "cashops:empresa_update",
    "cashops:empresa_toggle",
    "cashops:set_empresa_activa",
    "cashops:set_empresas_activas",
    "cashops:turno_list",
    "cashops:turno_create",
    "cashops:canal_ingreso_list",
    "cashops:canal_ingreso_create",
    "cashops:canal_ingreso_update",
    "cashops:canal_ingreso_toggle",
    "cashops:reset_operational_data",
}


def _quien_en_asistencia(usuario) -> str:
    if can_administrar(usuario):
        return ADMINISTRACION
    if can_cargar_horarios(usuario):
        return ENCARGADO
    return CAJERO


def _quien_en_caja(usuario) -> str:
    """En Caja y Tesorería, administración es quien ve tesorería o valida el
    efectivo de las cajas. El resto usa la caja como cajero."""
    ve_tesoreria = getattr(usuario, "can_read_treasury", None)
    if (callable(ve_tesoreria) and ve_tesoreria()) or can_validate_cash(usuario):
        return ADMINISTRACION
    return CAJERO


def quien_mira(pantalla: str, usuario) -> str:
    if pantalla.startswith("asistencia:"):
        return _quien_en_asistencia(usuario)
    return _quien_en_caja(usuario)


def url_de_la_guia(slug: str, ancla: str = "") -> str:
    base = reverse("ayuda:guia", args=[slug])
    return f"{base}#{ancla}" if ancla else base


def ayuda_de_la_pantalla(pantalla: str, usuario) -> str:
    """La URL de la ayuda de una pantalla para ese usuario; la portada si no tiene."""
    destino = AYUDA_POR_PANTALLA.get(pantalla, {}).get(quien_mira(pantalla, usuario))
    if destino is None or guia_por_slug(destino[0]) is None:
        return reverse("ayuda:portada")
    return url_de_la_guia(*destino)
