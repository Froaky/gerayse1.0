import csv
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Case, Count, IntegerField, Prefetch, Q, Value, When
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from core.pagination import pagination_context

from .forms import (
    BoxAnnulForm,
    BoxEditForm,
    CajaAperturaForm,
    CajaValidacionRechazoForm,
    CajaValidacionReversionForm,
    CierreDeclaradoForm,
    CanalIngresoForm,
    GastoComoDeudaForm,
    ClosedBoxMovementAnnulForm,
    ClosedBoxMovementEditForm,
    CierreCajaForm,
    EmpresaForm,
    IngresoEfectivoForm,
    GastoRapidoForm,
    GrupoRubroForm,
    LimiteRubroOperativoForm,
    RubroOperativoForm,
    SucursalForm,
    TurnoForm,
    TransferenciaEntreCajasForm,
    TransferenciaEntreSucursalesForm,
    VentaGeneralForm,
)
from .models import AlertaOperativa, CajaCorreccion, CajaValidacion, CanalIngreso, Caja, CierreCaja, Empresa, GrupoRubro, LimiteRubroOperativo, MovimientoCaja, MovimientoCajaCorreccion, RubroOperativo, Sucursal, Turno
from .permissions import (
    can_correct_closed_box,
    can_correct_movement_in_box,
    can_delete_movement_in_box,
    can_load_debt_on_closed_box,
    can_register_cash_income,
    can_undo_cash_validation,
    can_validate_cash,
    ensure_cash_income,
    ensure_cash_validation,
    ensure_cash_validation_undo,
    ensure_cashops_read,
    ensure_correct_movement_in_box,
    ensure_cashops_write,
    ensure_closed_box_correction,
    ensure_config_read,
    ensure_config_write,
    ensure_delete_movement_in_box,
)
from .services import (
    annul_box,
    annul_box_movement,
    annul_box_originated_debt,
    BRANCH_TRANSFER_DISABLED_REASON,
    CLOSING_DIFF_THRESHOLD,
    CODIGO_DEUDA_CAJA_CON_PAGOS,
    TEXTO_DEUDA_CAJA_CON_PAGOS,
    OPERATIONAL_ALERT_SCOPE_POLICY,
    OPERATIONAL_ALERT_SCOPE_POLICY_RULES,
    build_box_activity_timeline,
    build_alert_panel_queryset,
    build_box_control_scope,
    build_branch_control_scope,
    build_global_control_scope,
    build_management_daily_matrix,
    build_operational_control_snapshot,
    build_operational_period_summary,
    build_box_sales_breakdown,
    close_box,
    describe_box_follow_up,
    get_cash_movement_type_label,
    get_income_channel_map,
    is_box_movement_deletable,
    is_box_movement_correctable,
    open_box,
    register_box_expense_debt,
    register_cash_income,
    register_general_sale,
    register_expense,
    reject_box_cash,
    revert_box_cash_validation,
    update_declared_closing_cash,
    resync_operational_control_for_rubro,
    transfer_between_boxes,
    transfer_between_branches,
    update_box_metadata,
    update_box_movement,
    validate_box_cash,
)
def _boxes_for_request(request):
    queryset = Caja.objects.select_related("sucursal", "turno", "usuario").exclude(estado=Caja.Estado.ANULADA)
    if request.user.is_authenticated and request.user.is_cashops_admin():
        empresa_ids = _get_empresa_ids(request)
        return queryset.filter(sucursal__empresa_id__in=empresa_ids)
    return queryset.filter(usuario=request.user, sucursal__empresa_id__in=_get_empresa_ids(request))


def _owned_open_boxes(request):
    queryset = Caja.objects.select_related("turno", "sucursal", "usuario").filter(estado=Caja.Estado.ABIERTA)
    if request.user.is_authenticated and request.user.is_cashops_admin():
        empresa_ids = _get_empresa_ids(request)
        return queryset.filter(sucursal__empresa_id__in=empresa_ids)
    return queryset.filter(usuario=request.user, sucursal__empresa_id__in=_get_empresa_ids(request))


def _box_movements_prefetch():
    return Prefetch(
        "movimientos",
        queryset=MovimientoCaja.objects.select_related("creado_por", "rubro_operativo", "transferencia").prefetch_related(
            Prefetch(
                "correcciones",
                queryset=MovimientoCajaCorreccion.objects.select_related("creado_por").order_by("-creado_en", "-id"),
                to_attr="prefetched_corrections",
            )
        ).order_by("-creado_en", "-id"),
        to_attr="prefetched_movements",
    )


def _box_tracking_movements_prefetch():
    """Movimientos para el listado de seguimiento: solo lo que hace falta para
    sumar (saldo, ventas, ultima actividad). El listado no muestra quien cargo
    cada movimiento ni sus correcciones; eso queda para el detalle de la caja."""
    return Prefetch(
        "movimientos",
        queryset=MovimientoCaja.objects.order_by("-creado_en", "-id"),
        to_attr="prefetched_movements",
    )


def _get_box_for_request(request, box_id: int):
    box = get_object_or_404(Caja.objects.select_related("sucursal", "turno", "usuario"), pk=box_id)
    if request.user.is_authenticated and request.user.is_cashops_admin():
        empresa_ids = _get_empresa_ids(request)
        if box.sucursal.empresa_id not in empresa_ids:
            raise PermissionDenied("Esta caja no pertenece a las empresas seleccionadas.")
        return box
    if box.usuario_id != request.user.id:
        raise PermissionDenied("No tenes permiso para operar esta caja.")
    if box.sucursal.empresa_id not in _get_empresa_ids(request):
        raise PermissionDenied("Esta caja no pertenece a tus empresas seleccionadas.")
    return box


def _get_box_for_read(request, box_id: int):
    """Lectura de caja: dueño/admin como siempre, y ademas quien valida efectivo.

    EP-13: el validador necesita abrir el detalle de cajas ajenas pendientes
    para cotejar antes de validar; el acceso es de solo lectura y respeta el
    scope de empresas de la sesion.
    """
    try:
        return _get_box_for_request(request, box_id)
    except PermissionDenied:
        if not can_validate_cash(request.user):
            raise
        box = get_object_or_404(Caja.objects.select_related("sucursal", "turno", "usuario"), pk=box_id)
        if box.sucursal.empresa_id not in _get_empresa_ids(request):
            raise
        return box


def _require_cashops_admin(request) -> None:
    ensure_config_write(request.user)


def _require_config_read(request) -> None:
    ensure_config_read(request.user)


def _require_config_write(request) -> None:
    ensure_config_write(request.user)


def _require_cashops_read(request) -> None:
    ensure_cashops_read(request.user)


def _require_cashops_write(request) -> None:
    ensure_cashops_write(request.user)


def _require_cash_income(request) -> None:
    ensure_cash_income(request.user)


def _is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _hx_redirect(url: str) -> HttpResponse:
    response = HttpResponse(status=204)
    response["HX-Redirect"] = url
    return response


def _safe_next_url(request, default_url: str) -> str:
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return default_url


def _texto_aviso_duplicado(deudas) -> str:
    """Aviso de posible duplicado, con los datos que sirven para reconocerlo.

    Va la caja de origen porque es lo unico que separa dos facturas del mismo
    proveedor, sucursal, fecha e importe.
    """
    detalle = "; ".join(f"#{deuda.pk} {deuda.concepto} ({deuda.origen_label})" for deuda in deudas)
    cuantas = "una deuda igual" if len(deudas) == 1 else f"{len(deudas)} deudas iguales"
    return (
        f"Ojo: ya hay {cuantas} de este proveedor, con la misma sucursal, la misma fecha "
        f"de factura y el mismo importe: {detalle}. Si igual corresponde cargarla, "
        "guarda de nuevo y se registra."
    )


def _render_form(request, full_template: str, partial_template: str, context: dict, status: int = 200):
    template = partial_template if _is_htmx(request) else full_template
    return render(request, template, context, status=status)


def _get_empresa_ids(request):
    """Retorna la lista de empresa IDs seleccionados en sesión (multi-empresa)."""
    ids = request.session.get("empresa_ids")
    if ids is not None:
        return ids
    # Compatibilidad con la clave vieja
    if request.user.is_authenticated:
        allowed_ids = list(request.user.empresas_permitidas.values_list("pk", flat=True))
        old_id = request.session.get("empresa_activa_id")
        if old_id and old_id in allowed_ids:
            return [old_id]
        return allowed_ids
    return []


def _get_empresa_activa(request):
    """Retorna la única empresa activa si hay exactamente una seleccionada; None si hay 0 o 2+."""
    ids = _get_empresa_ids(request)
    if len(ids) == 1:
        try:
            return Empresa.objects.get(pk=ids[0], activa=True)
        except Empresa.DoesNotExist:
            return None
    return None


def _sucursales_for_empresa(request):
    """Queryset de sucursales filtrado por las empresas seleccionadas en sesión."""
    qs = Sucursal.objects.all()
    empresa_ids = _get_empresa_ids(request)
    return qs.filter(empresa_id__in=empresa_ids)


def _sucursales_for_dashboard(request):
    return _sucursales_for_empresa(request)


def _apply_validation_error(form, error: ValidationError) -> None:
    if hasattr(error, "message_dict"):
        for field, messages_list in error.message_dict.items():
            target = field if field in form.fields else None
            for message in messages_list:
                form.add_error(target, message)
        return
    for message in error.messages:
        form.add_error(None, message)


def _handle_operation_error(form, error: Exception, fallback_message: str) -> None:
    if isinstance(error, ValidationError):
        _apply_validation_error(form, error)
    else:
        form.add_error(None, fallback_message)


def _deuda_con_pagos_que_traba(error: Exception) -> int | None:
    """Numero de la deuda con pagos que impide eliminar la caja, si es ese error."""
    if not isinstance(error, ValidationError) or not hasattr(error, "error_dict"):
        return None
    for detalle in error.error_dict.get("motivo", []):
        if detalle.code == CODIGO_DEUDA_CAJA_CON_PAGOS:
            return detalle.params["deuda_id"]
    return None


def _aviso_deuda_con_pagos(deuda_id: int):
    """El mismo aviso del servicio, con el numero como link a la deuda en otra
    pestana: una deuda con pagos no tiene Anular, hay que entrar a sus pagos."""
    link = format_html(
        '<a href="{}" target="_blank" rel="noopener">#{}</a>',
        reverse("treasury:cuentas_por_pagar_detail", args=[deuda_id]),
        deuda_id,
    )
    return format_html(TEXTO_DEUDA_CAJA_CON_PAGOS, deuda=link)


def _build_close_preview_context(box: Caja, raw_amount: str | None = None):
    saldo_fisico = None
    diferencia = None
    requires_justification = False
    invalid_amount = False
    has_preview = False

    if raw_amount not in (None, ""):
        try:
            saldo_fisico = Decimal(raw_amount)
            diferencia = saldo_fisico - box.saldo_esperado
            requires_justification = abs(diferencia) > CLOSING_DIFF_THRESHOLD
            has_preview = True
        except (InvalidOperation, TypeError):
            invalid_amount = True

    return {
        "box": box,
        "saldo_esperado": box.saldo_esperado,
        "saldo_fisico": saldo_fisico,
        "diferencia": diferencia,
        "requires_justification": requires_justification,
        "closing_diff_threshold": CLOSING_DIFF_THRESHOLD,
        "invalid_amount": invalid_amount,
        "has_preview": has_preview,
    }


def _parse_dashboard_date(request):
    parsed = parse_date(request.GET.get("fecha") or "")
    return parsed or timezone.localdate()


def _parse_dashboard_period(request):
    default_date = _parse_dashboard_date(request)
    period_from = parse_date(request.GET.get("fecha_desde") or "") or default_date
    period_to = parse_date(request.GET.get("fecha_hasta") or "") or period_from
    if period_to < period_from:
        period_from, period_to = period_to, period_from
    return period_from, period_to


def _default_month_range():
    today = timezone.localdate()
    first_day = today.replace(day=1)
    if today.month == 12:
        next_month = today.replace(year=today.year + 1, month=1, day=1)
    else:
        next_month = today.replace(month=today.month + 1, day=1)
    return first_day, next_month - timezone.timedelta(days=1)


def _parse_management_matrix_filters(request, empresa_ids=None):
    default_from, default_to = _default_month_range()
    date_from = parse_date(request.GET.get("fecha_desde") or "") or default_from
    date_to = parse_date(request.GET.get("fecha_hasta") or "") or default_to
    if date_to < date_from:
        date_from, date_to = date_to, date_from

    sucursal = None
    sucursal_id = request.GET.get("sucursal")
    if sucursal_id:
        try:
            sucursal_qs = Sucursal.objects.filter(activa=True)
            if empresa_ids is not None:
                sucursal_qs = sucursal_qs.filter(empresa_id__in=empresa_ids)
            sucursal = sucursal_qs.get(pk=int(sucursal_id))
        except (Sucursal.DoesNotExist, TypeError, ValueError):
            sucursal = None
    return date_from, date_to, sucursal


def _resolve_dashboard_scope(request):
    is_admin = request.user.is_authenticated and request.user.is_cashops_admin()
    requested_scope = (request.GET.get("scope") or ("global" if is_admin else "")).lower()
    selected_box = None
    selected_branch = None
    snapshot = None
    scope_date = _parse_dashboard_date(request)
    has_explicit_dates = bool(request.GET.get("fecha_desde") or request.GET.get("fecha_hasta") or request.GET.get("fecha"))
    period_from, period_to = _parse_dashboard_period(request)

    empresa_ids = _get_empresa_ids(request)

    if requested_scope == "box":
        box_id = request.GET.get("box")
        if box_id:
            try:
                selected_box = _get_box_for_request(request, int(box_id))
            except (TypeError, ValueError):
                selected_box = None
        if selected_box is None:
            requested_scope = "global" if is_admin else ""
        else:
            scope_date = selected_box.fecha_operativa
            snapshot = build_operational_control_snapshot(
                build_box_control_scope(caja=selected_box),
                sync_alerts=True,
            )
    elif requested_scope == "branch" and is_admin:
        branch_id = request.GET.get("sucursal")
        if branch_id:
            try:
                selected_branch = Sucursal.objects.get(pk=int(branch_id), activa=True)
            except (Sucursal.DoesNotExist, TypeError, ValueError):
                selected_branch = None
        if selected_branch is None:
            requested_scope = "global"
        else:
            snapshot = build_operational_period_summary(
                date_from=period_from,
                date_to=period_to,
                sucursal=selected_branch,
            )
    elif requested_scope == "global" and is_admin:
        if not has_explicit_dates:
            period_from, period_to = _default_month_range()
        snapshot = build_operational_period_summary(
            date_from=period_from,
            date_to=period_to,
            empresa_ids=empresa_ids,
        )
        if snapshot and empresa_ids:
            empresas_filtradas = list(Empresa.objects.filter(pk__in=empresa_ids).order_by("nombre"))
            snapshot["scope_label"] = ", ".join(e.nombre for e in empresas_filtradas)
    else:
        requested_scope = "global" if is_admin else ""

    return {
        "scope_name": requested_scope,
        "scope_date": scope_date,
        "selected_box": selected_box,
        "selected_branch": selected_branch,
        "snapshot": snapshot,
        "is_admin": is_admin,
        "period_from": period_from,
        "period_to": period_to,
    }


@login_required
def dashboard(request):
    _require_cashops_read(request)
    is_admin = request.user.is_authenticated and request.user.is_cashops_admin()
    if not request.GET.get("scope") and not is_admin:
        open_boxes = Caja.objects.filter(usuario=request.user, estado=Caja.Estado.ABIERTA)
        if open_boxes.count() == 1:
            box = open_boxes.first()
            return redirect(f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}")

    boxes = _boxes_for_request(request).order_by("-abierta_en")
    scope_context = _resolve_dashboard_scope(request)
    selected_box = scope_context["selected_box"]
    dashboard_snapshot = scope_context["snapshot"]

    recent_movements = []
    selected_box_sales_breakdown = {"total": Decimal("0.00"), "groups": [], "movements": []}
    if selected_box is not None:
        recent_movements = (
            selected_box.movimientos.select_related("transferencia", "creado_por", "rubro_operativo")
            .order_by("-creado_en", "-id")[:20]
        )
        selected_box_sales_breakdown = build_box_sales_breakdown(
            selected_box.movimientos.select_related("creado_por", "rubro_operativo", "transferencia").order_by("-creado_en", "-id")
        )
        channel_map = get_income_channel_map()
        for movement in recent_movements:
            movement.tipo_label = get_cash_movement_type_label(movement.tipo, channel_map)

    is_admin = scope_context["is_admin"]

    # Caja devuelta por rechazo: el cajero tiene que ver el motivo textual de
    # administracion en su propia pantalla, no enterarse por otro canal.
    selected_box_rejection = None
    if selected_box is not None and selected_box.validacion_estado == Caja.ValidacionEstado.RECHAZADA:
        selected_box_rejection = (
            selected_box.validaciones.filter(accion=CajaValidacion.Accion.RECHAZO)
            .select_related("usuario")
            .first()
        )

    context = {
        "selected_box": selected_box,
        "selected_box_rejection": selected_box_rejection,
        "selected_branch": scope_context["selected_branch"],
        "open_boxes": boxes.filter(estado=Caja.Estado.ABIERTA),
        "recent_movements": recent_movements,
        "selected_box_sales_breakdown": selected_box_sales_breakdown,
        "turnos_disponibles": Turno.objects.select_related("empresa").all() if is_admin else [],
        "sucursales": _sucursales_for_dashboard(request).filter(activa=True) if is_admin else [],
        "dashboard_scope": scope_context["scope_name"],
        "dashboard_scope_date": scope_context["scope_date"],
        "dashboard_period_from": scope_context["period_from"],
        "dashboard_period_to": scope_context["period_to"],
        "dashboard_snapshot": dashboard_snapshot,
        "alertas": dashboard_snapshot["active_alerts"][:4] if dashboard_snapshot else [],
        "is_cashops_admin": is_admin,
        "can_register_cash_income": can_register_cash_income(request.user),
    }
    return render(request, "cashops/dashboard.html", context)


# El seguimiento muestra de a una pagina: sin tope, la pantalla traia todas las
# cajas de la historia y tardaba mas cada mes.
CAJAS_POR_PAGINA = 50


@login_required
def box_tracking_view(request):
    _require_cashops_read(request)
    empresa_ids = _get_empresa_ids(request)
    sucursales = _sucursales_for_dashboard(request).filter(activa=True).order_by("nombre")
    selected_branch_ids = []
    for raw_id in request.GET.getlist("sucursal"):
        try:
            selected_branch_ids.append(int(raw_id))
        except (TypeError, ValueError):
            continue

    status_filter = (request.GET.get("estado") or "todas").lower()
    date_from = parse_date(request.GET.get("fecha_desde") or "")
    date_to = parse_date(request.GET.get("fecha_hasta") or "")

    boxes = (
        _boxes_for_request(request)
        .select_related("sucursal", "turno", "usuario", "cerrada_por", "validada_por")
        .prefetch_related(_box_tracking_movements_prefetch())
        .order_by("-fecha_operativa", "-abierta_en", "-id")
    )
    if selected_branch_ids:
        boxes = boxes.filter(sucursal_id__in=selected_branch_ids)
    if date_from:
        boxes = boxes.filter(fecha_operativa__gte=date_from)
    if date_to:
        boxes = boxes.filter(fecha_operativa__lte=date_to)
    if status_filter == "abiertas":
        boxes = boxes.filter(estado=Caja.Estado.ABIERTA)
    elif status_filter == "cerradas":
        boxes = boxes.filter(estado=Caja.Estado.CERRADA)

    # Solo se arman las cajas de la pagina pedida. Lo que se repetia por caja se
    # resuelve una vez (canales) o sobre los movimientos ya leidos (saldo), asi
    # la cantidad de consultas no depende de cuantas cajas haya.
    page = Paginator(boxes, CAJAS_POR_PAGINA).get_page(request.GET.get("page"))
    channel_map = get_income_channel_map()
    rows = []
    can_fix_boxes = can_correct_closed_box(request.user)
    can_undo_validation = can_undo_cash_validation(request.user)
    return_to = request.get_full_path()
    box_action_query = urlencode({"next": return_to})
    for box in page.object_list:
        movements = list(getattr(box, "prefetched_movements", []))
        sales_breakdown = build_box_sales_breakdown(movements, channel_map=channel_map)
        follow_up = describe_box_follow_up(box, movements)
        rows.append(
            {
                "box": box,
                "movements": movements,
                "saldo_esperado": box.saldo_esperado_segun(movements),
                "sales_breakdown": sales_breakdown,
                "follow_up": follow_up,
                "resume_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
                "detail_url": reverse("cashops:box_detail", args=[box.pk]),
                "can_edit_box": can_fix_boxes,
                "edit_url": f"{reverse('cashops:box_edit', args=[box.pk])}?{box_action_query}",
                "delete_url": f"{reverse('cashops:box_delete', args=[box.pk])}?{box_action_query}",
                "can_undo_validation": (
                    can_undo_validation
                    and box.estado == Caja.Estado.CERRADA
                    and box.validacion_estado == Caja.ValidacionEstado.VALIDADA
                ),
                "undo_validation_url": f"{reverse('cashops:box_validation_undo', args=[box.pk])}?{box_action_query}",
            }
        )

    return render(
        request,
        "cashops/box_tracking.html",
        {
            "title": "Seguimiento de cajas",
            "rows": rows,
            "total_cajas": page.paginator.count,
            "pagination": pagination_context(request, page, "cajas"),
            "sucursales": sucursales,
            "selected_branch_ids": selected_branch_ids,
            "status_filter": status_filter,
            "fecha_desde": request.GET.get("fecha_desde", ""),
            "fecha_hasta": request.GET.get("fecha_hasta", ""),
            "empresa_ids": empresa_ids,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def box_edit_view(request, box_id: int):
    _require_cashops_read(request)
    box = _get_box_for_request(request, box_id)
    default_back_url = reverse("cashops:box_tracking")
    back_url = _safe_next_url(request, default_back_url)
    form = BoxEditForm(
        request.POST or None,
        box=box,
        actor=request.user,
        empresa_ids=_get_empresa_ids(request),
    )
    form_action = f"{reverse('cashops:box_edit', args=[box.id])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            update_box_metadata(
                caja=box,
                usuario=form.cleaned_data["usuario"],
                sucursal=form.cleaned_data["sucursal"],
                turno=form.cleaned_data["turno"],
                fecha_operativa=form.cleaned_data["fecha_operativa"],
                monto_inicial=form.cleaned_data["monto_inicial"],
                motivo=form.cleaned_data["motivo"],
                actor=request.user,
            )
        except (ValidationError, PermissionDenied) as exc:
            _handle_operation_error(form, exc, "No se pudo editar la caja.")
        else:
            messages.success(request, f"Caja #{box.id} editada correctamente.")
            return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar caja #{box.id}",
            "subtitle": "Seguro que querés editar esta caja completa? Se guardará el motivo y se recalcularán los saldos si corresponde.",
            "form": form,
            "submit_label": "Confirmar edición",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def box_delete_view(request, box_id: int):
    _require_cashops_read(request)
    box = _get_box_for_request(request, box_id)
    default_back_url = reverse("cashops:box_tracking")
    back_url = _safe_next_url(request, default_back_url)
    form = BoxAnnulForm(request.POST or None)
    form_action = f"{reverse('cashops:box_delete', args=[box.id])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            annul_box(
                caja=box,
                motivo=form.cleaned_data["motivo"],
                actor=request.user,
            )
        except (ValidationError, PermissionDenied) as exc:
            deuda_id = _deuda_con_pagos_que_traba(exc)
            # El link solo para quien puede abrir tesoreria; al resto, el texto.
            if deuda_id is not None and request.user.can_read_treasury():
                form.add_error("motivo", _aviso_deuda_con_pagos(deuda_id))
            else:
                _handle_operation_error(form, exc, "No se pudo eliminar la caja.")
        else:
            messages.success(request, f"Caja #{box.id} eliminada correctamente.")
            return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Eliminar caja #{box.id}",
            "subtitle": "Seguro que querés eliminar esta caja completa? No se borra la auditoría: la caja queda anulada y sus movimientos dejan de contar.",
            "form": form,
            "submit_label": "Confirmar eliminación",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
def box_detail_view(request, box_id: int):
    _require_cashops_read(request)
    box = _get_box_for_read(request, box_id)
    box = (
        Caja.objects.select_related("sucursal", "turno", "usuario", "cerrada_por")
        .prefetch_related(_box_movements_prefetch(), "cierre__justificacion")
        .get(pk=box.pk)
    )
    movements = list(getattr(box, "prefetched_movements", []))
    sales_breakdown = build_box_sales_breakdown(movements)
    follow_up = describe_box_follow_up(box, movements)
    timeline = build_box_activity_timeline(box, movements)
    latest_event = timeline[0] if timeline else None
    channel_map = get_income_channel_map()
    can_fix_closed_box = can_correct_closed_box(request.user)
    # Editar por movimiento: en cajas cerradas rige el permiso de correccion
    # de cerradas; en abiertas, el permiso propio de caja abierta (US-01).
    can_fix_movements = can_correct_movement_in_box(request.user, box)
    can_delete_here = can_delete_movement_in_box(request.user, box)
    return_to = request.get_full_path()
    correction_query = urlencode({"next": return_to})
    for movement in movements:
        movement.tipo_label = get_cash_movement_type_label(movement.tipo, channel_map)
        movement.can_edit = can_fix_movements and is_box_movement_correctable(movement)
        movement.can_delete = can_delete_here and is_box_movement_deletable(movement)
        if movement.can_edit:
            movement.edit_url = f"{reverse('cashops:closed_box_movement_edit', args=[movement.pk])}?{correction_query}"
        if movement.can_delete:
            movement.delete_url = f"{reverse('cashops:box_movement_delete', args=[movement.pk])}?{correction_query}"

    # Gasto cargado como deuda (CuentaPorPagar): se elimina con el mismo permiso.
    if can_delete_here:
        for event in timeline:
            if event.get("kind") == "GASTO_DEUDA" and event.get("debt_active") and event.get("debt_id"):
                event["delete_url"] = f"{reverse('cashops:box_debt_delete', args=[event['debt_id']])}?{correction_query}"

    last_rejection = None
    if box.validacion_estado == Caja.ValidacionEstado.RECHAZADA:
        last_rejection = (
            box.validaciones.filter(accion=CajaValidacion.Accion.RECHAZO)
            .select_related("usuario")
            .first()
        )

    can_undo_validation = (
        can_undo_cash_validation(request.user)
        and box.estado == Caja.Estado.CERRADA
        and box.validacion_estado == Caja.ValidacionEstado.VALIDADA
    )

    return render(
        request,
        "cashops/box_detail.html",
        {
            "box": box,
            "movements": movements,
            "can_undo_validation": can_undo_validation,
            "undo_validation_url": f"{reverse('cashops:box_validation_undo', args=[box.pk])}?{correction_query}",
            "sales_breakdown": sales_breakdown,
            "follow_up": follow_up,
            "last_rejection": last_rejection,
            "timeline": timeline,
            "latest_event": latest_event,
            "can_correct_closed_box": can_fix_closed_box,
            "resume_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
            "tracking_url": reverse("cashops:box_tracking"),
        },
    )


def _get_correctable_movement_for_request(request, movement_id: int) -> MovimientoCaja:
    movement = get_object_or_404(
        MovimientoCaja.objects.select_related("caja", "caja__sucursal", "caja__turno", "caja__usuario", "rubro_operativo"),
        pk=movement_id,
    )
    # El permiso depende del estado de la caja: cerrada exige correccion de
    # cerradas; abierta acepta ademas el permiso propio de caja abierta.
    ensure_correct_movement_in_box(request.user, movement.caja)
    _get_box_for_request(request, movement.caja_id)
    return movement


@login_required
@require_http_methods(["GET", "POST"])
def closed_box_movement_edit_view(request, movement_id: int):
    _require_cashops_read(request)
    movement = _get_correctable_movement_for_request(request, movement_id)
    form = ClosedBoxMovementEditForm(request.POST or None, movement=movement)
    default_back_url = reverse("cashops:box_detail", args=[movement.caja_id])
    back_url = _safe_next_url(request, default_back_url)
    form_action = f"{reverse('cashops:closed_box_movement_edit', args=[movement.id])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            update_box_movement(
                movement=movement,
                monto=form.cleaned_data["monto"],
                categoria=form.cleaned_data["categoria"],
                observacion=form.cleaned_data["observacion"],
                rubro_operativo=form.cleaned_data["rubro_operativo"],
                motivo=form.cleaned_data["motivo"],
                actor=request.user,
            )
        except ValidationError as exc:
            _apply_validation_error(form, exc)
        else:
            messages.success(request, f"Caja #{movement.caja_id}: movimiento #{movement.id} editado correctamente.")
            if _is_htmx(request):
                return _hx_redirect(back_url)
            return redirect(back_url)
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar movimiento #{movement.id}",
            "subtitle": "La corrección queda auditada con su motivo y los saldos de la caja se recalculan solos.",
            "form": form,
            "submit_label": "Confirmar edicion",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" else 200,
    )


def _get_deletable_movement_for_request(request, movement_id: int) -> MovimientoCaja:
    movement = get_object_or_404(
        MovimientoCaja.objects.select_related("caja", "caja__sucursal", "caja__turno", "caja__usuario", "rubro_operativo"),
        pk=movement_id,
    )
    # Aislamiento empresa/sucursal/propiedad primero, luego el permiso de borrado.
    _get_box_for_request(request, movement.caja_id)
    ensure_delete_movement_in_box(request.user, movement.caja)
    return movement


def _get_deletable_debt_for_request(request, debt_id: int):
    from treasury.models import CuentaPorPagar

    debt = get_object_or_404(
        CuentaPorPagar.objects.select_related("caja_origen"),
        pk=debt_id,
        caja_origen__isnull=False,
    )
    # Aislamiento empresa/sucursal/propiedad primero, luego el permiso de borrado.
    _get_box_for_request(request, debt.caja_origen_id)
    ensure_delete_movement_in_box(request.user, debt.caja_origen)
    return debt


@login_required
@require_http_methods(["GET", "POST"])
def box_debt_delete_view(request, debt_id: int):
    _require_cashops_read(request)
    debt = _get_deletable_debt_for_request(request, debt_id)
    form = ClosedBoxMovementAnnulForm(request.POST or None)
    default_back_url = reverse("cashops:box_detail", args=[debt.caja_origen_id])
    back_url = _safe_next_url(request, default_back_url)
    form_action = f"{reverse('cashops:box_debt_delete', args=[debt.id])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            annul_box_originated_debt(
                deuda=debt,
                motivo=form.cleaned_data["motivo"],
                actor=request.user,
            )
        except ValidationError as exc:
            _apply_validation_error(form, exc)
        else:
            messages.success(request, f"Caja #{debt.caja_origen_id}: gasto como deuda #{debt.id} eliminado correctamente.")
            if _is_htmx(request):
                return _hx_redirect(back_url)
            return redirect(back_url)
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Eliminar gasto como deuda #{debt.id}",
            "subtitle": "Seguro que queres eliminar esta deuda cargada de mas? No se borra el registro: queda anulada con auditoria. Si ya tiene pagos, primero resolvelos en tesoreria.",
            "form": form,
            "submit_label": "Confirmar eliminacion",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def box_movement_delete_view(request, movement_id: int):
    _require_cashops_read(request)
    movement = _get_deletable_movement_for_request(request, movement_id)
    form = ClosedBoxMovementAnnulForm(request.POST or None)
    default_back_url = reverse("cashops:box_detail", args=[movement.caja_id])
    back_url = _safe_next_url(request, default_back_url)
    form_action = f"{reverse('cashops:box_movement_delete', args=[movement.id])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            annul_box_movement(
                movement=movement,
                motivo=form.cleaned_data["motivo"],
                actor=request.user,
            )
        except ValidationError as exc:
            _apply_validation_error(form, exc)
        else:
            messages.success(request, f"Caja #{movement.caja_id}: carga #{movement.id} eliminada correctamente.")
            if _is_htmx(request):
                return _hx_redirect(back_url)
            return redirect(back_url)
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Eliminar movimiento #{movement.id}",
            "subtitle": "Seguro que queres eliminar este movimiento? No se borra el registro: queda anulado con auditoria y el saldo se ajusta solo.",
            "form": form,
            "submit_label": "Confirmar eliminacion",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" else 200,
    )


@login_required
def alert_panel(request):
    _require_config_read(request)
    estado = (request.GET.get("estado") or "activas").lower()
    alcance = (request.GET.get("alcance") or "todos").lower()
    periodo_desde = parse_date(request.GET.get("periodo_desde") or request.GET.get("fecha_desde") or "")
    periodo_hasta = parse_date(request.GET.get("periodo_hasta") or request.GET.get("fecha_hasta") or "")
    rubro = None
    sucursal = None

    rubro_id = request.GET.get("rubro")
    if rubro_id:
        try:
            rubro = RubroOperativo.objects.get(pk=int(rubro_id))
        except (RubroOperativo.DoesNotExist, TypeError, ValueError):
            rubro = None
    sucursal_id = request.GET.get("sucursal")
    if sucursal_id:
        try:
            sucursal = Sucursal.objects.get(pk=int(sucursal_id))
        except (Sucursal.DoesNotExist, TypeError, ValueError):
            sucursal = None

    empresa_ids = _get_empresa_ids(request)
    alertas = build_alert_panel_queryset(
        estado=estado,
        periodo_desde=periodo_desde,
        periodo_hasta=periodo_hasta,
        rubro=rubro,
        sucursal=sucursal,
        alcance=alcance,
        empresa_ids=empresa_ids,
    )
    sucursales_qs = Sucursal.objects.filter(activa=True)
    if empresa_ids is not None:
        sucursales_qs = sucursales_qs.filter(empresa_id__in=empresa_ids)
    return render(
        request,
        "cashops/alert_panel.html",
        {
            "alertas": alertas,
            "estado_actual": estado,
            "alcance_actual": alcance,
            "periodo_desde": periodo_desde.isoformat() if periodo_desde else "",
            "periodo_hasta": periodo_hasta.isoformat() if periodo_hasta else "",
            "rubro_actual": rubro.pk if rubro else "",
            "sucursal_actual": sucursal.pk if sucursal else "",
            "rubros": RubroOperativo.objects.order_by("nombre"),
            "sucursales": sucursales_qs.order_by("nombre"),
            "scope_policy": OPERATIONAL_ALERT_SCOPE_POLICY,
            "scope_policy_rules": OPERATIONAL_ALERT_SCOPE_POLICY_RULES,
            "puede_resolver_alertas": request.user.is_cashops_admin(),
        },
    )


@login_required
def management_matrix(request):
    _require_config_read(request)
    empresa_ids = _get_empresa_ids(request)
    date_from, date_to, sucursal = _parse_management_matrix_filters(request, empresa_ids=empresa_ids)
    matrix = build_management_daily_matrix(
        date_from=date_from,
        date_to=date_to,
        sucursal=sucursal,
        empresa_ids=empresa_ids,
    )
    sucursales_qs = Sucursal.objects.filter(activa=True)
    if empresa_ids is not None:
        sucursales_qs = sucursales_qs.filter(empresa_id__in=empresa_ids)
    return render(
        request,
        "cashops/management_matrix.html",
        {
            "matrix": matrix,
            "sucursales": sucursales_qs.order_by("nombre"),
            "selected_sucursal": sucursal,
            "fecha_desde": date_from.isoformat(),
            "fecha_hasta": date_to.isoformat(),
        },
    )


@login_required
def management_matrix_export(request):
    _require_config_read(request)
    empresa_ids = _get_empresa_ids(request)
    date_from, date_to, sucursal = _parse_management_matrix_filters(request, empresa_ids=empresa_ids)
    matrix = build_management_daily_matrix(
        date_from=date_from,
        date_to=date_to,
        sucursal=sucursal,
        empresa_ids=empresa_ids,
    )
    filename_scope = sucursal.codigo if sucursal else "global"
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="matriz-control-{filename_scope}-{date_from:%Y%m%d}-{date_to:%Y%m%d}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(["Matriz diaria de control"])
    writer.writerow(["Desde", date_from.isoformat(), "Hasta", date_to.isoformat(), "Sucursal", sucursal.nombre if sucursal else "Global"])
    writer.writerow([])
    writer.writerow(["Resumen diario"])
    writer.writerow(
        ["Fecha"]
        + [channel["label"] for channel in matrix["channels"]]
        + [f"Egreso {rubro['nombre']}" for rubro in matrix["rubros"]]
        + ["Facturacion separada", "Ingresos", "Egresos", "Resultado"]
    )
    for day in matrix["days"]:
        writer.writerow(
            [day["date"].isoformat()]
            + [day["income_by_channel"][channel["key"]] for channel in matrix["channels"]]
            + [day["expense_by_rubro"][rubro["id"]] for rubro in matrix["rubros"]]
            + [day["total_excluded_income"], day["total_income"], day["total_expense"], day["net_result"]]
        )
    writer.writerow([])
    writer.writerow(["Detalle trazable"])
    writer.writerow(["ID", "Fecha operativa", "Sucursal", "Caja", "Tipo", "Sentido", "Rubro", "Monto", "Categoria", "Observacion", "Usuario"])
    for movement in matrix["detail_movements"]:
        writer.writerow(
            [
                movement.pk,
                movement.caja.fecha_operativa.isoformat(),
                movement.caja.sucursal.nombre,
                movement.caja_id,
                movement.get_tipo_display() if hasattr(movement, "get_tipo_display") else movement.tipo,
                movement.get_sentido_display(),
                movement.rubro_operativo.nombre if movement.rubro_operativo_id else "",
                movement.monto,
                movement.categoria,
                movement.observacion,
                str(movement.creado_por) if movement.creado_por else "",
            ]
        )
    return response


@login_required
def operational_category_list(request):
    _require_config_read(request)
    categories = (
        RubroOperativo.objects.select_related("grupo")
        .annotate(limit_count=Count("limites"))
        .order_by("nombre")
    )
    return render(
        request,
        "cashops/operational_category_list.html",
        {
            "categories": categories,
        },
    )


@login_required
def rubro_group_list(request):
    _require_config_read(request)
    groups = GrupoRubro.objects.prefetch_related("rubros").order_by("nombre")
    return render(
        request,
        "cashops/rubro_group_list.html",
        {
            "groups": groups,
            "ungrouped_count": RubroOperativo.objects.filter(grupo__isnull=True, activo=True).count(),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def rubro_group_create(request):
    _require_config_write(request)
    form = GrupoRubroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            group = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo guardar el grupo.")
        else:
            messages.success(request, f"Grupo {group.nombre} guardado.")
            url = reverse("cashops:rubro_group_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nuevo grupo de rubros",
            "subtitle": "Junta varios rubros en una sola fila de la situacion economica.",
            "form": form,
            "submit_label": "Guardar grupo",
            "back_url": reverse("cashops:rubro_group_list"),
            "form_action": reverse("cashops:rubro_group_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def rubro_group_update(request, group_id: int):
    _require_config_write(request)
    group = get_object_or_404(GrupoRubro, pk=group_id)
    form = GrupoRubroForm(request.POST or None, instance=group)
    if request.method == "POST" and form.is_valid():
        try:
            group = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo actualizar el grupo.")
        else:
            messages.success(request, f"Grupo {group.nombre} actualizado.")
            url = reverse("cashops:rubro_group_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar grupo: {group.nombre}",
            "subtitle": "Podes renombrar, reordenar o desactivar el grupo.",
            "form": form,
            "submit_label": "Guardar cambios",
            "back_url": reverse("cashops:rubro_group_list"),
            "form_action": reverse("cashops:rubro_group_update", args=[group.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["POST"])
def rubro_group_toggle(request, group_id: int):
    _require_config_write(request)
    group = get_object_or_404(GrupoRubro, pk=group_id)
    group.activo = not group.activo
    group.save(update_fields=["activo", "actualizado_en"])
    if group.activo:
        detalle = "vuelve a agrupar sus rubros"
    else:
        detalle = "sus rubros vuelven a mostrarse sueltos"
    messages.success(
        request,
        f"Grupo {group.nombre} {'activado' if group.activo else 'desactivado'}: {detalle}.",
    )
    url = reverse("cashops:rubro_group_list")
    return _hx_redirect(url) if _is_htmx(request) else redirect(url)


@login_required
@require_http_methods(["GET", "POST"])
def operational_category_create(request):
    _require_config_write(request)
    form = RubroOperativoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            category = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo guardar el rubro.")
        else:
            messages.success(request, f"Rubro {category.nombre} guardado.")
            url = reverse("cashops:operational_category_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nuevo rubro operativo",
            "subtitle": "Clasificacion principal para gastos operativos.",
            "form": form,
            "submit_label": "Guardar rubro",
            "back_url": reverse("cashops:operational_category_list"),
            "form_action": reverse("cashops:operational_category_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def operational_category_update(request, category_id: int):
    _require_config_write(request)
    category = get_object_or_404(RubroOperativo, pk=category_id)
    if category.es_sistema:
        raise PermissionDenied("El rubro de sistema no se puede editar desde esta pantalla.")
    form = RubroOperativoForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        try:
            category = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo actualizar el rubro.")
        else:
            resync_operational_control_for_rubro(category)
            messages.success(request, f"Rubro {category.nombre} actualizado.")
            url = reverse("cashops:operational_category_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar rubro: {category.nombre}",
            "subtitle": "Podes renombrar o desactivar el rubro.",
            "form": form,
            "submit_label": "Guardar cambios",
            "back_url": reverse("cashops:operational_category_list"),
            "form_action": reverse("cashops:operational_category_update", args=[category.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["POST"])
def operational_category_toggle(request, category_id: int):
    _require_config_write(request)
    category = get_object_or_404(RubroOperativo, pk=category_id)
    if category.es_sistema:
        raise PermissionDenied("El rubro de sistema no se puede activar ni desactivar manualmente.")
    category.activo = not category.activo
    category.save(update_fields=["activo", "actualizado_en"])
    resync_operational_control_for_rubro(category)
    messages.success(
        request,
        f"Rubro {category.nombre} {'activado' if category.activo else 'desactivado'}.",
    )
    url = reverse("cashops:operational_category_list")
    return _hx_redirect(url) if _is_htmx(request) else redirect(url)


@login_required
def operational_limit_list(request):
    _require_config_read(request)
    empresa_ids = _get_empresa_ids(request)
    limits = LimiteRubroOperativo.objects.select_related("rubro", "sucursal").order_by(
        "rubro__nombre",
        "sucursal__nombre",
        "id",
    )
    if empresa_ids is not None:
        limits = limits.filter(
            Q(sucursal__empresa_id__in=empresa_ids) | Q(sucursal__isnull=True)
        )
    return render(
        request,
        "cashops/operational_limit_list.html",
        {
            "limits": limits,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def operational_limit_create(request):
    _require_config_write(request)
    form = LimiteRubroOperativoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            limit = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo guardar el limite.")
        else:
            resync_operational_control_for_rubro(limit.rubro)
            messages.success(request, f"Limite guardado para {limit.rubro.nombre}.")
            url = reverse("cashops:operational_limit_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nuevo limite por rubro",
            "subtitle": "Configura un porcentaje global o por sucursal.",
            "form": form,
            "submit_label": "Guardar limite",
            "back_url": reverse("cashops:operational_limit_list"),
            "form_action": reverse("cashops:operational_limit_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def operational_limit_update(request, limit_id: int):
    _require_config_write(request)
    limit = get_object_or_404(LimiteRubroOperativo.objects.select_related("rubro", "sucursal"), pk=limit_id)
    previous_rubro = limit.rubro
    form = LimiteRubroOperativoForm(request.POST or None, instance=limit)
    if request.method == "POST" and form.is_valid():
        try:
            limit = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo actualizar el limite.")
        else:
            resync_operational_control_for_rubro(previous_rubro)
            if previous_rubro.pk != limit.rubro_id:
                resync_operational_control_for_rubro(limit.rubro)
            messages.success(request, f"Limite actualizado para {limit.rubro.nombre}.")
            url = reverse("cashops:operational_limit_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar limite: {limit.rubro.nombre}",
            "subtitle": "Ajusta el porcentaje maximo global o por sucursal.",
            "form": form,
            "submit_label": "Guardar cambios",
            "back_url": reverse("cashops:operational_limit_list"),
            "form_action": reverse("cashops:operational_limit_update", args=[limit.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def sucursal_create(request):
    _require_config_write(request)
    form = SucursalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        sucursal = form.save()
        messages.success(request, f"Sucursal {sucursal.nombre} creada.")
        url = reverse("cashops:sucursal_list")
        return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nueva sucursal",
            "subtitle": "Alta operativa con codigo, nombre y razon social.",
            "form": form,
            "submit_label": "Guardar sucursal",
            "back_url": reverse("cashops:sucursal_list"),
            "form_action": reverse("cashops:sucursal_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
def sucursal_list(request):
    _require_config_read(request)
    empresa_ids = _get_empresa_ids(request)
    q = (request.GET.get("q") or "").strip()
    items = Sucursal.objects.all().order_by("nombre")
    if empresa_ids is not None:
        items = items.filter(empresa_id__in=empresa_ids)
    if q:
        items = items.filter(
            Q(nombre__icontains=q) | Q(codigo__icontains=q) | Q(razon_social__icontains=q)
        )
    return render(
        request,
        "cashops/sucursal_list.html",
        {
            "title": "Sucursales",
            "create_url": reverse("cashops:sucursal_create"),
            "items": items,
            "query": q,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def sucursal_update(request, sucursal_id: int):
    _require_config_write(request)
    sucursal = get_object_or_404(Sucursal, pk=sucursal_id)
    form = SucursalForm(request.POST or None, instance=sucursal)
    if request.method == "POST" and form.is_valid():
        sucursal = form.save()
        messages.success(request, f"Sucursal {sucursal.nombre} actualizada.")
        url = reverse("cashops:sucursal_list")
        return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar sucursal: {sucursal.nombre}",
            "subtitle": "Ajusta codigo, nombre, razon social y estado.",
            "form": form,
            "submit_label": "Guardar cambios",
            "back_url": reverse("cashops:sucursal_list"),
            "form_action": reverse("cashops:sucursal_update", args=[sucursal.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["POST"])
def sucursal_toggle(request, sucursal_id: int):
    _require_config_write(request)
    sucursal = get_object_or_404(Sucursal, pk=sucursal_id)
    sucursal.activa = not sucursal.activa
    sucursal.save(update_fields=["activa", "actualizada_en"])
    messages.success(
        request,
        f"Sucursal {sucursal.nombre} {'activada' if sucursal.activa else 'desactivada'}.",
    )
    url = reverse("cashops:sucursal_list")
    return _hx_redirect(url) if _is_htmx(request) else redirect(url)


@login_required
@require_http_methods(["GET", "POST"])
def turno_create(request):
    _require_config_write(request)
    form = TurnoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        turno = form.save(commit=False)
        if request.user.is_authenticated:
            turno.creado_por = request.user
        turno.save()
        messages.success(request, f"{turno.get_tipo_display()} configurado para {turno.empresa}.")
        url = reverse("cashops:turno_list")
        return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nuevo turno",
            "subtitle": "Configura Turno Mañana o Turno Tarde para la empresa. Aplica a todas sus sucursales.",
            "form": form,
            "submit_label": "Guardar turno",
            "back_url": reverse("cashops:turno_list"),
            "form_action": reverse("cashops:turno_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
def turno_list(request):
    _require_config_read(request)
    empresa_ids = _get_empresa_ids(request)
    turnos = Turno.objects.select_related("empresa").all()
    if empresa_ids is not None:
        turnos = turnos.filter(empresa_id__in=empresa_ids)
    return render(
        request,
        "cashops/list_page.html",
        {
            "title": "Turnos",
            "create_url": reverse("cashops:turno_create"),
            "items": turnos,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def open_box_view(request):
    _require_cashops_write(request)
    empresa_ids = _get_empresa_ids(request)
    form = CajaAperturaForm(request.POST or None, actor=request.user, empresa_ids=empresa_ids)
    if request.method == "POST" and form.is_valid():
        try:
            box = open_box(
                user=form.cleaned_data["usuario"],
                turno=form.cleaned_data["turno"],
                sucursal=form.cleaned_data["sucursal"],
                fecha_operativa=form.cleaned_data["fecha_operativa"],
                monto_inicial=form.cleaned_data["efectivo_inicial"],
                actor=request.user,
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo abrir la caja.")
        else:
            turno = form.cleaned_data["turno"]
            sucursal = form.cleaned_data["sucursal"]
            fecha = form.cleaned_data["fecha_operativa"]
            messages.success(request, f"Caja abierta — {turno.get_tipo_display()} {fecha:%d/%m/%Y} en {sucursal.nombre}.")
            url = f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}"
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Abrir caja",
            "subtitle": "Selecciona el turno, sucursal y fecha para la apertura.",
            "form": form,
            "submit_label": "Abrir caja",
            "back_url": reverse("cashops:dashboard"),
            "form_action": reverse("cashops:box_open"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def register_expense_view(request, box_id: int):
    _require_cashops_write(request)
    box = _get_box_for_request(request, box_id)
    form = GastoRapidoForm(request.POST or None, sucursal=box.sucursal)
    if request.method == "POST" and form.is_valid():
        try:
            register_expense(
                caja=box,
                monto=form.cleaned_data["monto"],
                rubro_operativo=form.cleaned_data["rubro_operativo"],
                categoria=form.cleaned_data["rubro_operativo"].nombre,
                observacion=form.cleaned_data["observacion"],
                sucursal_destino=form.cleaned_data.get("sucursal_destino"),
                creado_por=request.user,
                actor=request.user,
                token_alta=form.creation_token(),
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo registrar el egreso por rubro.")
        else:
            messages.success(request, "Egreso por rubro registrado.")
            url = f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}"
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Egreso por rubro",
            "subtitle": f"Caja activa: {box.id}. Registro operativo con rubro obligatorio.",
            "form": form,
            "submit_label": "Guardar egreso",
            "back_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
            "form_action": reverse("cashops:box_expense", args=[box.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def register_box_expense_debt_view(request, box_id: int):
    _require_cashops_write(request)
    box = _get_box_for_request(request, box_id)
    puede_caja_cerrada = can_load_debt_on_closed_box(request.user)
    # El local de la caja siempre es una opcion: si el cajero abrio caja en
    # otro de sus locales (no la base), la deuda tiene que poder ir ahi.
    sucursales_deuda = Sucursal.objects.filter(
        Q(pk__in=request.user.sucursales_para_deuda().values("pk")) | Q(pk=box.sucursal_id),
        activa=True,
        empresa_id=box.sucursal.empresa_id,
    ).order_by("nombre")
    form = GastoComoDeudaForm(
        request.POST or None,
        initial={"fecha_factura": box.fecha_operativa, "sucursal": box.sucursal_id},
        sucursales=sucursales_deuda,
    )
    aviso_duplicado = ""
    if request.method == "POST" and form.is_valid():
        from treasury.services import deudas_posiblemente_duplicadas

        # La deuda se imputa a la sucursal elegida o, si no hay selector, a la
        # de la caja. El aviso tiene que mirar esa, no el campo del formulario.
        sucursal_destino = form.cleaned_data.get("sucursal") or box.sucursal
        posibles = list(
            deudas_posiblemente_duplicadas(
                proveedor=form.cleaned_data["proveedor"],
                sucursal=sucursal_destino,
                fecha_emision=form.cleaned_data["fecha_factura"],
                importe=form.cleaned_data["monto"],
                referencia_comprobante=form.cleaned_data.get("referencia_comprobante", ""),
            )
        )
        if posibles and not form.cleaned_data.get("confirmar_duplicado"):
            aviso_duplicado = _texto_aviso_duplicado(posibles)
            # Se vuelve a ligar el formulario con el flag puesto: el proximo
            # envio es el "guardar de todos modos" y entra sin volver a avisar.
            # Se conserva el mismo token_alta, asi que el doble click sigue
            # cubierto.
            datos = request.POST.copy()
            datos["confirmar_duplicado"] = "1"
            form = GastoComoDeudaForm(datos, sucursales=sucursales_deuda)
            form.is_valid()
        else:
            try:
                deuda = register_box_expense_debt(
                    caja=box,
                    proveedor=form.cleaned_data["proveedor"],
                    rubro=form.cleaned_data["rubro"],
                    monto=form.cleaned_data["monto"],
                    concepto=form.cleaned_data["concepto"],
                    fecha_factura=form.cleaned_data["fecha_factura"],
                    sucursal=form.cleaned_data.get("sucursal"),
                    referencia_comprobante=form.cleaned_data["referencia_comprobante"],
                    observacion=form.cleaned_data["observacion"],
                    permitir_caja_cerrada=puede_caja_cerrada,
                    actor=request.user,
                    token_alta=form.creation_token(),
                )
            except (ValidationError, IntegrityError) as error:
                _handle_operation_error(form, error, "No se pudo registrar el gasto como deuda.")
            else:
                if deuda.estado == deuda.Estado.PAGADA and deuda.proveedor.es_interno:
                    # US-3.20: la deuda de la panaderia propia nace saldada.
                    messages.success(
                        request,
                        "Gasto registrado como deuda de proveedor interno: se da por pagada sin mover "
                        "fondos. No salió efectivo de la caja.",
                    )
                else:
                    messages.success(
                        request,
                        "Gasto registrado como deuda pendiente. No salió efectivo de la caja; tesorería lo paga después.",
                    )
                url = f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}"
                return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    if box.estado != Caja.Estado.ABIERTA:
        subtitle = (
            f"Caja #{box.id} cerrada. La deuda se carga con su fecha de factura; "
            "no reabre la caja ni toca su efectivo."
        )
    else:
        subtitle = f"Caja activa: {box.id}. El gasto queda como deuda pendiente y no descuenta efectivo de la caja."

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Gasto como deuda",
            "subtitle": subtitle,
            "form": form,
            "aviso": aviso_duplicado,
            "submit_label": (
                "Guardar de todos modos" if aviso_duplicado else "Registrar gasto como deuda"
            ),
            "back_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
            "form_action": reverse("cashops:box_expense_debt", args=[box.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def register_sale_view(request, box_id: int):
    _require_cashops_write(request)
    box = _get_box_for_request(request, box_id)
    form = VentaGeneralForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            register_general_sale(
                caja=box,
                monto=form.cleaned_data["monto"],
                tipo_venta=form.cleaned_data["tipo_venta"],
                rubro=form.cleaned_data["rubro"],
                observacion=form.cleaned_data["observacion"],
                actor=request.user,
                token_alta=form.creation_token(),
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo registrar la venta.")
        else:
            messages.success(request, "Ingreso operativo registrado con exito.")
            url = f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}"
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Registrar ingreso operativo",
            "subtitle": "Cobros y ventas operativas con rubro explicito.",
            "form": form,
            "submit_label": "Registrar ingreso",
            "back_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
            "form_action": reverse("cashops:register_sale", args=[box.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def register_cash_income_view(request, box_id: int):
    _require_cashops_write(request)
    # Solo administracion: este ingreso entra sin rubro. El cajero carga el
    # efectivo por "Registrar venta" (medio Efectivo), que exige rubro.
    _require_cash_income(request)
    box = _get_box_for_request(request, box_id)
    form = IngresoEfectivoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            register_cash_income(
                caja=box,
                monto=form.cleaned_data["monto"],
                categoria=form.cleaned_data["categoria"],
                observacion=form.cleaned_data["observacion"],
                creado_por=request.user,
                actor=request.user,
                token_alta=form.creation_token(),
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo registrar el ingreso en efectivo.")
        else:
            messages.success(request, "Ingreso en efectivo registrado.")
            url = f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}"
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Ingreso en efectivo",
            "subtitle": f"Caja activa: {box.id}",
            "form": form,
            "submit_label": "Guardar ingreso",
            "back_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
            "form_action": reverse("cashops:box_income", args=[box.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def transfer_between_boxes_view(request):
    _require_cashops_write(request)
    form = TransferenciaEntreCajasForm(request.POST or None)
    open_boxes = _owned_open_boxes(request)
    form.fields["caja_origen"].queryset = _owned_open_boxes(request)
    form.fields["caja_destino"].queryset = open_boxes
    if request.method == "POST" and form.is_valid():
        try:
            transfer_between_boxes(
                caja_origen=form.cleaned_data["caja_origen"],
                caja_destino=form.cleaned_data["caja_destino"],
                monto=form.cleaned_data["monto"],
                observacion=form.cleaned_data["observacion"],
                creado_por=request.user,
                actor=request.user,
                token_alta=form.creation_token(),
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo registrar el traspaso entre cajas.")
        else:
            messages.success(request, "Traspaso entre cajas registrado.")
            url = reverse("cashops:dashboard")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Arrastre entre cajas",
            "subtitle": "Unificacion o traspaso auditable dentro de la misma sucursal, incluso entre turnos o dias.",
            "form": form,
            "submit_label": "Guardar arrastre",
            "back_url": reverse("cashops:dashboard"),
            "form_action": reverse("cashops:transfer_boxes"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def transfer_between_branches_view(request):
    raise Http404(BRANCH_TRANSFER_DISABLED_REASON)
    _require_cashops_admin(request)
    form = TransferenciaEntreSucursalesForm(request.POST or None)
    form.fields["sucursal_origen"].queryset = Sucursal.objects.filter(activa=True)
    form.fields["sucursal_destino"].queryset = Sucursal.objects.filter(activa=True)
    open_boxes = Caja.objects.select_related("turno", "sucursal", "usuario").filter(estado=Caja.Estado.ABIERTA)
    form.fields["caja_origen"].queryset = _owned_open_boxes(request)
    form.fields["caja_destino"].queryset = open_boxes
    if request.method == "POST" and form.is_valid():
        try:
            transfer_between_branches(
                sucursal_origen=form.cleaned_data["sucursal_origen"],
                sucursal_destino=form.cleaned_data["sucursal_destino"],
                clase=form.cleaned_data["clase"],
                monto=form.cleaned_data["monto"],
                observacion=form.cleaned_data["observacion"],
                caja_origen=form.cleaned_data["caja_origen"],
                caja_destino=form.cleaned_data["caja_destino"],
                creado_por=request.user,
                actor=request.user,
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo registrar la transferencia entre sucursales.")
        else:
            messages.success(request, "Transferencia entre sucursales registrada.")
            url = reverse("cashops:dashboard")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Transferencia entre sucursales",
            "subtitle": "Envio de dinero o mercaderia con trazabilidad.",
            "form": form,
            "submit_label": "Guardar transferencia",
            "back_url": reverse("cashops:dashboard"),
            "form_action": reverse("cashops:transfer_branches"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
def close_box_preview(request, box_id: int):
    _require_cashops_write(request)
    box = _get_box_for_request(request, box_id)
    context = _build_close_preview_context(box, request.GET.get("saldo_fisico"))
    return render(request, "cashops/partials/close_preview.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def close_box_view(request, box_id: int):
    _require_cashops_write(request)
    box = _get_box_for_request(request, box_id)
    form = CierreCajaForm(request.POST or None, caja=box)
    form.fields["saldo_fisico"].widget.attrs.update(
        {
            "hx-get": reverse("cashops:box_close_preview", args=[box.pk]),
            "hx-target": "#close-preview",
            "hx-trigger": "input changed delay:250ms, blur",
            "hx-include": "closest form",
        }
    )
    if request.method == "POST" and form.is_valid():
        try:
            cierre = close_box(
                caja=box,
                saldo_fisico=form.cleaned_data["saldo_fisico"],
                justificacion=form.cleaned_data["justificacion"],
                cerrado_por=request.user,
                actor=request.user,
            )
        except (ValidationError, IntegrityError) as error:
            _handle_operation_error(form, error, "No se pudo cerrar la caja.")
        else:
            if cierre.estado == CierreCaja.Estado.JUSTIFICADO:
                messages.warning(request, "Caja cerrada con diferencia grave y alerta registrada.")
            else:
                messages.success(request, "Caja cerrada.")
            url = reverse("cashops:dashboard")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    context = {
        "title": "Cerrar caja",
        "subtitle": f"Caja activa: {box.id}",
        "form": form,
        "submit_label": "Cerrar caja",
        "back_url": f"{reverse('cashops:dashboard')}?scope=box&box={box.pk}",
        "form_action": reverse("cashops:box_close", args=[box.pk]),
        "preview_url": reverse("cashops:box_close_preview", args=[box.pk]),
        "preview": _build_close_preview_context(box, request.POST.get("saldo_fisico")),
    }
    return render(
        request,
        "cashops/close_box.html",
        context,
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )

@login_required
@require_http_methods(["POST"])
def resolve_alert(request, alert_id: int):
    """Cierra una alerta a mano. Solo POST: es una escritura y no puede dispararse
    con un simple link.

    Sirve sobre todo para las alertas de DIFERENCIA GRAVE, que nacen de un cierre
    concreto y no se auto-resuelven nunca (a diferencia de RUBRO EXCEDIDO, que se
    resuelve y se reabre sola segun el consumo del periodo). Sin esto quedaban en el
    panel para siempre.
    """
    _require_config_write(request)
    alert = get_object_or_404(AlertaOperativa, pk=alert_id)
    alert.resuelta = True
    alert.save(update_fields=['resuelta'])
    messages.success(request, 'Alerta marcada como resuelta.')

    url = request.META.get('HTTP_REFERER') or reverse('cashops:dashboard')
    return _hx_redirect(url) if _is_htmx(request) else redirect(url)


# --- EP-12: Empresas ---

@login_required
def empresa_list(request):
    _require_config_read(request)
    empresas = Empresa.objects.all()
    items = []
    for e in empresas:
        num_suc = e.sucursales.count()
        items.append({
            "title": e.nombre,
            "subtitle": e.identificador_fiscal or "Sin identificador fiscal",
            "badge": "Activa" if e.activa else "Inactiva",
            "badge_class": "badge-success" if e.activa else "badge-muted",
            "meta": f"{num_suc} sucursal{'es' if num_suc != 1 else ''}",
            "href": reverse("cashops:empresa_update", args=[e.pk]),
        })
    return render(request, "cashops/list_page.html", {
        "title": "Empresas",
        "subtitle": "Razon social o unidad de negocio que agrupa sucursales.",
        "create_url": reverse("cashops:empresa_create"),
        "items": items,
        "show_danger_zone": settings.ENABLE_DANGER_RESET,
        "reset_url": reverse("cashops:reset_operational_data") if settings.ENABLE_DANGER_RESET else "",
    })


@login_required
@require_http_methods(["GET", "POST"])
def empresa_create(request):
    _require_config_write(request)
    form = EmpresaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        empresa = form.save()
        messages.success(request, f"Empresa {empresa.nombre} creada.")
        return redirect(reverse("cashops:empresa_list"))
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nueva empresa",
            "subtitle": "Alta de razon social o unidad de negocio.",
            "form": form,
            "submit_label": "Guardar empresa",
            "back_url": reverse("cashops:empresa_list"),
            "form_action": reverse("cashops:empresa_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def empresa_update(request, empresa_id: int):
    _require_config_write(request)
    empresa = get_object_or_404(Empresa, pk=empresa_id)
    form = EmpresaForm(request.POST or None, instance=empresa)
    if request.method == "POST" and form.is_valid():
        empresa = form.save()
        messages.success(request, f"Empresa {empresa.nombre} actualizada.")
        return redirect(reverse("cashops:empresa_list"))
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar empresa: {empresa.nombre}",
            "subtitle": "Ajusta nombre, identificador y estado.",
            "form": form,
            "submit_label": "Guardar cambios",
            "back_url": reverse("cashops:empresa_list"),
            "form_action": reverse("cashops:empresa_update", args=[empresa.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["POST"])
def empresa_toggle(request, empresa_id: int):
    _require_config_write(request)
    empresa = get_object_or_404(Empresa, pk=empresa_id)
    empresa.activa = not empresa.activa
    empresa.save(update_fields=["activa", "actualizada_en"])
    messages.success(
        request,
        f"Empresa {empresa.nombre} {'activada' if empresa.activa else 'desactivada'}.",
    )
    return redirect(reverse("cashops:empresa_list"))


@login_required
@require_http_methods(["POST"])
def set_empresa_activa(request):
    """Mantiene compatibilidad hacia atrás — redirige a set_empresas_activas."""
    empresa_id = request.POST.get("empresa_id")
    permitidas_ids = set(request.user.empresas_permitidas.values_list("pk", flat=True))
    if not permitidas_ids:
        request.session["empresa_ids"] = []
        request.session.pop("empresa_activa_id", None)
        next_url = request.POST.get("next") or reverse("cashops:dashboard")
        return redirect(next_url)
    if empresa_id:
        try:
            eid = int(empresa_id)
            if eid not in permitidas_ids:
                pass
            else:
                Empresa.objects.get(pk=eid, activa=True)
                request.session["empresa_ids"] = [eid]
                request.session.pop("empresa_activa_id", None)
        except (Empresa.DoesNotExist, TypeError, ValueError):
            pass
    next_url = request.POST.get("next") or reverse("cashops:dashboard")
    return redirect(next_url)


@login_required
@require_http_methods(["POST"])
def set_empresas_activas(request):
    """Guarda en sesión la lista de empresas seleccionadas (multi-empresa)."""
    user = request.user
    permitidas_ids = set(user.empresas_permitidas.values_list("pk", flat=True))

    raw_ids = request.POST.getlist("empresa_ids")
    empresa_ids = []
    for v in raw_ids:
        try:
            eid = int(v)
            if eid not in permitidas_ids:
                continue
            if Empresa.objects.filter(pk=eid, activa=True).exists():
                empresa_ids.append(eid)
        except (TypeError, ValueError):
            pass
    request.session["empresa_ids"] = empresa_ids
    request.session.pop("empresa_activa_id", None)
    next_url = request.POST.get("next") or reverse("cashops:dashboard")
    return redirect(next_url)


# --- Canales de ingreso ---

@login_required
def canal_ingreso_list(request):
    _require_config_read(request)
    canales = CanalIngreso.objects.all()
    return render(request, "cashops/canal_ingreso_list.html", {"canales": canales})


@login_required
@require_http_methods(["GET", "POST"])
def canal_ingreso_create(request):
    _require_config_write(request)
    form = CanalIngresoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        canal = form.save(commit=False)
        canal.es_sistema = False
        canal.activo = True
        canal.codigo = canal.nombre.upper().replace(" ", "_")
        try:
            canal.full_clean()
            canal.save()
        except Exception as error:
            _handle_operation_error(form, error, "No se pudo guardar el canal.")
        else:
            messages.success(request, f"Canal {canal.nombre} creado.")
            url = reverse("cashops:canal_ingreso_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": "Nuevo canal de ingreso",
            "subtitle": "Agrega un nuevo medio de cobro para registrar ventas.",
            "form": form,
            "submit_label": "Guardar canal",
            "back_url": reverse("cashops:canal_ingreso_list"),
            "form_action": reverse("cashops:canal_ingreso_create"),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def canal_ingreso_update(request, canal_id: int):
    _require_config_write(request)
    canal = get_object_or_404(CanalIngreso, pk=canal_id)
    if canal.es_sistema:
        raise PermissionDenied("Los canales del sistema no se pueden editar desde esta pantalla.")
    form = CanalIngresoForm(request.POST or None, instance=canal)
    if request.method == "POST" and form.is_valid():
        try:
            canal = form.save()
        except IntegrityError as error:
            _handle_operation_error(form, error, "No se pudo actualizar el canal.")
        else:
            messages.success(request, f"Canal {canal.nombre} actualizado.")
            url = reverse("cashops:canal_ingreso_list")
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)

    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Editar canal: {canal.nombre}",
            "subtitle": "Podes renombrar o reordenar el canal.",
            "form": form,
            "submit_label": "Guardar cambios",
            "back_url": reverse("cashops:canal_ingreso_list"),
            "form_action": reverse("cashops:canal_ingreso_update", args=[canal.pk]),
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["POST"])
def canal_ingreso_toggle(request, canal_id: int):
    _require_config_write(request)
    canal = get_object_or_404(CanalIngreso, pk=canal_id)
    if canal.es_sistema:
        raise PermissionDenied("Los canales del sistema no se pueden activar ni desactivar manualmente.")
    canal.activo = not canal.activo
    canal.save(update_fields=["activo"])
    messages.success(
        request,
        f"Canal {canal.nombre} {'activado' if canal.activo else 'desactivado'}.",
    )
    url = reverse("cashops:canal_ingreso_list")
    return _hx_redirect(url) if _is_htmx(request) else redirect(url)


# --- Reinicio de datos operativos (solo para entornos de prueba) ---

@login_required
@require_http_methods(["GET", "POST"])
def reset_operational_data(request):
    if not settings.ENABLE_DANGER_RESET:
        raise Http404("El reinicio de datos operativos no esta habilitado en este entorno.")

    _require_config_write(request)

    if request.method == "POST":
        step = request.POST.get("step", "1")

        if step == "2":
            from django.db import transaction
            from .models import Transferencia
            from treasury.models import (
                DescuentoAcreditacion, AcreditacionTarjeta, MovimientoBancario,
                MovimientoCajaCentral, ArqueoDisponibilidades, CajaCentral,
                CompromisoEspecial, PagoTesoreria, CuentaPorPagar, LotePOS,
                CierreMensualTesoreria,
            )
            with transaction.atomic():
                # Cashops: orden respeta PROTECT FKs hacia Caja
                AlertaOperativa.objects.all().delete()
                # Correcciones auditadas protegen (PROTECT) a movimientos y
                # cajas: se borran primero o el reset explota.
                MovimientoCajaCorreccion.objects.all().delete()
                CajaCorreccion.objects.all().delete()
                MovimientoCaja.objects.all().delete()
                CierreCaja.objects.all().delete()    # cascadea Justificacion
                Transferencia.objects.all().delete()
                Caja.objects.all().delete()
                # Treasury: orden respeta PROTECT FKs en cadena
                DescuentoAcreditacion.objects.all().delete()
                AcreditacionTarjeta.objects.all().delete()
                MovimientoBancario.objects.all().delete()
                MovimientoCajaCentral.objects.all().delete()
                ArqueoDisponibilidades.objects.all().delete()
                # Las bovedas NO se borran: son dato maestro, una por empresa,
                # creadas por migracion. Si el reset las borrara, toda pantalla
                # de tesoreria empezaria a fallar por falta de boveda.
                CompromisoEspecial.objects.all().delete()
                PagoTesoreria.objects.all().delete()
                CuentaPorPagar.objects.all().delete()
                LotePOS.objects.all().delete()
                CierreMensualTesoreria.objects.all().delete()

            messages.success(request, "Todos los datos operativos fueron eliminados. El sistema quedo vacio.")
            return redirect(reverse("cashops:empresa_list"))

        # step == "1" → mostrar segunda confirmacion
        return render(request, "cashops/reset_confirm.html", {"step": 2})

    return render(request, "cashops/reset_confirm.html", {"step": 1})


def _validation_queue_url(request):
    """URL de vuelta a la cola de validación conservando el filtro de sucursal, si vino."""
    url = reverse("cashops:box_validation_queue")
    try:
        sucursal_id = int(request.GET.get("sucursal") or "")
    except (TypeError, ValueError):
        return url
    return f"{url}?sucursal={sucursal_id}"


@login_required
def box_validation_queue(request):
    ensure_cash_validation(request.user)
    empresa_ids = _get_empresa_ids(request)
    sucursales_qs = Sucursal.objects.filter(activa=True, empresa_id__in=empresa_ids).order_by("nombre")
    selected_sucursal = None
    sucursal_id = request.GET.get("sucursal")
    if sucursal_id:
        try:
            selected_sucursal = sucursales_qs.get(pk=int(sucursal_id))
        except (Sucursal.DoesNotExist, TypeError, ValueError):
            selected_sucursal = None
    boxes = (
        Caja.objects.select_related("sucursal", "turno", "usuario", "cierre")
        .filter(
            estado=Caja.Estado.CERRADA,
            validacion_estado__in=Caja.VALIDACION_BLOQUEA_TOTALES,
            sucursal__empresa_id__in=empresa_ids,
        )
        # Las rechazadas van al final: son las que ya se miraron y esperan al
        # cajero, y si quedaban arriba por fecha habia que bajar para validar.
        .order_by(
            Case(
                When(validacion_estado=Caja.ValidacionEstado.RECHAZADA, then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            ),
            "fecha_operativa",
            "id",
        )
    )
    if selected_sucursal:
        boxes = boxes.filter(sucursal=selected_sucursal)
    # Las acciones llevan el filtro para volver a la misma sucursal tras validar/rechazar.
    filtro_qs = f"?sucursal={selected_sucursal.pk}" if selected_sucursal else ""
    # Corregir el declarado es del permiso de correccion, no del de validar.
    can_fix_declared = can_correct_closed_box(request.user)
    fix_next_query = urlencode({"next": _validation_queue_url(request)})
    rows = []
    for box in boxes:
        cierre = getattr(box, "cierre", None)
        last_rejection = None
        if box.validacion_estado == Caja.ValidacionEstado.RECHAZADA:
            last_rejection = box.validaciones.filter(accion=CajaValidacion.Accion.RECHAZO).first()
        rows.append(
            {
                "box": box,
                "cierre": cierre,
                "is_rejected": box.validacion_estado == Caja.ValidacionEstado.RECHAZADA,
                "last_rejection": last_rejection,
                "detail_url": reverse("cashops:box_detail", args=[box.pk]),
                "validate_url": reverse("cashops:box_validate", args=[box.pk]) + filtro_qs,
                "reject_url": reverse("cashops:box_reject", args=[box.pk]) + filtro_qs,
                "fix_declared_url": f"{reverse('cashops:box_declared_cash_edit', args=[box.pk])}?{fix_next_query}",
            }
        )
    return render(
        request,
        "cashops/box_validation_queue.html",
        {
            "rows": rows,
            "sucursales": sucursales_qs,
            "selected_sucursal": selected_sucursal,
            "can_fix_declared": can_fix_declared,
        },
    )


@login_required
@require_http_methods(["POST"])
def box_validate_view(request, box_id: int):
    ensure_cash_validation(request.user)
    box = get_object_or_404(Caja.objects.select_related("sucursal"), pk=box_id)
    if box.sucursal.empresa_id not in _get_empresa_ids(request):
        raise PermissionDenied("Esta caja no pertenece a las empresas seleccionadas.")
    try:
        validate_box_cash(caja=box, actor=request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, f"Caja #{box.pk} validada. El efectivo ya contabiliza en el sistema.")
    url = _validation_queue_url(request)
    return _hx_redirect(url) if _is_htmx(request) else redirect(url)


@login_required
def box_reject_view(request, box_id: int):
    ensure_cash_validation(request.user)
    box = get_object_or_404(Caja.objects.select_related("sucursal", "turno", "usuario", "cierre"), pk=box_id)
    if box.sucursal.empresa_id not in _get_empresa_ids(request):
        raise PermissionDenied("Esta caja no pertenece a las empresas seleccionadas.")
    # Una caja que ya no esta cerrada-pendiente (por ejemplo, devuelta al
    # cajero por un rechazo anterior) no tiene nada para rechazar: mejor
    # avisar y volver a la cola que mostrar numeros de un cierre que no rige.
    if box.estado != Caja.Estado.CERRADA or box.validacion_estado not in Caja.VALIDACION_BLOQUEA_TOTALES:
        messages.error(request, f"La caja #{box.pk} ya no esta pendiente de validacion.")
        url = _validation_queue_url(request)
        return _hx_redirect(url) if _is_htmx(request) else redirect(url)
    form = CajaValidacionRechazoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            reject_box_cash(caja=box, motivo=form.cleaned_data["motivo"], actor=request.user)
        except ValidationError as exc:
            _apply_validation_error(form, exc)
        except IntegrityError:
            # Carrera perdida contra una apertura simultanea del mismo cajero:
            # mismo texto humano que el guard, nunca el error crudo.
            form.add_error(
                None,
                f"{box.usuario} ya tiene otra caja abierta para ese turno, sucursal y fecha, "
                "y el rechazo le devuelve esta caja abierta. Resolvé esa caja primero.",
            )
        else:
            messages.success(
                request,
                f"Caja #{box.pk} rechazada y devuelta abierta a {box.usuario}: "
                "va a ver tu motivo en su pantalla para corregir y volver a cerrar.",
            )
            url = _validation_queue_url(request)
            return _hx_redirect(url) if _is_htmx(request) else redirect(url)
    return render(
        request,
        "cashops/box_reject.html",
        {
            "box": box,
            "cierre": getattr(box, "cierre", None),
            "form": form,
            "back_url": _validation_queue_url(request),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def box_validation_undo_view(request, box_id: int):
    ensure_cash_validation_undo(request.user)
    box = get_object_or_404(
        Caja.objects.select_related("sucursal", "turno", "usuario", "cierre"), pk=box_id
    )
    if box.sucursal.empresa_id not in _get_empresa_ids(request):
        raise PermissionDenied("Esta caja no pertenece a las empresas seleccionadas.")
    default_back_url = reverse("cashops:box_tracking")
    back_url = _safe_next_url(request, default_back_url)
    if box.estado != Caja.Estado.CERRADA or box.validacion_estado != Caja.ValidacionEstado.VALIDADA:
        messages.error(request, f"La caja #{box.pk} no tiene una validación para revertir.")
        return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)
    form = CajaValidacionReversionForm(request.POST or None)
    form_action = f"{reverse('cashops:box_validation_undo', args=[box.pk])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            revert_box_cash_validation(caja=box, motivo=form.cleaned_data["motivo"], actor=request.user)
        except ValidationError as exc:
            _handle_operation_error(form, exc, "No se pudo revertir la validación.")
        else:
            messages.success(
                request,
                f"Caja #{box.pk}: validación revertida. La plata volvió a salir de la bóveda "
                "y la caja quedó otra vez pendiente de validación.",
            )
            return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)
    cierre = getattr(box, "cierre", None)
    monto = cierre.saldo_fisico if cierre is not None else Decimal("0.00")
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Revertir validación de caja #{box.pk}",
            "subtitle": (
                f"El efectivo validado (${monto}) vuelve a salir de la bóveda y la caja "
                "queda otra vez pendiente de validación. La validación original no se borra: "
                "queda en el historial junto con esta reversión."
            ),
            "form": form,
            "submit_label": "Revertir validación",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def box_declared_cash_edit_view(request, box_id: int):
    ensure_closed_box_correction(request.user)
    box = get_object_or_404(
        Caja.objects.select_related("sucursal", "turno", "usuario", "cierre"), pk=box_id
    )
    # Mismo aislamiento que los demas flujos de correccion: un no-admin solo
    # corrige sus propias cajas (ademas del scope de empresa).
    _get_box_for_request(request, box.pk)
    default_back_url = reverse("cashops:box_validation_queue")
    back_url = _safe_next_url(request, default_back_url)
    cierre = getattr(box, "cierre", None)
    if box.estado != Caja.Estado.CERRADA or cierre is None:
        messages.error(request, f"La caja #{box.pk} no tiene un cierre para corregir.")
        return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)
    if box.validacion_estado == Caja.ValidacionEstado.VALIDADA:
        messages.error(
            request,
            f"La caja #{box.pk} ya tiene el efectivo validado. Primero hay que revertir la validación.",
        )
        return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)
    if box.validacion_estado not in Caja.VALIDACION_BLOQUEA_TOTALES:
        messages.error(request, f"La caja #{box.pk} no está pendiente de validación.")
        return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)
    form = CierreDeclaradoForm(request.POST or None, initial={"saldo_fisico": cierre.saldo_fisico})
    form_action = f"{reverse('cashops:box_declared_cash_edit', args=[box.pk])}?{urlencode({'next': back_url})}"
    if request.method == "POST" and form.is_valid():
        try:
            update_declared_closing_cash(
                caja=box,
                saldo_fisico=form.cleaned_data["saldo_fisico"],
                justificacion=form.cleaned_data.get("justificacion", ""),
                motivo=form.cleaned_data["motivo"],
                actor=request.user,
            )
        except ValidationError as exc:
            _handle_operation_error(form, exc, "No se pudo corregir el efectivo declarado.")
        else:
            messages.success(
                request,
                f"Caja #{box.pk}: efectivo declarado corregido a ${form.cleaned_data['saldo_fisico']}. "
                "La diferencia se recalculó; no se movió plata.",
            )
            return _hx_redirect(back_url) if _is_htmx(request) else redirect(back_url)
    return _render_form(
        request,
        "cashops/form_page.html",
        "cashops/partials/form_card.html",
        {
            "title": f"Corregir efectivo declarado de caja #{box.pk}",
            "subtitle": (
                f"Declarado actual: ${cierre.saldo_fisico} · Esperado por sistema: ${cierre.saldo_esperado}. "
                "La corrección recalcula la diferencia del cierre y queda auditada; la plata se mueve recién al validar."
            ),
            "form": form,
            "submit_label": "Corregir declarado",
            "form_action": form_action,
            "back_url": back_url,
            "next_url": back_url,
            "disable_htmx": True,
        },
        status=400 if request.method == "POST" and not form.is_valid() else 200,
    )
