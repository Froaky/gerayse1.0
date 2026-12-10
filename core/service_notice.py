"""Aviso de vencimiento del servicio de alojamiento.

El servicio vence el 9 de cada mes. Este modulo decide, a partir de la fecha de
hoy, si corresponde mostrar el cartel y con que tono:

- faltan mas de 7 dias: nada;
- faltan 7 a 4 dias (del 2 al 5): advertencia (ambar);
- faltan 3 dias o menos, incluido el dia del vencimiento (del 6 al 9): critico (rojo);
- paso el vencimiento (desde el 10) y el mes no figura pagado: "se encuentra
  vencido", en rojo, todos los dias hasta que se registre el pago (ver abajo).

Mes pagado (``ConfiguracionSistema.mes_pagado``, en /admin/): el superusuario elige
el ultimo mes cobrado. Un mes registrado como pagado no muestra ni el aviso del 2
al 9 ni el de vencido. Sin ningun mes registrado, todo vencimiento pasado cuenta
como impago (pedido de Mateo, 10/12/2026: "el 10 deberia decir servicio vencido
hasta que yo lo saque").

Es presentacion pura: no toca dinero, deuda ni datos operativos. No hay nada que
configurar: ``SERVICE_NOTICE_DUE_DAY`` existe solo para apagarlo (0) o correr el
dia si algun mes cambia el vencimiento. El aviso del 2 al 9 lo ve solo el
administrador del sistema: cajeros y tesoreria no deciden el pago.

El copy es un aviso administrativo formal (trato de usted, sin nombres propios):
habla del "servicio de alojamiento" y de "regularizar el saldo", nunca de "la
base de datos". Es un aviso sobre la continuidad del servicio, no una amenaza
sobre los datos.

Servicio vencido: lo ven el administrador y quien tiene lectura de tesoreria (la
administracion del cliente); los cajeros no. No bloquea ninguna operacion. Sale
por dos caminos:

- solo, desde el dia siguiente al vencimiento con el mes impago. Depende del
  aviso mensual: con ``SERVICE_NOTICE_DUE_DAY=0`` o el aviso destildado en
  /admin/ no sale;
- a mano, con el tilde ``ConfiguracionSistema.servicio_vencido``: sale todos los
  dias, diga lo que diga el calendario o el mes pagado, hasta que se destilde.
"""
from __future__ import annotations

import calendar
from datetime import date

from django.conf import settings
from django.utils import timezone

DIA_DE_VENCIMIENTO = 9  # default; settings.SERVICE_NOTICE_DUE_DAY lo puede pisar
DIAS_AVISO = 7          # el cartel aparece cuando faltan 7 dias
DIAS_CRITICO = 3        # y se pone rojo cuando faltan 3

# Se arma a mano para que salga "9 de septiembre de 2026" (minuscula, como
# corresponde en castellano) sin depender de la traduccion de Django, que
# capitaliza los meses.
MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def _fecha_larga(valor: date) -> str:
    return f"{valor.day} de {MESES[valor.month - 1]} de {valor.year}"


def _vencimiento_del_mes(anio: int, mes: int, dia: int) -> date:
    """El dia pedido, o el ultimo del mes si ese mes es mas corto."""
    ultimo = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, min(dia, ultimo))


def proximo_vencimiento(hoy: date, dia: int = DIA_DE_VENCIMIENTO) -> date:
    """El vencimiento de este mes si todavia no paso (hoy inclusive); si no, el del mes que viene."""
    este_mes = _vencimiento_del_mes(hoy.year, hoy.month, dia)
    if hoy <= este_mes:
        return este_mes
    anio, mes = (hoy.year + 1, 1) if hoy.month == 12 else (hoy.year, hoy.month + 1)
    return _vencimiento_del_mes(anio, mes, dia)


def ultimo_vencimiento_pasado(hoy: date, dia: int = DIA_DE_VENCIMIENTO) -> date:
    """El vencimiento mas reciente que ya paso. El dia del vencimiento todavia esta en plazo."""
    este_mes = _vencimiento_del_mes(hoy.year, hoy.month, dia)
    if hoy > este_mes:
        return este_mes
    anio, mes = (hoy.year - 1, 12) if hoy.month == 1 else (hoy.year, hoy.month - 1)
    return _vencimiento_del_mes(anio, mes, dia)


def mes_cubierto(vencimiento: date, mes_pagado: date | None) -> bool:
    """El saldo del mes de ``vencimiento`` figura pagado (vale el mes, no el dia)."""
    if mes_pagado is None:
        return False
    return (mes_pagado.year, mes_pagado.month) >= (vencimiento.year, vencimiento.month)


def servicio_impago(hoy: date, mes_pagado: date | None, dia: int = DIA_DE_VENCIMIENTO) -> bool:
    """Ya paso un vencimiento cuyo mes no figura pagado."""
    return not mes_cubierto(ultimo_vencimiento_pasado(hoy, dia), mes_pagado)


def dia_de_vencimiento_configurado(dia_vencimiento=None) -> int | None:
    """El dia de vencimiento vigente, o ``None`` si el aviso esta apagado por entorno."""
    if dia_vencimiento is None:
        dia_vencimiento = getattr(settings, "SERVICE_NOTICE_DUE_DAY", DIA_DE_VENCIMIENTO)
    try:
        dia = int(dia_vencimiento)
    except (TypeError, ValueError):
        return None
    return dia if 1 <= dia <= 31 else None  # 0 (o cualquier valor fuera de rango) = apagado


def build_service_notice(
    *, hoy: date | None = None, dia_vencimiento: int | None = None, mes_pagado: date | None = None
) -> dict | None:
    """Devuelve ``{"nivel", "vence", "dias", "texto"}`` o ``None`` si hoy no corresponde aviso.

    ``nivel`` es ``warning`` / ``danger`` y lo consume el partial para elegir el color.
    Si el mes del proximo vencimiento ya figura pagado, no hay aviso.
    """
    dia = dia_de_vencimiento_configurado(dia_vencimiento)
    if dia is None:
        return None

    hoy = hoy or timezone.localdate()
    vence = proximo_vencimiento(hoy, dia)
    dias = (vence - hoy).days
    if dias > DIAS_AVISO or mes_cubierto(vence, mes_pagado):
        return None

    nivel = "danger" if dias <= DIAS_CRITICO else "warning"
    fecha = _fecha_larga(vence)
    if dias == 0:
        texto = (
            f"El servicio de alojamiento de Gerayse vence hoy, {fecha}. "
            f"Para evitar la interrupción del sistema, regularice el saldo del mes."
        )
    else:
        quedan = "Queda 1 día" if dias == 1 else f"Quedan {dias} días"
        texto = (
            f"El servicio de alojamiento de Gerayse vence el {fecha}. {quedan}. "
            f"Para evitar la interrupción del sistema, regularice el saldo del mes antes de esa fecha."
        )

    return {"nivel": nivel, "vence": vence, "dias": dias, "texto": texto}


TEXTO_SERVICIO_VENCIDO = "El servicio de alojamiento de Gerayse se encuentra vencido."


def build_overdue_notice() -> dict:
    """Cartel de servicio vencido: siempre rojo y sin fecha, para no decir un mes equivocado
    si el interruptor queda tildado mas de un mes."""
    return {"nivel": "danger", "vence": None, "dias": None, "texto": TEXTO_SERVICIO_VENCIDO}


def _ve_el_servicio_vencido(user) -> bool:
    if getattr(user, "is_admin_role", False):
        return True
    puede_leer_tesoreria = getattr(user, "can_read_treasury", None)
    return bool(puede_leer_tesoreria and puede_leer_tesoreria())


def service_notice_for(user, *, hoy: date | None = None) -> dict | None:
    """Aviso para este usuario, o ``None`` si no le corresponde verlo.

    Una sola consulta por pedido (la fila de configuracion), y los permisos de
    tesoreria se miran solo si el servicio esta vencido.
    """
    if not getattr(user, "is_authenticated", False):
        return None
    from core.models import ConfiguracionSistema

    aviso_mensual_activo, servicio_vencido, mes_pagado = ConfiguracionSistema.estado_de_avisos()
    hoy = hoy or timezone.localdate()
    dia = dia_de_vencimiento_configurado() if aviso_mensual_activo else None
    impago = dia is not None and servicio_impago(hoy, mes_pagado, dia)
    if (servicio_vencido or impago) and _ve_el_servicio_vencido(user):
        return build_overdue_notice()
    if not getattr(user, "is_admin_role", False) or dia is None:
        return None
    return build_service_notice(hoy=hoy, dia_vencimiento=dia, mes_pagado=mes_pagado)
