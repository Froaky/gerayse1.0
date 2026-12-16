from datetime import timedelta
from decimal import Decimal
from importlib import import_module
from queue import Queue
from threading import Barrier, BrokenBarrierError, Thread
from unittest import skipUnless

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import close_old_connections, connection
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from cashops.models import CanalIngreso, Empresa, MovimientoCaja, RubroOperativo, Sucursal, Turno
from cashops.services import open_box, register_card_sale, register_cash_income, register_expense, register_general_sale
from users.models import PermissionModule, Role, RolePermission

from .admin import (
    CategoriaCuentaPagarAdmin,
    CuentaBancariaAdmin,
    CuentaPorPagarAdmin,
    ObjetivoRubroEconomicoAdmin,
    PagoTesoreriaAdmin,
    ProveedorAdmin,
)
from .forms import BankAccountForm, BankMovementImputationForm, EgresoTesoreriaForm
from .models import (
    AcreditacionTarjeta,
    CategoriaCuentaPagar,
    CompromisoEspecial,
    CuentaBancaria,
    CuentaPorPagar,
    CajaCentral,
    DescuentoAcreditacion,
    MovimientoBancario,
    MovimientoCajaCentral,
    ObjetivoRubroEconomico,
    PagoTesoreria,
    Proveedor,
    SaldoInicialCuentaBancaria,
)
from .permissions import is_treasury_admin
from .services import (
    annul_payable,
    annul_payment,
    build_economic_period_snapshot,
    build_economic_rubro_detail,
    build_financial_period_snapshot,
    build_special_commitments_snapshot,
    build_supplier_history_snapshot,
    create_bank_account,
    create_bank_movement,
    create_payable_category,
    create_supplier,
    decide_special_commitment,
    link_payment_to_bank_movement,
    register_card_accreditation,
    register_cash_payment,
    register_central_cash_movement,
    register_cheque_payment,
    register_echeq_payment,
    register_egreso_tesoreria,
    register_payable,
    register_special_commitment,
    register_supplier_payment_batch,
    register_transfer_payment,
    set_initial_bank_balance,
    toggle_bank_account,
    toggle_payable_category,
    annul_bank_movement,
    complete_bank_movement_imputation,
    update_bank_account,
    update_bank_movement,
)


User = get_user_model()


class TreasuryTestCase(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.admin_role = Role.objects.create(code="ADMIN", name="Administrador")
        self.operator_role = Role.objects.create(code="ENCARGADO", name="Encargado")
        self.admin = User.objects.create_user(username="admin-treasury", password="test", role=self.admin_role)
        self.superadmin = User.objects.create_user(username="superadmin-treasury", password="test", role=self.admin_role)
        self.superadmin.is_staff = True
        self.superadmin.is_superuser = True
        self.superadmin.save(update_fields=["is_staff", "is_superuser"])
        self.operator = User.objects.create_user(username="operador-treasury", password="test", role=self.operator_role)
        self.empresa = Empresa.objects.create(nombre="Empresa Demo SA")
        self.admin.empresas_permitidas.set([self.empresa])
        self.superadmin.empresas_permitidas.set([self.empresa])
        self.operator.empresas_permitidas.set([self.empresa])
        self.rubro_servicios = RubroOperativo.objects.create(nombre="Servicios")
        self.category = create_payable_category(
            nombre="Servicios",
            rubro_operativo=self.rubro_servicios,
            actor=self.admin,
        )
        self.sucursal = Sucursal.objects.create(
            nombre="Sucursal Central",
            codigo="SC01",
            razon_social="Empresa Demo SA",
            empresa=self.empresa,
        )
        self.supplier = create_supplier(razon_social="Proveedor Uno SA", identificador_fiscal="30-12345678-9", actor=self.admin)
        self.bank_account = create_bank_account(
            nombre="Cuenta principal",
            banco="Banco Uno",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="123-456",
            cbu="2850590940090418135201",
            empresa=self.empresa,
            actor=self.admin,
        )

    def _admin_request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request

    def _discard_auto_generated_bank_movement(self, payment):
        """Descarta el debito que register_payment genera solo al registrar el pago.

        Sirve para los casos que ejercitan el camino de vincular un movimiento
        cargado A MANO: el pago ya viene con su propio debito autogenerado, asi que
        ya viene con el suyo y no admite un segundo. Se escribe directo (sin pasar
        por el servicio) porque es armado de escenario, no la operacion bajo prueba.
        """
        movement = MovimientoBancario.objects.filter(pagos=payment).first()
        if movement is None:
            return None
        payment.movimiento_bancario = None
        payment.save(skip_domain_guard=True)
        movement.origen = MovimientoBancario.Origen.MANUAL
        movement.generado_por_pago = False
        movement.estado = MovimientoBancario.Estado.ANULADO
        movement.motivo_anulacion = "Descartado en el test para vincular uno manual"
        movement.save()
        return movement


class TreasuryPermissionTests(TreasuryTestCase):
    def test_admin_role_is_treasury_admin(self):
        self.assertTrue(is_treasury_admin(self.admin))
        self.assertFalse(is_treasury_admin(self.operator))

    def test_non_admin_cannot_register_supplier(self):
        with self.assertRaises(PermissionDenied):
            create_supplier(razon_social="Proveedor Dos", actor=self.operator)


class TreasuryAdminProtectionTests(TreasuryTestCase):
    def test_treasury_admin_disables_delete_for_all_models(self):
        request = self._admin_request(self.superadmin)
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura administrativa",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("50.00"),
            actor=self.admin,
        )
        objective = ObjetivoRubroEconomico.objects.create(
            rubro_operativo=RubroOperativo.objects.create(nombre="Objetivo admin"),
            porcentaje_objetivo=Decimal("12.50"),
            vigencia_desde=timezone.localdate().replace(day=1),
            creado_por=self.admin,
        )
        admins = (
            ProveedorAdmin(Proveedor, django_admin.site),
            CategoriaCuentaPagarAdmin(CategoriaCuentaPagar, django_admin.site),
            CuentaBancariaAdmin(CuentaBancaria, django_admin.site),
            CuentaPorPagarAdmin(CuentaPorPagar, django_admin.site),
            ObjetivoRubroEconomicoAdmin(ObjetivoRubroEconomico, django_admin.site),
            PagoTesoreriaAdmin(PagoTesoreria, django_admin.site),
        )
        sample_objects = {
            ProveedorAdmin: self.supplier,
            CategoriaCuentaPagarAdmin: self.category,
            CuentaBancariaAdmin: self.bank_account,
            CuentaPorPagarAdmin: payable,
            ObjetivoRubroEconomicoAdmin: objective,
            PagoTesoreriaAdmin: payment,
        }
        for model_admin in admins:
            with self.subTest(model_admin=model_admin.__class__.__name__):
                self.assertFalse(model_admin.has_delete_permission(request))
                with self.assertRaises(PermissionDenied):
                    model_admin.delete_model(request, sample_objects[type(model_admin)])
                with self.assertRaises(PermissionDenied):
                    model_admin.delete_queryset(request, model_admin.model.objects.all())

    def test_read_only_admin_is_kept_for_payables_and_payments(self):
        request = self._admin_request(self.superadmin)
        self.assertFalse(CuentaPorPagarAdmin(CuentaPorPagar, django_admin.site).has_add_permission(request))
        self.assertFalse(PagoTesoreriaAdmin(PagoTesoreria, django_admin.site).has_change_permission(request))


class TreasuryServiceTests(TreasuryTestCase):
    def test_register_payable_sets_full_pending_balance(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura de mercaderia",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("1000.00"),
            actor=self.admin,
        )
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PENDIENTE)
        self.assertEqual(payable.saldo_pendiente, Decimal("1000.00"))

    def test_register_payable_defaults_period_reference_to_issue_month(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura periodo",
            fecha_emision=timezone.datetime(2026, 4, 18).date(),
            fecha_vencimiento=timezone.datetime(2026, 4, 30).date(),
            importe_total=Decimal("300.00"),
            actor=self.admin,
        )

        self.assertEqual(payable.periodo_referencia.isoformat(), "2026-04-01")

    def test_create_payable_category_can_link_operational_rubro(self):
        rubro = RubroOperativo.objects.create(nombre="Administracion")

        category = create_payable_category(
            nombre="Servicios administrativos",
            rubro_operativo=rubro,
            actor=self.admin,
        )

        self.assertEqual(category.rubro_operativo, rubro)
        self.assertEqual(category.rubro_label, "Administracion")

    def test_active_payable_category_requires_operational_rubro(self):
        with self.assertRaises(ValidationError) as context:
            create_payable_category(nombre="Categoria sin rubro", actor=self.admin)

        self.assertIn("rubro_operativo", context.exception.message_dict)

    def test_register_payable_rejects_unmapped_legacy_category(self):
        legacy_category = CategoriaCuentaPagar.objects.create(
            nombre="Legacy sin rubro",
            activo=True,
            creado_por=self.admin,
        )

        with self.assertRaises(ValidationError) as context:
            register_payable(
                proveedor=self.supplier,
                categoria=legacy_category,
                concepto="Factura legacy nueva",
                fecha_emision=timezone.localdate(),
                fecha_vencimiento=timezone.localdate(),
                importe_total=Decimal("100.00"),
                actor=self.admin,
            )

        self.assertIn("categoria", context.exception.message_dict)

    def test_toggle_payable_category_cannot_activate_unmapped_legacy_category(self):
        legacy_category = CategoriaCuentaPagar.objects.create(
            nombre="Legacy inactiva sin rubro",
            activo=False,
            creado_por=self.admin,
        )

        with self.assertRaises(ValidationError) as context:
            toggle_payable_category(category=legacy_category, actor=self.admin)

        legacy_category.refresh_from_db()
        self.assertFalse(legacy_category.activo)
        self.assertIn("rubro_operativo", context.exception.message_dict)

    def test_economic_target_normalizes_month_boundaries(self):
        rubro = RubroOperativo.objects.create(nombre="Objetivo mensual")
        objective = ObjetivoRubroEconomico(
            rubro_operativo=rubro,
            porcentaje_objetivo=Decimal("18.00"),
            vigencia_desde=timezone.datetime(2026, 4, 17).date(),
            vigencia_hasta=timezone.datetime(2026, 6, 28).date(),
            creado_por=self.admin,
        )

        objective.full_clean()

        self.assertEqual(objective.vigencia_desde.isoformat(), "2026-04-01")
        self.assertEqual(objective.vigencia_hasta.isoformat(), "2026-06-01")

    def test_special_tax_commitment_requires_fiscal_period_and_due_date(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="IVA abril",
            referencia_comprobante="VEP-IVA",
            fecha_emision=timezone.datetime(2026, 4, 1).date(),
            fecha_vencimiento=timezone.datetime(2026, 4, 20).date(),
            importe_total=Decimal("1000.00"),
            actor=self.admin,
        )

        with self.assertRaises(ValidationError) as context:
            register_special_commitment(
                tipo=CompromisoEspecial.Tipo.IMPUESTO,
                cuenta_por_pagar=payable,
                concepto="IVA abril",
                sustento_referencia="VEP-IVA",
                monto_estimado=Decimal("1000.00"),
                organismo="ARCA",
                actor=self.admin,
            )

        self.assertIn("periodo_fiscal", context.exception.message_dict)

    def test_plan_commitment_tracks_quota_components_and_snapshot_balance(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Plan AFIP cuota 1",
            referencia_comprobante="PLAN-1",
            fecha_emision=timezone.datetime(2026, 4, 1).date(),
            fecha_vencimiento=timezone.datetime(2026, 4, 15).date(),
            importe_total=Decimal("130.00"),
            actor=self.admin,
        )
        commitment = register_special_commitment(
            tipo=CompromisoEspecial.Tipo.PLAN_PAGO,
            cuenta_por_pagar=payable,
            concepto="Plan AFIP cuota 1",
            sustento_referencia="PLAN-1",
            monto_estimado=Decimal("130.00"),
            plan_nombre="AFIP 2026",
            numero_cuota=1,
            total_cuotas=3,
            capital=Decimal("100.00"),
            interes_financiero=Decimal("20.00"),
            interes_resarcitorio=Decimal("10.00"),
            vencimiento=timezone.datetime(2026, 4, 15).date(),
            actor=self.admin,
        )

        snapshot = build_special_commitments_snapshot(
            date_from=timezone.datetime(2026, 4, 1).date(),
            date_to=timezone.datetime(2026, 4, 30).date(),
        )
        plan_row = list(snapshot["plan_rows"])[0]

        self.assertEqual(commitment.estado, CompromisoEspecial.Estado.PENDIENTE)
        self.assertEqual(plan_row["plan_nombre"], "AFIP 2026")
        self.assertEqual(plan_row["total"], Decimal("130.00"))
        self.assertEqual(plan_row["pendiente"], Decimal("130.00"))

    def test_unapproved_advance_blocks_payment_until_authorized_and_marks_executed(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Adelanto excepcional",
            referencia_comprobante="SOL-AD-1",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("300.00"),
            actor=self.admin,
        )
        commitment = register_special_commitment(
            tipo=CompromisoEspecial.Tipo.ADELANTO,
            cuenta_por_pagar=payable,
            concepto="Adelanto excepcional",
            sustento_referencia="SOL-AD-1",
            monto_estimado=Decimal("300.00"),
            beneficiario="Empleado Uno",
            actor=self.admin,
        )

        self.assertTrue(commitment.requiere_autorizacion)
        self.assertEqual(commitment.estado, CompromisoEspecial.Estado.APROBACION_PENDIENTE)
        with self.assertRaises(ValidationError):
            register_transfer_payment(
                payable=payable,
                bank_account=self.bank_account,
                fecha_pago=timezone.localdate(),
                monto=Decimal("300.00"),
                referencia="TRF-AD-1",
                actor=self.admin,
            )

        decide_special_commitment(
            commitment=commitment,
            aprobado=True,
            comentario="Autorizado por direccion",
            actor=self.admin,
        )
        register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("300.00"),
            referencia="TRF-AD-1",
            actor=self.admin,
        )

        commitment.refresh_from_db()
        self.assertEqual(commitment.estado, CompromisoEspecial.Estado.EJECUTADO)

    def test_partial_payment_recalculates_balance(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Servicio tecnico",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("1000.00"),
            actor=self.admin,
        )
        register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("400.00"),
            actor=self.admin,
        )
        payable.refresh_from_db()
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PARCIAL)
        self.assertEqual(payable.saldo_pendiente, Decimal("600.00"))

    def test_total_payment_marks_payable_as_paid(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Alquiler",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("800.00"),
            actor=self.admin,
        )
        register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("800.00"),
            actor=self.admin,
        )
        payable.refresh_from_db()
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PAGADA)
        self.assertEqual(payable.saldo_pendiente, Decimal("0.00"))

    def test_overpayment_is_rejected(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Mantenimiento",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("300.00"),
            actor=self.admin,
        )
        with self.assertRaises(ValidationError):
            register_transfer_payment(
                payable=payable,
                bank_account=self.bank_account,
                fecha_pago=timezone.localdate(),
                monto=Decimal("301.00"),
                actor=self.admin,
            )

    def test_cheque_requires_reference(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Equipamiento",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("1500.00"),
            actor=self.admin,
        )
        with self.assertRaises(ValidationError):
            register_cheque_payment(
                payable=payable,
                bank_account=self.bank_account,
                fecha_pago=timezone.localdate(),
                monto=Decimal("200.00"),
                referencia="",
                actor=self.admin,
            )

    def test_echeq_payment_is_registered_with_bank_account(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Servicio diferido",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("1200.00"),
            actor=self.admin,
        )
        payment = register_echeq_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            fecha_diferida=timezone.localdate() + timedelta(days=3),
            monto=Decimal("200.00"),
            referencia="ECHEQ-200",
            actor=self.admin,
        )
        self.assertEqual(payment.medio_pago, PagoTesoreria.MedioPago.ECHEQ)
        self.assertEqual(payment.cuenta_bancaria, self.bank_account)

    def test_annulling_payment_restores_balance(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Servicios",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("900.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("300.00"),
            actor=self.admin,
        )
        annul_payment(payment=payment, motivo="Pago duplicado", actor=self.admin)
        payable.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(payment.estado, PagoTesoreria.Estado.ANULADO)
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PENDIENTE)
        self.assertEqual(payable.saldo_pendiente, Decimal("900.00"))

    def test_payable_exposes_overdue_visible_state(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura vencida",
            fecha_emision=timezone.localdate() - timedelta(days=5),
            fecha_vencimiento=timezone.localdate() - timedelta(days=1),
            importe_total=Decimal("250.00"),
            actor=self.admin,
        )
        self.assertTrue(payable.esta_vencida)
        self.assertEqual(payable.estado_visible, "VENCIDA")

    def test_payment_direct_save_requires_domain_service(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura directa",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )
        with self.assertRaises(ValidationError):
            PagoTesoreria.objects.create(
                cuenta_por_pagar=payable,
                cuenta_bancaria=self.bank_account,
                medio_pago=PagoTesoreria.MedioPago.TRANSFERENCIA,
                fecha_pago=timezone.localdate(),
                monto=Decimal("40.00"),
                creado_por=self.admin,
            )

    def test_bank_movement_requires_category_for_tax_debit(self):
        with self.assertRaises(ValidationError):
            create_bank_movement(
                cuenta_bancaria=self.bank_account,
                tipo=MovimientoBancario.Tipo.DEBITO,
                clase=MovimientoBancario.Clase.IMPUESTO,
                fecha=timezone.localdate(),
                monto=Decimal("45.00"),
                concepto="ARCA",
                actor=self.admin,
            )

    def test_update_manual_bank_movement_recalculates_financial_snapshot(self):
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("100.00"),
            concepto="Deposito inicial",
            referencia="DEP-100",
            actor=self.admin,
        )

        update_bank_movement(
            movement=movement,
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("65.00"),
            concepto="Correccion debito",
            referencia="COR-65",
            actor=self.admin,
        )

        movement.refresh_from_db()
        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
        )
        self.assertEqual(movement.tipo, MovimientoBancario.Tipo.DEBITO)
        self.assertEqual(movement.monto, Decimal("65.00"))
        self.assertEqual(snapshot["bank_credits"], Decimal("0.00"))
        self.assertEqual(snapshot["bank_debits"], Decimal("65.00"))
        self.assertEqual(snapshot["total_bank_balance"], Decimal("-65.00"))

    def test_annul_manual_bank_movement_keeps_audit_and_excludes_balance(self):
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("180.00"),
            concepto="Credito duplicado",
            referencia="DUP-180",
            actor=self.admin,
        )

        annul_bank_movement(movement=movement, motivo="Carga duplicada por extracto", actor=self.admin)

        movement.refresh_from_db()
        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
        )
        self.assertEqual(MovimientoBancario.objects.count(), 1)
        self.assertEqual(movement.estado, MovimientoBancario.Estado.ANULADO)
        self.assertEqual(movement.motivo_anulacion, "Carga duplicada por extracto")
        self.assertEqual(movement.anulado_por, self.admin)
        self.assertIsNotNone(movement.anulado_en)
        self.assertEqual(snapshot["bank_credits"], Decimal("0.00"))
        self.assertEqual(snapshot["total_bank_balance"], Decimal("0.00"))

    def test_link_payment_to_bank_movement_sets_financial_class_supplier_and_category(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura por transferencia",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("120.00"),
            referencia="TRF-120",
            actor=self.admin,
        )
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            categoria=self.category,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("120.00"),
            concepto="Debito banco",
            referencia="TRF-120",
            actor=self.admin,
        )

        link_payment_to_bank_movement(payment=payment, bank_movement=movement, actor=self.admin)

        movement.refresh_from_db()
        self.assertEqual(movement.origen, MovimientoBancario.Origen.PAGO_TESORERIA)
        self.assertEqual(movement.clase, MovimientoBancario.Clase.TRANSFERENCIA_TERCEROS)
        self.assertEqual(movement.proveedor, self.supplier)
        self.assertEqual(movement.categoria, self.category)

    def test_supplier_history_excludes_annulled_from_both_totals(self):
        """A5: el historial por proveedor sumaba las anuladas en el total pero no en
        el pendiente, asi que se contradecia consigo mismo."""
        from treasury.services import build_supplier_history_snapshot

        viva = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura viva",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("100.00"),
            sucursal=self.sucursal,
            actor=self.admin,
        )
        anulada = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura anulada",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("900.00"),
            sucursal=self.sucursal,
            actor=self.admin,
        )
        annul_payable(payable=anulada, motivo="Cargada por error", actor=self.admin)

        snapshot = build_supplier_history_snapshot(supplier=self.supplier)

        # Los $900 anulados no deben aparecer en ninguno de los dos totales.
        self.assertEqual(snapshot["historical_total"], Decimal("100.00"))
        self.assertEqual(snapshot["historical_pending"], Decimal("100.00"))
        self.assertEqual(viva.saldo_pendiente, Decimal("100.00"))

    def test_annulling_payment_releases_its_bank_movement(self):
        """A3: al anular el pago, su movimiento bancario quedaba colgado (apuntando
        a un pago anulado con origen PAGO_TESORERIA), combinacion que el propio
        clean() rechaza: no se podia editar, ni eliminar, ni re-vincular. Ahora
        vuelve a MANUAL conservando la imputacion y queda operable otra vez."""
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura a anular",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            sucursal=self.sucursal,
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("120.00"),
            referencia="TRF-ANULAR",
            actor=self.admin,
        )
        self._discard_auto_generated_bank_movement(payment)
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            categoria=self.category,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("120.00"),
            concepto="Debito banco a liberar",
            referencia="TRF-ANULAR",
            actor=self.admin,
        )
        link_payment_to_bank_movement(payment=payment, bank_movement=movement, actor=self.admin)

        annul_payment(payment=payment, motivo="Imputado a la factura equivocada", actor=self.admin)

        movement.refresh_from_db()
        # Queda libre y operable: sin pago, origen MANUAL, imputacion conservada.
        self.assertFalse(movement.pagos.exists())
        self.assertEqual(movement.origen, MovimientoBancario.Origen.MANUAL)
        self.assertEqual(movement.estado, MovimientoBancario.Estado.REGISTRADO)
        self.assertEqual(movement.rubro_operativo, self.rubro_servicios)
        self.assertEqual(movement.sucursal_gasto, self.sucursal)
        self.assertIn("anulado", movement.observaciones)
        # La deuda recupera su saldo.
        payable.refresh_from_db()
        self.assertEqual(payable.saldo_pendiente, Decimal("500.00"))
        # Y el movimiento ya se puede volver a operar (antes reventaba).
        annul_bank_movement(movement=movement, motivo="Ya no corresponde", actor=self.admin)
        movement.refresh_from_db()
        self.assertEqual(movement.estado, MovimientoBancario.Estado.ANULADO)

    def test_linked_bank_movement_cannot_be_edited_or_annulled_directly(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura link bloqueado",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("120.00"),
            referencia="TRF-BLOCK",
            actor=self.admin,
        )
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            categoria=self.category,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("120.00"),
            concepto="Debito vinculado",
            referencia="TRF-BLOCK",
            actor=self.admin,
        )
        link_payment_to_bank_movement(payment=payment, bank_movement=movement, actor=self.admin)

        with self.assertRaises(ValidationError):
            update_bank_movement(
                movement=movement,
                cuenta_bancaria=self.bank_account,
                tipo=MovimientoBancario.Tipo.DEBITO,
                clase=MovimientoBancario.Clase.OTRO_EGRESO,
                rubro_operativo=self.rubro_servicios,
                fecha=timezone.localdate(),
                monto=Decimal("90.00"),
                concepto="Intento directo",
                actor=self.admin,
            )
        with self.assertRaises(ValidationError):
            annul_bank_movement(movement=movement, motivo="Intento directo", actor=self.admin)

    def test_register_grouped_card_accreditation_persists_period_and_blocks_obvious_duplicate(self):
        grouped = register_card_accreditation(
            cuenta_bancaria=self.bank_account,
            fecha_acreditacion=timezone.localdate(),
            monto_neto=Decimal("170.00"),
            canal="Payway",
            referencia_externa="LIQ-170",
            modo_registro=AcreditacionTarjeta.ModoRegistro.PERIODO,
            periodo_desde=timezone.localdate() - timedelta(days=6),
            periodo_hasta=timezone.localdate(),
            descuentos=[
                {
                    "tipo": DescuentoAcreditacion.Tipo.COMISION,
                    "monto": Decimal("10.00"),
                    "descripcion": "Comision de servicio",
                }
            ],
            actor=self.admin,
        )

        self.assertEqual(grouped.modo_registro, AcreditacionTarjeta.ModoRegistro.PERIODO)
        self.assertEqual(grouped.periodo_desde, timezone.localdate() - timedelta(days=6))
        self.assertEqual(grouped.periodo_hasta, timezone.localdate())
        self.assertEqual(grouped.movimiento_bancario.clase, MovimientoBancario.Clase.ACREDITACION)

        with self.assertRaises(ValidationError):
            register_card_accreditation(
                cuenta_bancaria=self.bank_account,
                fecha_acreditacion=timezone.localdate(),
                monto_neto=Decimal("170.00"),
                canal="Payway",
                referencia_externa="LIQ-170",
                modo_registro=AcreditacionTarjeta.ModoRegistro.PERIODO,
                periodo_desde=timezone.localdate() - timedelta(days=6),
                periodo_hasta=timezone.localdate(),
                actor=self.admin,
            )

    def test_supplier_history_snapshot_aggregates_payables_and_payments(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura historial",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            actor=self.admin,
        )
        register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("200.00"),
            actor=self.admin,
        )
        snapshot = build_supplier_history_snapshot(supplier=self.supplier)
        self.assertEqual(snapshot["historical_total"], Decimal("500.00"))
        self.assertEqual(snapshot["historical_pending"], Decimal("300.00"))
        self.assertEqual(snapshot["historical_paid"], Decimal("200.00"))

    def test_initial_bank_balance_is_audited_and_does_not_create_bank_movement(self):
        reference_date = timezone.localdate().replace(day=1)

        balance = set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("1000.00"),
            motivo="Carga inicial segun extracto",
            actor=self.admin,
        )
        corrected = set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("1250.00"),
            motivo="Correccion por extracto actualizado",
            actor=self.admin,
        )

        self.assertEqual(balance.pk, corrected.pk)
        self.assertEqual(SaldoInicialCuentaBancaria.objects.count(), 1)
        self.assertEqual(MovimientoBancario.objects.count(), 0)
        self.assertEqual(corrected.importe, Decimal("1250.00"))
        self.assertEqual(corrected.importe_anterior, Decimal("1000.00"))
        self.assertEqual(corrected.motivo_correccion, "Correccion por extracto actualizado")
        self.assertEqual(corrected.actualizado_por, self.admin)

    def test_financial_period_snapshot_uses_initial_bank_balance_as_starting_point(self):
        reference_date = timezone.localdate().replace(day=1)
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("1000.00"),
            motivo="Saldo inicial banco",
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=reference_date,
            monto=Decimal("250.00"),
            concepto="Ingreso posterior",
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=reference_date,
            fecha=reference_date + timedelta(days=1),
            monto=Decimal("90.00"),
            concepto="Debito posterior",
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=reference_date - timedelta(days=1),
            monto=Decimal("500.00"),
            concepto="Movimiento anterior al saldo inicial",
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=reference_date,
            date_to=reference_date + timedelta(days=1),
        )

        self.assertEqual(snapshot["bank_credits"], Decimal("250.00"))
        self.assertEqual(snapshot["bank_debits"], Decimal("90.00"))
        self.assertEqual(snapshot["total_bank_balance"], Decimal("1160.00"))
        self.assertEqual(snapshot["bank_balances"][0]["initial_amount"], Decimal("1000.00"))
        self.assertEqual(snapshot["bank_balances"][0]["balance"], Decimal("1160.00"))

    def test_financial_period_snapshot_aggregates_cash_bank_accreditations_and_due_buckets(self):
        branch = Sucursal.objects.create(codigo="SUC-T", nombre="Sucursal Test", razon_social="Test SRL")
        empresa = Empresa.objects.create(nombre="Empresa Test Snapshot")
        branch_account = create_bank_account(
            nombre="Cuenta Sucursal Test",
            banco="Banco Test",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="999-888",
            empresa=empresa,
            sucursal=branch,
            actor=self.admin,
        )
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("100.00"),
            actor=self.admin,
        )
        rubro = RubroOperativo.objects.create(nombre="Insumos Tesoreria")
        register_cash_income(
            caja=box,
            monto=Decimal("50.00"),
            categoria="Cobro manual",
            observacion="Ingreso del dia",
            actor=self.operator,
        )
        register_expense(
            caja=box,
            monto=Decimal("20.00"),
            rubro_operativo=rubro,
            categoria="Compra",
            observacion="Egreso del dia",
            actor=self.operator,
        )
        register_card_sale(
            caja=box,
            monto=Decimal("200.00"),
            observacion="Ventas tarjeta",
            actor=self.operator,
        )
        register_central_cash_movement(
            empresa=empresa,
            tipo=MovimientoCajaCentral.Tipo.APORTE,
            monto=Decimal("400.00"),
            concepto="Aporte inicial",
            fecha=timezone.localdate(),
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=branch_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("300.00"),
            concepto="Ingreso bancario",
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=branch_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            rubro_operativo=rubro,
            sucursal_gasto=branch,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("40.00"),
            concepto="Debito bancario",
            actor=self.admin,
        )
        register_card_accreditation(
            cuenta_bancaria=branch_account,
            fecha_acreditacion=timezone.localdate(),
            monto_neto=Decimal("170.00"),
            canal="Payway",
            referencia_externa="ACC-1",
            descuentos=[
                {"tipo": "COMISION", "monto": Decimal("20.00"), "descripcion": "Comision"},
                {"tipo": "IIBB", "monto": Decimal("10.00"), "descripcion": "IIBB"},
            ],
            actor=self.admin,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura vencida",
            fecha_emision=timezone.localdate() - timedelta(days=3),
            fecha_vencimiento=timezone.localdate() - timedelta(days=1),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura hoy",
            fecha_emision=timezone.localdate() - timedelta(days=1),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("80.00"),
            actor=self.admin,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura proxima",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate() + timedelta(days=3),
            importe_total=Decimal("60.00"),
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
        )
        branch_snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
            sucursal=branch,
        )

        self.assertEqual(snapshot["cash_income"], Decimal("50.00"))
        self.assertEqual(snapshot["cash_expense"], Decimal("20.00"))
        self.assertEqual(snapshot["cash_net"], Decimal("30.00"))
        self.assertEqual(snapshot["bank_credits"], Decimal("470.00"))
        self.assertEqual(snapshot["bank_debits"], Decimal("40.00"))
        self.assertEqual(snapshot["central_cash_total"], Decimal("400.00"))
        self.assertEqual(snapshot["total_bank_balance"], Decimal("430.00"))
        self.assertEqual(snapshot["total_consolidated"], Decimal("830.00"))
        self.assertEqual(snapshot["digital_sales_total"], Decimal("200.00"))
        self.assertEqual(snapshot["accredited_net"], Decimal("170.00"))
        self.assertEqual(snapshot["accredited_gross"], Decimal("200.00"))
        self.assertEqual(snapshot["pending_accreditation_total"], Decimal("0.00"))
        self.assertEqual(snapshot["red_count"], 3)
        self.assertEqual(snapshot["yellow_count"], 0)
        self.assertEqual(snapshot["green_count"], 0)
        self.assertEqual(branch_snapshot["total_bank_balance"], Decimal("430.00"))
        self.assertEqual(branch_snapshot["pending_total"], Decimal("240.00"))

    def test_financial_period_snapshot_uses_manual_bank_accreditation_movements(self):
        empresa = Empresa.objects.create(nombre="Empresa Movimiento Manual")
        branch = Sucursal.objects.create(
            codigo="MAN-ACC",
            nombre="Sucursal Movimiento Manual",
            razon_social="Empresa Movimiento Manual",
            empresa=empresa,
        )
        branch_account = create_bank_account(
            nombre="Cuenta Manual Acreditacion",
            banco="Banco Manual",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="MAN-001",
            sucursal=branch,
            actor=self.admin,
        )
        turno = Turno.objects.create(empresa=empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_card_sale(caja=box, monto=Decimal("250.00"), actor=self.operator)
        create_bank_movement(
            cuenta_bancaria=branch_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            clase=MovimientoBancario.Clase.ACREDITACION,
            fecha=timezone.localdate(),
            monto=Decimal("180.00"),
            concepto="Acreditacion cargada desde Tesoreria",
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
            sucursal=branch,
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(snapshot["digital_sales_total"], Decimal("250.00"))
        self.assertEqual(snapshot["accredited_net"], Decimal("180.00"))
        self.assertEqual(snapshot["accredited_gross"], Decimal("180.00"))
        self.assertEqual(snapshot["pending_accreditation_total"], Decimal("70.00"))

    def test_financial_period_snapshot_includes_global_bank_account_when_company_is_selected(self):
        empresa = Empresa.objects.create(nombre="Empresa Cuenta Global")
        branch = Sucursal.objects.create(
            codigo="GLO-ACC",
            nombre="Sucursal Cuenta Global",
            razon_social="Empresa Cuenta Global",
            empresa=empresa,
        )
        global_account = create_bank_account(
            nombre="Cuenta Global Acreditacion",
            banco="Banco Global",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="GLO-001",
            empresa=empresa,
            sucursal=None,
            actor=self.admin,
        )
        turno = Turno.objects.create(empresa=empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_card_sale(caja=box, monto=Decimal("250.00"), actor=self.operator)
        create_bank_movement(
            cuenta_bancaria=global_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            clase=MovimientoBancario.Clase.ACREDITACION,
            fecha=timezone.localdate(),
            monto=Decimal("180.00"),
            concepto="Acreditacion consolidada sin sucursal",
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(snapshot["bank_credits"], Decimal("180.00"))
        self.assertEqual(snapshot["total_bank_balance"], Decimal("180.00"))
        self.assertEqual(snapshot["digital_sales_total"], Decimal("250.00"))
        self.assertEqual(snapshot["accredited_net"], Decimal("180.00"))
        self.assertEqual(snapshot["pending_accreditation_total"], Decimal("70.00"))

    def test_financial_period_snapshot_uses_grouped_accreditation_coverage_period(self):
        branch = Sucursal.objects.create(codigo="SUC-P", nombre="Sucursal Periodo", razon_social="Periodo SRL")
        empresa = Empresa.objects.create(nombre="Empresa Periodo Snapshot")
        branch_account = create_bank_account(
            nombre="Cuenta Periodo",
            banco="Banco Periodo",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="321-654",
            empresa=empresa,
            sucursal=branch,
            actor=self.admin,
        )
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_card_sale(
            caja=box,
            monto=Decimal("100.00"),
            observacion="Venta con cobertura agrupada",
            actor=self.operator,
        )
        register_card_accreditation(
            cuenta_bancaria=branch_account,
            fecha_acreditacion=timezone.localdate() + timedelta(days=2),
            monto_neto=Decimal("100.00"),
            canal="Payway",
            referencia_externa="PER-100",
            modo_registro=AcreditacionTarjeta.ModoRegistro.PERIODO,
            periodo_desde=timezone.localdate(),
            periodo_hasta=timezone.localdate(),
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
            sucursal=branch,
        )

        self.assertEqual(snapshot["digital_sales_total"], Decimal("100.00"))
        self.assertEqual(snapshot["accredited_net"], Decimal("100.00"))
        self.assertEqual(snapshot["pending_accreditation_total"], Decimal("0.00"))

    def test_financial_period_snapshot_keeps_accreditations_consolidated_for_branch_view(self):
        empresa = Empresa.objects.create(nombre="Empresa Acreditacion Consolidada")
        branch_a = Sucursal.objects.create(
            codigo="EAC-A",
            nombre="Sucursal Acreditacion A",
            razon_social="Empresa Acreditacion Consolidada",
            empresa=empresa,
        )
        branch_b = Sucursal.objects.create(
            codigo="EAC-B",
            nombre="Sucursal Acreditacion B",
            razon_social="Empresa Acreditacion Consolidada",
            empresa=empresa,
        )
        account_b = create_bank_account(
            nombre="Cuenta Acreditacion B",
            banco="Banco Acreditacion",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="ACR-002",
            sucursal=branch_b,
            actor=self.admin,
        )
        turno = Turno.objects.create(empresa=empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        box_a = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch_a,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        box_b = open_box(
            user=self.admin,
            turno=turno,
            sucursal=branch_b,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_card_sale(caja=box_a, monto=Decimal("200.00"), actor=self.operator)
        register_card_sale(caja=box_b, monto=Decimal("100.00"), actor=self.admin)
        register_card_accreditation(
            cuenta_bancaria=account_b,
            fecha_acreditacion=timezone.localdate(),
            monto_neto=Decimal("300.00"),
            canal="Payway",
            referencia_externa="ACC-CONSOLIDADA",
            actor=self.admin,
        )

        branch_snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
            sucursal=branch_a,
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(branch_snapshot["digital_sales_total"], Decimal("300.00"))
        self.assertEqual(branch_snapshot["accredited_net"], Decimal("300.00"))
        self.assertEqual(branch_snapshot["pending_accreditation_total"], Decimal("0.00"))

    def test_financial_period_snapshot_includes_central_cash_expense_imputed_to_branch(self):
        empresa = Empresa.objects.create(nombre="Empresa Egreso Central")
        branch = Sucursal.objects.create(
            codigo="EGC",
            nombre="Sucursal Egreso Central",
            razon_social="Empresa Egreso Central",
            empresa=empresa,
        )
        rubro = RubroOperativo.objects.create(nombre="Servicios Central")
        register_egreso_tesoreria(
            empresa=branch.empresa,
            fuente=EgresoTesoreriaForm.FUENTE_CAJA,
            fecha=timezone.localdate(),
            monto=Decimal("85.00"),
            concepto="Egreso central imputado",
            rubro=rubro,
            sucursal=branch,
            periodo=timezone.localdate().replace(day=1),
            actor=self.admin,
        )

        branch_snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
            sucursal=branch,
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(branch_snapshot["central_cash_expense_period"], Decimal("85.00"))
        self.assertEqual(branch_snapshot["central_cash_admin_expense_period"], Decimal("85.00"))
        self.assertEqual(branch_snapshot["central_cash_other_out_period"], Decimal("0.00"))
        self.assertEqual(branch_snapshot["central_cash_net_period"], Decimal("-85.00"))
        self.assertEqual(branch_snapshot["central_cash_total"], Decimal("-85.00"))

    def test_financial_period_snapshot_separates_central_cash_admin_expense_from_other_outflows(self):
        empresa = Empresa.objects.create(nombre="Empresa Salidas Caja Fuerte")
        branch = Sucursal.objects.create(
            codigo="SCF",
            nombre="Sucursal Salidas Caja Fuerte",
            razon_social="Salidas Caja Fuerte SRL",
            empresa=empresa,
        )
        central_cash = CajaCentral.objects.create(nombre="Boveda salidas", empresa=empresa)
        MovimientoCajaCentral.objects.create(
            caja_central=central_cash,
            fecha=timezone.datetime(2026, 6, 5).date(),
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("100.00"),
            concepto="Gasto administrativo",
            sucursal_gasto=branch,
            creado_por=self.admin,
        )
        MovimientoCajaCentral.objects.create(
            caja_central=central_cash,
            fecha=timezone.datetime(2026, 6, 6).date(),
            tipo=MovimientoCajaCentral.Tipo.DEPOSITO_BANCO,
            monto=Decimal("250.00"),
            concepto="Deposito de disponibilidad",
            creado_por=self.admin,
        )

        # El corte se mide a nivel EMPRESA porque el deposito en banco no es de
        # ninguna sucursal: es un traslado boveda->banco de la empresa.
        snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(snapshot["central_cash_expense_period"], Decimal("350.00"))
        self.assertEqual(snapshot["central_cash_admin_expense_period"], Decimal("100.00"))
        self.assertEqual(snapshot["central_cash_other_out_period"], Decimal("250.00"))

        # Filtrando por la sucursal solo aparece lo que se le imputo. El deposito
        # queda afuera a proposito: si se le cargara al local, el local mostraria
        # una salida de plata que no fue un gasto suyo.
        branch_snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=branch,
            empresa_ids=[empresa.pk],
        )
        self.assertEqual(branch_snapshot["central_cash_admin_expense_period"], Decimal("100.00"))
        self.assertEqual(branch_snapshot["central_cash_other_out_period"], Decimal("0.00"))

    def test_economic_period_snapshot_groups_sales_cash_expense_and_period_debt_by_rubro(self):
        branch = Sucursal.objects.create(codigo="SUC-E", nombre="Sucursal Economica", razon_social="Economica SRL")
        empresa = Empresa.objects.create(nombre="Empresa Economica Snapshot")
        rubro_admin = RubroOperativo.objects.create(nombre="Administracion")
        rubro_ventas = RubroOperativo.objects.create(nombre="Ventas")
        category_admin = create_payable_category(
            nombre="Servicios administrativos",
            rubro_operativo=rubro_admin,
            actor=self.admin,
        )
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 4, 20).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_cash_income(
            caja=box,
            monto=Decimal("500.00"),
            categoria="Venta mostrador",
            observacion="Ingreso sin rubro",
            actor=self.operator,
        )
        from cashops.models import MovimientoCaja

        MovimientoCaja.objects.create(
            caja=box,
            tipo=MovimientoCaja.Tipo.INGRESO_EFECTIVO,
            sentido=MovimientoCaja.Sentido.INGRESO,
            monto=Decimal("500.00"),
            impacta_saldo_caja=True,
            categoria="Venta rubro",
            rubro_operativo=rubro_ventas,
            creado_por=self.operator,
        )
        register_card_sale(
            caja=box,
            monto=Decimal("250.00"),
            observacion="Tarjeta del periodo",
            actor=self.operator,
        )
        register_expense(
            caja=box,
            monto=Decimal("80.00"),
            rubro_operativo=rubro_admin,
            categoria="Gasto administrativo",
            observacion="Caja del periodo",
            actor=self.operator,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=category_admin,
            concepto="Factura administrativa",
            fecha_emision=timezone.datetime(2026, 4, 10).date(),
            fecha_vencimiento=timezone.datetime(2026, 4, 25).date(),
            periodo_referencia=timezone.datetime(2026, 4, 1).date(),
            importe_total=Decimal("120.00"),
            actor=self.admin,
        )

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 4, 1).date(),
            date_to=timezone.datetime(2026, 4, 30).date(),
            sucursal=branch,
        )

        admin_item = next(item for item in snapshot["items"] if item["rubro_nombre"] == "Administracion")
        ventas_item = next(item for item in snapshot["items"] if item["rubro_nombre"] == "Ventas")
        self.assertEqual(snapshot["sales_total"], Decimal("750.00"))
        self.assertEqual(snapshot["cash_expense_total"], Decimal("80.00"))
        self.assertEqual(snapshot["debt_period_total"], Decimal("120.00"))
        self.assertEqual(snapshot["economic_result"], Decimal("550.00"))
        self.assertEqual(snapshot["margin_pct"], Decimal("73.33"))
        self.assertEqual(admin_item["total_expense"], Decimal("200.00"))
        self.assertEqual(admin_item["expense_ratio_over_sales"], Decimal("26.67"))
        self.assertEqual(ventas_item["sales_total"], Decimal("500.00"))

    def test_economic_period_snapshot_includes_treasury_expenses_by_branch_rubro_and_period(self):
        empresa = Empresa.objects.create(nombre="Empresa Economica Tesoreria")
        branch = Sucursal.objects.create(
            codigo="ECO-T",
            nombre="Sucursal Economica Tesoreria",
            razon_social="Empresa Economica Tesoreria",
            empresa=empresa,
        )
        rubro = RubroOperativo.objects.create(nombre="Servicios Tesoreria")
        account = create_bank_account(
            nombre="Cuenta Economica Tesoreria",
            banco="Banco Economico",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="ECO-001",
            sucursal=branch,
            actor=self.admin,
        )
        turno = Turno.objects.create(empresa=empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 5, 15).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        from cashops.models import MovimientoCaja

        MovimientoCaja.objects.create(
            caja=box,
            tipo=MovimientoCaja.Tipo.INGRESO_EFECTIVO,
            sentido=MovimientoCaja.Sentido.INGRESO,
            monto=Decimal("1000.00"),
            impacta_saldo_caja=True,
            categoria="Venta rubro tesoreria",
            rubro_operativo=rubro,
            creado_por=self.operator,
        )
        register_expense(
            caja=box,
            monto=Decimal("50.00"),
            rubro_operativo=rubro,
            categoria="Gasto caja",
            observacion="Caja del periodo",
            actor=self.operator,
        )
        register_egreso_tesoreria(
            empresa=branch.empresa,
            fuente=EgresoTesoreriaForm.FUENTE_CAJA,
            fecha=timezone.datetime(2026, 5, 16).date(),
            monto=Decimal("120.00"),
            concepto="Egreso central economico",
            rubro=rubro,
            sucursal=branch,
            periodo=timezone.datetime(2026, 5, 1).date(),
            actor=self.admin,
        )
        register_egreso_tesoreria(
            empresa=branch.empresa,
            fuente=EgresoTesoreriaForm.FUENTE_BANCO,
            cuenta_bancaria=account,
            fecha=timezone.datetime(2026, 5, 17).date(),
            monto=Decimal("80.00"),
            concepto="Egreso banco economico",
            rubro=rubro,
            sucursal=branch,
            periodo=timezone.datetime(2026, 5, 1).date(),
            actor=self.admin,
        )
        MovimientoCajaCentral.objects.create(
            caja_central=CajaCentral.objects.create(nombre="Caja incompleta"),
            fecha=timezone.datetime(2026, 5, 18).date(),
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("40.00"),
            concepto="Egreso sin imputacion completa",
            creado_por=self.admin,
        )

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=branch,
            empresa_ids=[empresa.pk],
        )

        item = next(current for current in snapshot["items"] if current["rubro_nombre"] == "Servicios Tesoreria")
        self.assertEqual(snapshot["sales_total"], Decimal("1000.00"))
        self.assertEqual(snapshot["cash_expense_total"], Decimal("50.00"))
        self.assertEqual(snapshot["treasury_expense_total"], Decimal("200.00"))
        self.assertEqual(snapshot["economic_result"], Decimal("750.00"))
        self.assertEqual(item["cash_expense_total"], Decimal("50.00"))
        self.assertEqual(item["treasury_expense_total"], Decimal("200.00"))
        self.assertEqual(item["total_expense"], Decimal("250.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_total"], Decimal("40.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_count"], 1)

    def test_economic_period_snapshot_flags_incomplete_manual_bank_debits_as_unmapped(self):
        # US-10.13: los debitos manuales historicos sin rubro/sucursal/periodo
        # (creados antes de la regla, por eso objects.create) quedan visibles
        # como gasto sin imputar en lugar de desaparecer de la lectura economica.
        period_day = timezone.datetime(2026, 7, 10).date()
        MovimientoBancario.objects.create(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            fecha=period_day,
            monto=Decimal("29390519.40"),
            concepto="Debito bancario manual sin imputacion economica",
            creado_por=self.admin,
        )

        snapshot = build_economic_period_snapshot(
            date_from=period_day.replace(day=1),
            date_to=timezone.datetime(2026, 7, 31).date(),
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )

        self.assertEqual(snapshot["treasury_expense_total"], Decimal("0.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_total"], Decimal("29390519.40"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_count"], 1)

    def test_economic_period_snapshot_keeps_legacy_complete_manual_bank_treasury_expenses(self):
        period_day = timezone.datetime(2026, 7, 11).date()
        movement = MovimientoBancario(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            origen=MovimientoBancario.Origen.MANUAL,
            fecha=period_day,
            monto=Decimal("90.00"),
            concepto="Egreso banco legacy completo",
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=period_day.replace(day=1),
            creado_por=self.admin,
        )
        movement.full_clean()
        movement.save()

        snapshot = build_economic_period_snapshot(
            date_from=period_day.replace(day=1),
            date_to=timezone.datetime(2026, 7, 31).date(),
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )

        self.assertEqual(snapshot["treasury_expense_total"], Decimal("90.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_total"], Decimal("0.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_count"], 0)

    def test_bank_treasury_expense_origin_requires_economic_imputation(self):
        period_day = timezone.datetime(2026, 7, 12).date()
        movement = MovimientoBancario(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            origen=MovimientoBancario.Origen.EGRESO_TESORERIA,
            fecha=period_day,
            monto=Decimal("10.00"),
            concepto="Egreso tesoreria incompleto",
            creado_por=self.admin,
        )

        with self.assertRaises(ValidationError) as context:
            movement.full_clean()

        self.assertIn("rubro_operativo", context.exception.message_dict)
        self.assertIn("sucursal_gasto", context.exception.message_dict)
        self.assertIn("periodo_pago", context.exception.message_dict)

    def test_register_egreso_tesoreria_requires_economic_imputation(self):
        with self.assertRaises(ValidationError) as context:
            register_egreso_tesoreria(
                empresa=self.empresa,
                fuente=EgresoTesoreriaForm.FUENTE_CAJA,
                fecha=timezone.datetime(2026, 7, 13).date(),
                monto=Decimal("10.00"),
                concepto="Egreso sin imputacion",
                actor=self.admin,
            )

        self.assertIn("rubro", context.exception.message_dict)
        self.assertIn("sucursal", context.exception.message_dict)
        self.assertIn("periodo", context.exception.message_dict)

    def test_economic_period_snapshot_excludes_panificacion_and_annulled_cash_movements(self):
        CanalIngreso.objects.update_or_create(
            codigo="PANIFICACION",
            defaults={
                "nombre": "PANIFICACION",
                "impacta_saldo_caja": False,
                "excluir_de_totales": True,
                "activo": True,
                "orden": 10,
            },
        )
        empresa = Empresa.objects.create(nombre="Empresa Ventas Economicas")
        branch = Sucursal.objects.create(
            codigo="SUC-VE",
            nombre="Sucursal Ventas Economicas",
            razon_social="Ventas Economicas SRL",
            empresa=empresa,
        )
        rubro = RubroOperativo.objects.create(nombre="Ventas mostrador")
        turno = Turno.objects.create(empresa=empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 5, 12).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_general_sale(
            caja=box,
            monto=Decimal("1000.00"),
            tipo_venta=MovimientoCaja.Tipo.INGRESO_EFECTIVO,
            rubro=rubro,
            observacion="Venta base",
            actor=self.operator,
        )
        register_general_sale(
            caja=box,
            monto=Decimal("8000.00"),
            tipo_venta="PANIFICACION",
            rubro=rubro,
            observacion="Facturacion panificacion",
            actor=self.operator,
        )
        annulled = register_general_sale(
            caja=box,
            monto=Decimal("400.00"),
            tipo_venta=MovimientoCaja.Tipo.INGRESO_EFECTIVO,
            rubro=rubro,
            observacion="Venta duplicada",
            actor=self.operator,
        )
        annulled.estado = MovimientoCaja.Estado.ANULADO
        annulled.motivo_anulacion = "Carga duplicada"
        annulled.anulado_por = self.admin
        annulled.anulado_en = timezone.now()
        annulled.save(update_fields=["estado", "motivo_anulacion", "anulado_por", "anulado_en"])

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=branch,
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(snapshot["sales_total"], Decimal("1000.00"))
        item = next(current for current in snapshot["items"] if current["rubro_nombre"] == "Ventas mostrador")
        self.assertEqual(item["sales_total"], Decimal("1000.00"))

    def test_financial_period_snapshot_excludes_annulled_cash_movements(self):
        empresa = Empresa.objects.create(nombre="Empresa Financiera Caja")
        branch = Sucursal.objects.create(
            codigo="SUC-FC",
            nombre="Sucursal Financiera Caja",
            razon_social="Financiera Caja SRL",
            empresa=empresa,
        )
        turno = Turno.objects.create(empresa=empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 5, 12).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_cash_income(
            caja=box,
            monto=Decimal("700.00"),
            categoria="Venta valida",
            actor=self.operator,
        )
        annulled = register_cash_income(
            caja=box,
            monto=Decimal("300.00"),
            categoria="Venta duplicada",
            actor=self.operator,
        )
        annulled.estado = MovimientoCaja.Estado.ANULADO
        annulled.motivo_anulacion = "Carga duplicada"
        annulled.anulado_por = self.admin
        annulled.anulado_en = timezone.now()
        annulled.save(update_fields=["estado", "motivo_anulacion", "anulado_por", "anulado_en"])

        snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=branch,
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(snapshot["cash_income"], Decimal("700.00"))
        self.assertEqual(snapshot["cash_net"], Decimal("700.00"))

    def test_financial_period_snapshot_branch_bank_debits_follow_expense_branch(self):
        empresa = Empresa.objects.create(nombre="Empresa Banco Imputado")
        terminal = Sucursal.objects.create(
            codigo="TERM-BI",
            nombre="Terminal Banco",
            razon_social="Terminal Banco SRL",
            empresa=empresa,
        )
        heladeria = Sucursal.objects.create(
            codigo="HEL-BI",
            nombre="Heladeria Banco",
            razon_social="Heladeria Banco SRL",
            empresa=empresa,
        )
        terminal_account = create_bank_account(
            nombre="Cuenta Terminal Banco",
            banco="Banco Imputado",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="BI-001",
            sucursal=terminal,
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=terminal_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=heladeria,
            periodo_pago=timezone.datetime(2026, 6, 1).date(),
            fecha=timezone.datetime(2026, 6, 7).date(),
            monto=Decimal("296503.00"),
            concepto="Bebida sin alcohol imputada a heladeria",
            actor=self.admin,
        )

        heladeria_snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=heladeria,
            empresa_ids=[empresa.pk],
        )
        terminal_snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=terminal,
            empresa_ids=[empresa.pk],
        )
        consolidated_snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(heladeria_snapshot["bank_debits"], Decimal("296503.00"))
        self.assertEqual(terminal_snapshot["bank_debits"], Decimal("0.00"))
        self.assertEqual(consolidated_snapshot["bank_debits"], Decimal("296503.00"))
        self.assertFalse(heladeria_snapshot["show_bank_credit_cards"])
        self.assertTrue(consolidated_snapshot["show_bank_credit_cards"])

    def test_economic_period_snapshot_uses_expense_branch_even_when_central_cash_paid_elsewhere(self):
        empresa = Empresa.objects.create(nombre="Empresa Caja Imputada")
        terminal = Sucursal.objects.create(
            codigo="TERM-CI",
            nombre="Terminal Caja",
            razon_social="Terminal Caja SRL",
            empresa=empresa,
        )
        heladeria = Sucursal.objects.create(
            codigo="HEL-CI",
            nombre="Heladeria Caja",
            razon_social="Heladeria Caja SRL",
            empresa=empresa,
        )
        terminal_cash = CajaCentral.objects.create(nombre="Caja EC1 Terminal", sucursal=terminal)
        MovimientoCajaCentral.objects.create(
            caja_central=terminal_cash,
            fecha=timezone.datetime(2026, 6, 7).date(),
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("296503.00"),
            concepto="Mercaderia pagada en terminal para heladeria",
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=heladeria,
            periodo_pago=timezone.datetime(2026, 6, 1).date(),
            creado_por=self.admin,
        )

        heladeria_snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=heladeria,
            empresa_ids=[empresa.pk],
        )
        terminal_snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=terminal,
            empresa_ids=[empresa.pk],
        )

        self.assertEqual(heladeria_snapshot["treasury_expense_total"], Decimal("296503.00"))
        self.assertEqual(terminal_snapshot["treasury_expense_total"], Decimal("0.00"))

    def test_economic_rubro_detail_matches_summary_total_for_selected_period_and_branch(self):
        empresa = Empresa.objects.create(nombre="Empresa Detalle Economico")
        branch = Sucursal.objects.create(
            codigo="SUC-DET",
            nombre="Sucursal Detalle",
            razon_social="Detalle SRL",
            empresa=empresa,
        )
        rubro = RubroOperativo.objects.create(nombre="Almacen")
        category = create_payable_category(
            nombre="Compras Almacen",
            rubro_operativo=rubro,
            actor=self.admin,
        )
        account = create_bank_account(
            nombre="Cuenta Detalle Economico",
            banco="Banco Detalle",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="DET-001",
            sucursal=branch,
            actor=self.admin,
        )
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 5, 12).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_expense(
            caja=box,
            monto=Decimal("45.00"),
            rubro_operativo=rubro,
            categoria="Almacen",
            observacion="Compra de insumos",
            actor=self.operator,
        )
        register_egreso_tesoreria(
            empresa=branch.empresa,
            fuente=EgresoTesoreriaForm.FUENTE_BANCO,
            cuenta_bancaria=account,
            fecha=timezone.datetime(2026, 5, 13).date(),
            monto=Decimal("25.00"),
            concepto="Egreso tesoreria detalle",
            rubro=rubro,
            sucursal=branch,
            periodo=timezone.datetime(2026, 5, 1).date(),
            actor=self.admin,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=category,
            concepto="Factura de almacen",
            referencia_comprobante="FAC-ALM-1",
            fecha_emision=timezone.datetime(2026, 5, 1).date(),
            fecha_vencimiento=timezone.datetime(2026, 5, 20).date(),
            periodo_referencia=timezone.datetime(2026, 5, 1).date(),
            importe_total=Decimal("155.00"),
            actor=self.admin,
        )

        summary = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=branch,
        )
        detail = build_economic_rubro_detail(
            rubro_id=rubro.pk,
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=branch,
        )

        summary_item = next(item for item in summary["items"] if item["rubro"] == rubro)
        self.assertEqual(detail["cash_expense_total"], Decimal("45.00"))
        self.assertEqual(detail["treasury_expense_total"], Decimal("25.00"))
        self.assertEqual(detail["debt_total"], Decimal("155.00"))
        self.assertEqual(detail["total"], summary_item["total_expense"])
        self.assertEqual(detail["total"], Decimal("225.00"))
        self.assertCountEqual(
            [item["origin"] for item in detail["items"]],
            ["Egreso de caja", "Egreso tesoreria banco", "Deuda del periodo"],
        )
        debt_item = next(item for item in detail["items"] if item["origin"] == "Deuda del periodo")
        self.assertIn("FAC-ALM-1", debt_item["reference"])

    def test_economic_period_snapshot_filters_payables_by_selected_company_context(self):
        empresa_visible = Empresa.objects.create(nombre="Empresa Visible Economica")
        empresa_oculta = Empresa.objects.create(nombre="Empresa Oculta Economica")
        branch_visible = Sucursal.objects.create(
            codigo="SUC-VIS",
            nombre="Sucursal Visible Economica",
            razon_social="Visible SRL",
            empresa=empresa_visible,
        )
        branch_hidden = Sucursal.objects.create(
            codigo="SUC-HID",
            nombre="Sucursal Oculta Economica",
            razon_social="Oculta SRL",
            empresa=empresa_oculta,
        )
        rubro = RubroOperativo.objects.create(nombre="Servicios Empresa")
        category = create_payable_category(
            nombre="Servicios Empresa",
            rubro_operativo=rubro,
            actor=self.admin,
        )
        register_payable(
            sucursal=branch_visible,
            proveedor=self.supplier,
            categoria=category,
            concepto="Deuda visible",
            fecha_emision=timezone.datetime(2026, 5, 1).date(),
            fecha_vencimiento=timezone.datetime(2026, 5, 20).date(),
            periodo_referencia=timezone.datetime(2026, 5, 1).date(),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )
        register_payable(
            sucursal=branch_hidden,
            proveedor=self.supplier,
            categoria=category,
            concepto="Deuda oculta",
            fecha_emision=timezone.datetime(2026, 5, 1).date(),
            fecha_vencimiento=timezone.datetime(2026, 5, 20).date(),
            periodo_referencia=timezone.datetime(2026, 5, 1).date(),
            importe_total=Decimal("900.00"),
            actor=self.admin,
        )

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            empresa_ids=[empresa_visible.pk],
        )

        self.assertEqual(snapshot["debt_period_total"], Decimal("100.00"))
        item = next(item for item in snapshot["items"] if item["rubro"] == rubro)
        self.assertEqual(item["debt_total"], Decimal("100.00"))

    def test_economic_period_snapshot_applies_branch_objective_over_global(self):
        branch = Sucursal.objects.create(codigo="SUC-O", nombre="Sucursal Objetivos", razon_social="Objetivos SRL")
        empresa = Empresa.objects.create(nombre="Empresa Objetivos Snapshot")
        rubro_ventas = RubroOperativo.objects.create(nombre="Ventas objetivo")
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 4, 20).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )

        from cashops.models import MovimientoCaja

        MovimientoCaja.objects.create(
            caja=box,
            tipo=MovimientoCaja.Tipo.INGRESO_EFECTIVO,
            sentido=MovimientoCaja.Sentido.INGRESO,
            monto=Decimal("500.00"),
            impacta_saldo_caja=True,
            categoria="Venta rubro objetivo",
            rubro_operativo=rubro_ventas,
            creado_por=self.operator,
        )
        register_expense(
            caja=box,
            monto=Decimal("60.00"),
            rubro_operativo=rubro_ventas,
            categoria="Costo operativo",
            observacion="Mismo rubro para comparacion",
            actor=self.operator,
        )
        ObjetivoRubroEconomico.objects.create(
            rubro_operativo=rubro_ventas,
            porcentaje_objetivo=Decimal("10.00"),
            vigencia_desde=timezone.datetime(2026, 4, 1).date(),
            creado_por=self.admin,
        )
        ObjetivoRubroEconomico.objects.create(
            rubro_operativo=rubro_ventas,
            sucursal=branch,
            porcentaje_objetivo=Decimal("15.00"),
            vigencia_desde=timezone.datetime(2026, 4, 1).date(),
            creado_por=self.admin,
        )

        branch_snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 4, 1).date(),
            date_to=timezone.datetime(2026, 4, 30).date(),
            sucursal=branch,
        )
        global_snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 4, 1).date(),
            date_to=timezone.datetime(2026, 4, 30).date(),
        )

        branch_item = next(item for item in branch_snapshot["items"] if item["rubro_nombre"] == "Ventas objetivo")
        global_item = next(item for item in global_snapshot["items"] if item["rubro_nombre"] == "Ventas objetivo")
        self.assertEqual(branch_item["objective_amount"], Decimal("75.00"))
        self.assertEqual(branch_item["deviation_amount"], Decimal("-15.00"))
        self.assertEqual(branch_snapshot["objective_total"], Decimal("75.00"))
        self.assertEqual(global_item["objective_amount"], Decimal("50.00"))
        self.assertEqual(global_snapshot["objective_total"], Decimal("50.00"))

    def test_economic_snapshot_excludes_legacy_unmapped_payables_from_consolidated_debt(self):
        legacy_category = CategoriaCuentaPagar.objects.create(
            nombre="Legacy economico sin rubro",
            activo=True,
            creado_por=self.admin,
        )
        CuentaPorPagar.objects.create(
            proveedor=self.supplier,
            categoria=legacy_category,
            concepto="Deuda legacy sin rubro",
            fecha_emision=timezone.datetime(2026, 4, 5).date(),
            fecha_vencimiento=timezone.datetime(2026, 4, 20).date(),
            periodo_referencia=timezone.datetime(2026, 4, 1).date(),
            importe_total=Decimal("250.00"),
            saldo_pendiente=Decimal("250.00"),
            creado_por=self.admin,
        )
        register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Deuda mapeada",
            fecha_emision=timezone.datetime(2026, 4, 6).date(),
            fecha_vencimiento=timezone.datetime(2026, 4, 21).date(),
            periodo_referencia=timezone.datetime(2026, 4, 1).date(),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 4, 1).date(),
            date_to=timezone.datetime(2026, 4, 30).date(),
        )

        self.assertEqual(snapshot["debt_period_total"], Decimal("100.00"))
        self.assertEqual(snapshot["debt_pending_total"], Decimal("100.00"))
        self.assertEqual(snapshot["unmapped_payables_total"], Decimal("250.00"))
        self.assertEqual(snapshot["unmapped_payables_count"], 1)
        self.assertEqual(snapshot["economic_result"], Decimal("-100.00"))


@skipUnless(connection.vendor == "postgresql", "La concurrencia con select_for_update requiere PostgreSQL.")
class TreasuryConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.admin_role = Role.objects.create(code="ADMIN", name="Administrador")
        self.admin = User.objects.create_user(username="admin-treasury-concurrency", password="test", role=self.admin_role)
        self.rubro_mercaderia = RubroOperativo.objects.create(nombre="Mercaderia")
        self.category = create_payable_category(
            nombre="Mercaderia",
            rubro_operativo=self.rubro_mercaderia,
            actor=self.admin,
        )
        self.supplier = create_supplier(razon_social="Proveedor Concurrencia SA", identificador_fiscal="30-99999999-9", actor=self.admin)
        self.empresa = Empresa.objects.create(nombre="Empresa Concurrencia SA")
        self.bank_account = create_bank_account(
            nombre="Cuenta concurrencia",
            banco="Banco Dos",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="999-123",
            cbu="2850590940090418135210",
            empresa=self.empresa,
            actor=self.admin,
        )
        self.payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Pago concurrente",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )

    def test_concurrent_payments_do_not_overpay_same_payable(self):
        barrier = Barrier(2)
        results = Queue()

        def attempt_payment():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                payment = register_transfer_payment(
                    payable=CuentaPorPagar.objects.get(pk=self.payable.pk),
                    bank_account=CuentaBancaria.objects.get(pk=self.bank_account.pk),
                    fecha_pago=timezone.localdate(),
                    monto=Decimal("60.00"),
                    actor=self.admin,
                )
                results.put(("ok", payment.pk))
            except (ValidationError, BrokenBarrierError) as exc:
                results.put(("error", exc))
            finally:
                close_old_connections()

        threads = [Thread(target=attempt_payment), Thread(target=attempt_payment)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        outcomes = [results.get_nowait() for _ in range(results.qsize())]
        success_count = sum(1 for status, _ in outcomes if status == "ok")
        error_count = sum(1 for status, _ in outcomes if status == "error")
        self.payable.refresh_from_db()
        self.assertEqual(success_count, 1)
        self.assertEqual(error_count, 1)
        self.assertEqual(self.payable.saldo_pendiente, Decimal("40.00"))


class TreasuryViewTests(TreasuryTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_initial_bank_balance_list_allows_treasury_read_permission(self):
        read_role = Role.objects.create(code="TESORERIA_READ", name="Tesoreria lectura")
        RolePermission.objects.create(
            role=read_role,
            module=PermissionModule.TREASURY,
            can_read=True,
            can_write=False,
        )
        read_user = User.objects.create_user(username="tesoreria-read", password="test", role=read_role)
        read_user.empresas_permitidas.set([self.empresa])
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=timezone.localdate().replace(day=1),
            importe=Decimal("900.00"),
            motivo="Carga inicial visible",
            actor=self.admin,
        )

        self.client.force_login(read_user)
        response = self.client.get(reverse("treasury:bank_initial_balances_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Saldos iniciales bancarios")
        self.assertContains(response, "Carga inicial visible")

    def test_initial_bank_balance_create_requires_treasury_write_permission(self):
        read_role = Role.objects.create(code="TESORERIA_SOLO_LECTURA", name="Tesoreria solo lectura")
        RolePermission.objects.create(
            role=read_role,
            module=PermissionModule.TREASURY,
            can_read=True,
            can_write=False,
        )
        read_user = User.objects.create_user(username="tesoreria-read-post", password="test", role=read_role)

        self.client.force_login(read_user)
        response = self.client.post(
            reverse("treasury:bank_initial_balances_create"),
            {
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_referencia": timezone.localdate().isoformat(),
                "importe": "700.00",
                "motivo": "Intento sin escritura",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(SaldoInicialCuentaBancaria.objects.count(), 0)

    def test_initial_bank_balance_create_persists_without_bank_movement(self):
        reference_date = timezone.localdate().replace(day=1)

        response = self.client.post(
            reverse("treasury:bank_initial_balances_create"),
            {
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_referencia": reference_date.isoformat(),
                "importe": "1500.00",
                "motivo": "Saldo inicial por extracto",
            },
        )

        self.assertRedirects(response, reverse("treasury:bank_initial_balances_list"))
        balance = SaldoInicialCuentaBancaria.objects.get(cuenta_bancaria=self.bank_account)
        self.assertEqual(balance.importe, Decimal("1500.00"))
        self.assertEqual(balance.creado_por, self.admin)
        self.assertFalse(MovimientoBancario.objects.filter(concepto__icontains="Saldo inicial").exists())

    def test_bank_account_list_links_initial_balances_and_shows_latest_starting_point(self):
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=timezone.localdate().replace(day=1),
            importe=Decimal("1200.00"),
            motivo="Saldo para listado",
            actor=self.admin,
        )

        response = self.client.get(reverse("treasury:cuentas_bancarias_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Saldos iniciales")
        self.assertContains(response, "Saldo inicial: $ 1.200,00")

    def test_supplier_list_filters_by_text_query(self):
        create_supplier(razon_social="Otro proveedor", actor=self.admin)
        response = self.client.get(reverse("treasury:proveedores_list"), {"q": "Uno"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Proveedor Uno SA")
        self.assertNotContains(response, "Otro proveedor")

    @override_settings(ENABLE_DANGER_RESET=True)
    def test_disponibilidades_report_exposes_reset_and_company_scoped_global_cash(self):
        empresa = Empresa.objects.create(nombre="Empresa Vista Disponibilidades")
        self.sucursal.empresa = empresa
        self.sucursal.save(update_fields=["empresa"])
        self.bank_account.sucursal = self.sucursal
        self.bank_account.save(update_fields=["sucursal"])
        period_day = timezone.datetime(2026, 6, 5).date()
        register_central_cash_movement(
            empresa=empresa,
            tipo=MovimientoCajaCentral.Tipo.APORTE,
            monto=Decimal("400.00"),
            concepto="Saldo junio",
            fecha=period_day,
            actor=self.admin,
        )
        register_central_cash_movement(
            empresa=empresa,
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("100.00"),
            concepto="Egreso junio",
            fecha=period_day,
            actor=self.admin,
        )
        session = self.client.session
        session["empresa_ids"] = [empresa.pk]
        session.save()

        response = self.client.get(reverse("treasury:disponibilidades"), {"year": 2026, "month": 6})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["snapshot"]["saldo_final_efectivo"], Decimal("300.00"))
        self.assertContains(response, "Reiniciar datos")
        self.assertContains(response, reverse("cashops:reset_operational_data"))

    def test_disponibilidades_sucursal_filter_respects_selected_companies(self):
        empresa_a = Empresa.objects.create(nombre="Empresa Disponibilidades A")
        empresa_b = Empresa.objects.create(nombre="Empresa Disponibilidades B")
        self.sucursal.empresa = empresa_a
        self.sucursal.save(update_fields=["empresa"])
        other_branch = Sucursal.objects.create(
            nombre="Sucursal Otra Empresa",
            codigo="SOE",
            razon_social="Empresa Disponibilidades B",
            empresa=empresa_b,
        )
        session = self.client.session
        session["empresa_ids"] = [empresa_a.pk]
        session.save()

        response = self.client.get(
            reverse("treasury:disponibilidades"),
            {"year": 2026, "month": 6, "sucursal": other_branch.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("sucursal", response.context["form"].errors)
        self.assertNotIn(other_branch, response.context["form"].fields["sucursal"].queryset)

    def test_central_cash_book_shows_admin_expense_imputation_and_period_totals(self):
        empresa = Empresa.objects.create(nombre="Empresa Libro Central")
        self.sucursal.empresa = empresa
        self.sucursal.save(update_fields=["empresa"])
        period_day = timezone.datetime(2026, 6, 7).date()
        register_central_cash_movement(
            empresa=empresa,
            tipo=MovimientoCajaCentral.Tipo.APORTE,
            monto=Decimal("500.00"),
            concepto="Aporte junio",
            fecha=period_day,
            actor=self.admin,
        )
        register_egreso_tesoreria(
            empresa=empresa,
            fuente="CAJA_CENTRAL",
            fecha=period_day,
            monto=Decimal("120.00"),
            concepto="Alquiler local",
            rubro=self.rubro_servicios,
            sucursal=self.sucursal,
            periodo=period_day.replace(day=1),
            actor=self.admin,
        )
        session = self.client.session
        session["empresa_ids"] = [empresa.pk]
        session.save()

        response = self.client.get(
            reverse("treasury:central_cash_list"),
            {"year": 2026, "month": 6, "sucursal": self.sucursal.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ingresos: $ 0,00")
        self.assertContains(response, "Egresos: $ 120,00")
        self.assertContains(response, "Alquiler local")
        self.assertContains(response, f"Sucursal: {self.sucursal.nombre}")
        self.assertContains(response, f"Rubro: {self.rubro_servicios.nombre}")
        self.assertContains(response, "Periodo: 06/2026")
        self.assertContains(response, "Usuario: admin-treasury")

    def test_central_cash_book_filters_pending_imputation_and_derives_box_income_period(self):
        empresa = Empresa.objects.create(nombre="Empresa Libro Pendientes")
        self.admin.empresas_permitidas.add(empresa)
        self.sucursal.empresa = empresa
        self.sucursal.save(update_fields=["empresa"])
        period_day = timezone.datetime(2026, 6, 9).date()
        register_central_cash_movement(
            empresa=empresa,
            tipo=MovimientoCajaCentral.Tipo.INGRESO_CAJA,
            monto=Decimal("700.00"),
            concepto="Cierre caja terminal",
            fecha=period_day,
            # Un ingreso trae la sucursal de la que salio el efectivo: es lo que
            # lo hace visible al filtrar el libro por ese local.
            sucursal_origen=self.sucursal,
            actor=self.admin,
        )
        register_egreso_tesoreria(
            empresa=empresa,
            fuente=EgresoTesoreriaForm.FUENTE_CAJA,
            fecha=period_day,
            monto=Decimal("120.00"),
            concepto="Egreso completo",
            rubro=self.rubro_servicios,
            sucursal=self.sucursal,
            periodo=period_day.replace(day=1),
            actor=self.admin,
        )
        # El egreso sin imputar vive en la boveda de la empresa, igual que
        # cualquier otro: lo que le falta es rubro, sucursal y periodo, no dueno.
        # Antes este escenario usaba una caja sin empresa y aparecia al filtrar
        # por CUALQUIER empresa; esa era justamente la fuga del doble conteo.
        MovimientoCajaCentral.objects.create(
            caja_central=CajaCentral.objects.get(empresa=empresa, activo=True),
            fecha=period_day,
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("55.00"),
            concepto="Egreso pendiente imputacion",
            creado_por=self.admin,
        )
        session = self.client.session
        session["empresa_ids"] = [empresa.pk]
        session.save()

        full_response = self.client.get(
            reverse("treasury:central_cash_list"),
            {"year": 2026, "month": 6},
        )
        pending_response = self.client.get(
            reverse("treasury:central_cash_list"),
            {"year": 2026, "month": 6, "imputacion": "pendientes"},
        )

        self.assertEqual(full_response.status_code, 200)
        self.assertContains(full_response, "Cierre caja terminal")
        self.assertContains(full_response, "Periodo: 06/2026 por fecha de caja")
        self.assertEqual(pending_response.status_code, 200)
        self.assertContains(pending_response, "Egreso pendiente imputacion")
        self.assertNotContains(pending_response, "Egreso completo")
        self.assertContains(pending_response, "sin sucursal imputada")
        self.assertContains(pending_response, "sin rubro")
        self.assertContains(pending_response, "sin periodo")
        self.assertContains(pending_response, "Egresos: $ 55,00")

    def test_supplier_create_persists_record(self):
        response = self.client.post(
            reverse("treasury:proveedores_create"),
            {
                "razon_social": "Proveedor Nuevo SRL",
                "identificador_fiscal": "30-22222222-2",
                "contacto": "Compras",
                "telefono": "555-1234",
                "email": "compras@proveedornuevo.com",
                "alias_bancario": "",
                "cbu": "",
                "observaciones": "Alta desde vista",
                "activo": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Proveedor.objects.filter(razon_social="Proveedor Nuevo SRL").exists())

    def test_payable_create_starts_with_full_balance(self):
        response = self.client.post(
            reverse("treasury:cuentas_por_pagar_create"),
            {
                "proveedor": self.supplier.pk,
                "categoria": self.category.pk,
                "concepto": "Factura mensual",
                "referencia_comprobante": "F-0001",
                "fecha_emision": timezone.localdate(),
                "fecha_vencimiento": timezone.localdate(),
                "importe_total": "250.00",
                "observaciones": "Carga manual",
            },
        )
        self.assertEqual(response.status_code, 302)
        payable = CuentaPorPagar.objects.get(concepto="Factura mensual")
        self.assertEqual(payable.saldo_pendiente, Decimal("250.00"))
        self.assertEqual(payable.periodo_referencia, timezone.localdate().replace(day=1))

    def test_payable_create_rejects_legacy_category_without_rubro(self):
        legacy_category = CategoriaCuentaPagar.objects.create(
            nombre="Legacy vista sin rubro",
            activo=True,
            creado_por=self.admin,
        )

        response = self.client.post(
            reverse("treasury:cuentas_por_pagar_create"),
            {
                "proveedor": self.supplier.pk,
                "categoria": legacy_category.pk,
                "concepto": "Factura rechazada por rubro",
                "referencia_comprobante": "LEG-001",
                "fecha_emision": timezone.localdate(),
                "fecha_vencimiento": timezone.localdate(),
                "importe_total": "250.00",
                "observaciones": "Carga manual",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(CuentaPorPagar.objects.filter(concepto="Factura rechazada por rubro").exists())

    def test_payable_list_filters_by_operational_rubro(self):
        other_rubro = RubroOperativo.objects.create(nombre="Alquileres")
        other_category = create_payable_category(
            nombre="Alquileres",
            rubro_operativo=other_rubro,
            actor=self.admin,
        )
        register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Incluida por rubro",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("120.00"),
            actor=self.admin,
        )
        register_payable(
            proveedor=self.supplier,
            categoria=other_category,
            concepto="Oculta por rubro",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("220.00"),
            actor=self.admin,
        )

        response = self.client.get(reverse("treasury:cuentas_por_pagar_list"), {"rubro": self.rubro_servicios.pk})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Incluida por rubro")
        self.assertNotContains(response, "Oculta por rubro")

    def test_egreso_tesoreria_form_requires_bank_account_only_for_bank_source(self):
        today = timezone.localdate()
        periodo = today.replace(day=1).isoformat()

        cash_form = EgresoTesoreriaForm(
            data={
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_CAJA,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha": today.isoformat(),
                "monto": "100.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Egreso caja central",
                "sucursal": self.sucursal.pk,
                "periodo": periodo,
                "observaciones": "",
            }
        )
        self.assertTrue(cash_form.is_valid(), cash_form.errors)
        self.assertIsNone(cash_form.cleaned_data["cuenta_bancaria"])

        bank_form = EgresoTesoreriaForm(
            data={
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_BANCO,
                "cuenta_bancaria": "",
                "fecha": today.isoformat(),
                "monto": "100.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Egreso banco",
                "sucursal": self.sucursal.pk,
                "periodo": periodo,
                "observaciones": "",
            }
        )
        self.assertFalse(bank_form.is_valid())
        self.assertIn("cuenta_bancaria", bank_form.errors)

        valid_bank_form = EgresoTesoreriaForm(
            data={
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_BANCO,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha": today.isoformat(),
                "monto": "100.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Egreso banco",
                "sucursal": self.sucursal.pk,
                "periodo": periodo,
                "observaciones": "",
            }
        )
        self.assertTrue(valid_bank_form.is_valid(), valid_bank_form.errors)
        self.assertEqual(valid_bank_form.cleaned_data["cuenta_bancaria"], self.bank_account)

    def test_egreso_tesoreria_hides_bank_account_until_bank_source_is_selected(self):
        response = self.client.get(reverse("treasury:egreso_tesoreria_create"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-bank-account-row hidden')
        self.assertContains(response, f'value="{EgresoTesoreriaForm.FUENTE_BANCO}"')
        self.assertContains(response, 'account.disabled = !requiresAccount')

    def test_economic_period_snapshot_includes_treasury_expenses_with_any_day_inside_period_month(self):
        period_start = timezone.datetime(2026, 6, 1).date()
        period_end = timezone.datetime(2026, 6, 30).date()
        caja_central = CajaCentral.objects.create(nombre="Caja periodo completo")
        MovimientoCajaCentral.objects.create(
            caja_central=caja_central,
            fecha=timezone.datetime(2026, 6, 10).date(),
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("70.00"),
            concepto="Egreso central con periodo dia intermedio",
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.datetime(2026, 6, 20).date(),
            creado_por=self.admin,
        )
        bank_movement = MovimientoBancario(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            origen=MovimientoBancario.Origen.EGRESO_TESORERIA,
            fecha=timezone.datetime(2026, 6, 11).date(),
            monto=Decimal("30.00"),
            concepto="Egreso banco con periodo dia intermedio",
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.datetime(2026, 6, 25).date(),
            creado_por=self.admin,
        )
        bank_movement.full_clean()
        bank_movement.save()

        snapshot = build_economic_period_snapshot(
            date_from=period_start,
            date_to=period_end,
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )
        next_month_snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 7, 1).date(),
            date_to=timezone.datetime(2026, 7, 31).date(),
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )

        self.assertEqual(snapshot["treasury_expense_total"], Decimal("100.00"))
        self.assertEqual(next_month_snapshot["treasury_expense_total"], Decimal("0.00"))

    def test_egreso_tesoreria_cash_source_ignores_submitted_bank_account(self):
        today = timezone.localdate()
        response = self.client.post(
            reverse("treasury:egreso_tesoreria_create"),
            {
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_CAJA,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha": today.isoformat(),
                "monto": "130.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Egreso desde caja central",
                "sucursal": self.sucursal.pk,
                "periodo": today.replace(day=1).isoformat(),
                "observaciones": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            MovimientoCajaCentral.objects.filter(
                tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
                concepto="Egreso desde caja central",
                monto=Decimal("130.00"),
            ).exists()
        )
        self.assertFalse(MovimientoBancario.objects.filter(concepto="Egreso desde caja central").exists())

    def test_egreso_tesoreria_bank_source_creates_bank_debit(self):
        today = timezone.localdate()
        response = self.client.post(
            reverse("treasury:egreso_tesoreria_create"),
            {
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_BANCO,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha": today.isoformat(),
                "monto": "150.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Egreso desde banco",
                "sucursal": self.sucursal.pk,
                "periodo": today.replace(day=1).isoformat(),
                "observaciones": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            MovimientoBancario.objects.filter(
                cuenta_bancaria=self.bank_account,
                tipo=MovimientoBancario.Tipo.DEBITO,
                concepto="Egreso desde banco",
                monto=Decimal("150.00"),
            ).exists()
        )
        self.assertFalse(MovimientoCajaCentral.objects.filter(concepto="Egreso desde banco").exists())

    def test_egreso_tesoreria_cash_persists_rubro_sucursal_periodo(self):
        today = timezone.localdate()
        periodo = today.replace(day=1)
        self.client.post(
            reverse("treasury:egreso_tesoreria_create"),
            {
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_CAJA,
                "cuenta_bancaria": "",
                "fecha": today.isoformat(),
                "monto": "200.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Gasto admin efectivo",
                "sucursal": self.sucursal.pk,
                "periodo": periodo.isoformat(),
                "observaciones": "",
            },
        )

        mov = MovimientoCajaCentral.objects.get(
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            concepto="Gasto admin efectivo",
        )
        self.assertEqual(mov.rubro_operativo, self.rubro_servicios)
        self.assertEqual(mov.sucursal_gasto, self.sucursal)
        self.assertEqual(mov.periodo_pago, periodo)

    def test_egreso_tesoreria_bank_persists_rubro_sucursal_periodo(self):
        today = timezone.localdate()
        periodo = today.replace(day=1)
        self.client.post(
            reverse("treasury:egreso_tesoreria_create"),
            {
                "empresa": self.empresa.pk,
                "fuente": EgresoTesoreriaForm.FUENTE_BANCO,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha": today.isoformat(),
                "monto": "250.00",
                "rubro": self.rubro_servicios.pk,
                "concepto": "Gasto admin banco",
                "sucursal": self.sucursal.pk,
                "periodo": periodo.isoformat(),
                "observaciones": "",
            },
        )

        mov = MovimientoBancario.objects.get(
            tipo=MovimientoBancario.Tipo.DEBITO,
            concepto="Gasto admin banco",
        )
        self.assertEqual(mov.rubro_operativo, self.rubro_servicios)
        self.assertEqual(mov.sucursal_gasto, self.sucursal)
        self.assertEqual(mov.periodo_pago, periodo)
        self.assertEqual(mov.origen, MovimientoBancario.Origen.EGRESO_TESORERIA)

    def test_special_commitment_create_list_and_authorize_flow(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Sueldo extraordinario abril",
            referencia_comprobante="SUE-EXT-1",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("450.00"),
            actor=self.admin,
        )

        response = self.client.post(
            reverse("treasury:compromisos_especiales_create"),
            {
                "tipo": CompromisoEspecial.Tipo.SUELDO_EXTRAORDINARIO,
                "cuenta_por_pagar": payable.pk,
                "sucursal": "",
                "concepto": "Sueldo extraordinario abril",
                "organismo": "",
                "beneficiario": "Empleado Dos",
                "expediente": "",
                "sustento_referencia": "SUE-EXT-1",
                "periodo_fiscal": "",
                "fecha_compromiso": timezone.localdate().isoformat(),
                "vencimiento": timezone.localdate().isoformat(),
                "monto_estimado": "450.00",
                "prioridad": CompromisoEspecial.Prioridad.ALTA,
                "plan_nombre": "",
                "numero_cuota": "",
                "total_cuotas": "",
                "capital": "",
                "interes_financiero": "",
                "interes_resarcitorio": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        commitment = CompromisoEspecial.objects.get(concepto="Sueldo extraordinario abril")
        self.assertEqual(commitment.estado, CompromisoEspecial.Estado.APROBACION_PENDIENTE)

        listing = self.client.get(reverse("treasury:compromisos_especiales_list"), {"estado": commitment.estado})
        self.assertEqual(listing.status_code, 200)
        self.assertContains(listing, "Sueldo extraordinario abril")
        self.assertContains(listing, "Requiere aprobacion")

        decision = self.client.post(
            reverse("treasury:compromisos_especiales_decide", args=[commitment.pk]),
            {"decision": "approve", "comentario": "Aprobado desde vista"},
        )

        self.assertEqual(decision.status_code, 302)
        commitment.refresh_from_db()
        self.assertEqual(commitment.estado, CompromisoEspecial.Estado.APROBADO)
        self.assertEqual(commitment.autorizado_por, self.admin)

    def _tres_facturas(self):
        return [
            register_payable(
                proveedor=self.supplier,
                categoria=self.category,
                concepto=f"Factura {i}",
                referencia_comprobante=f"F-000{i}",
                fecha_emision=timezone.localdate(),
                fecha_vencimiento=timezone.localdate(),
                importe_total=Decimal("100.00"),
                sucursal=self.sucursal,
                actor=self.admin,
            )
            for i in (1, 2, 3)
        ]

    def test_supplier_picker_lists_only_suppliers_with_open_invoices(self):
        """Paso 1: se ofrecen solo proveedores con facturas impagas."""
        self._tres_facturas()
        create_supplier(razon_social="Proveedor Sin Deuda SA", actor=self.admin)

        response = self.client.get(reverse("treasury:pagos_proveedor_create"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.supplier.razon_social)
        self.assertNotContains(response, "Proveedor Sin Deuda SA")

    def test_single_payment_dropdown_shows_pending_balance(self):
        """B1: con cientos de deudas abiertas, la opcion tiene que mostrar el saldo."""
        register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura con saldo visible",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("321.00"),
            sucursal=self.sucursal,
            actor=self.admin,
        )

        response = self.client.get(reverse("treasury:pagos_transferencia_create"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "saldo $321.00")

    def test_supplier_batch_pays_several_invoices_in_one_go(self):
        """B2: se tildan varias facturas y se registra UN pago por factura."""
        facturas = self._tres_facturas()

        data = {
            "medio_pago": PagoTesoreria.MedioPago.TRANSFERENCIA,
            "cuenta_bancaria": self.bank_account.pk,
            "fecha_pago": timezone.localdate(),
            "referencia": "TRF-LOTE",
        }
        # Se pagan la 1 y la 3 (la 2 queda intacta).
        data[f"pagar_{facturas[0].pk}"] = "on"
        data[f"monto_{facturas[0].pk}"] = "100.00"
        data[f"pagar_{facturas[2].pk}"] = "on"
        data[f"monto_{facturas[2].pk}"] = "100.00"

        url = f"{reverse('treasury:pagos_proveedor_create')}?proveedor={self.supplier.pk}"
        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 302)
        for factura, esperado in ((facturas[0], "PAGADA"), (facturas[2], "PAGADA")):
            factura.refresh_from_db()
            self.assertEqual(factura.estado, esperado)
            self.assertEqual(factura.saldo_pendiente, Decimal("0.00"))
        facturas[1].refresh_from_db()
        self.assertEqual(facturas[1].estado, CuentaPorPagar.Estado.PENDIENTE)
        self.assertEqual(facturas[1].saldo_pendiente, Decimal("100.00"))
        # Un pago por factura, con referencia numerada para no chocar la unicidad.
        self.assertEqual(PagoTesoreria.objects.count(), 2)
        referencias = sorted(PagoTesoreria.objects.values_list("referencia", flat=True))
        self.assertEqual(referencias, ["TRF-LOTE (1/2)", "TRF-LOTE (2/2)"])

    def test_supplier_batch_allows_partial_amount(self):
        """El importe por factura es editable: se puede pagar una parte."""
        factura = self._tres_facturas()[0]

        url = f"{reverse('treasury:pagos_proveedor_create')}?proveedor={self.supplier.pk}"
        response = self.client.post(
            url,
            {
                "medio_pago": PagoTesoreria.MedioPago.TRANSFERENCIA,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_pago": timezone.localdate(),
                f"pagar_{factura.pk}": "on",
                f"monto_{factura.pk}": "40.00",
            },
        )

        self.assertEqual(response.status_code, 302)
        factura.refresh_from_db()
        self.assertEqual(factura.estado, CuentaPorPagar.Estado.PARCIAL)
        self.assertEqual(factura.saldo_pendiente, Decimal("60.00"))

    def test_supplier_batch_rejects_amount_over_balance(self):
        factura = self._tres_facturas()[0]

        url = f"{reverse('treasury:pagos_proveedor_create')}?proveedor={self.supplier.pk}"
        response = self.client.post(
            url,
            {
                "medio_pago": PagoTesoreria.MedioPago.TRANSFERENCIA,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_pago": timezone.localdate(),
                f"pagar_{factura.pk}": "on",
                f"monto_{factura.pk}": "500.00",
            },
        )

        self.assertEqual(response.status_code, 400)
        factura.refresh_from_db()
        self.assertEqual(factura.saldo_pendiente, Decimal("100.00"))
        self.assertEqual(PagoTesoreria.objects.count(), 0)

    def test_supplier_batch_requires_at_least_one_invoice(self):
        self._tres_facturas()

        url = f"{reverse('treasury:pagos_proveedor_create')}?proveedor={self.supplier.pk}"
        response = self.client.post(
            url,
            {
                "medio_pago": PagoTesoreria.MedioPago.TRANSFERENCIA,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_pago": timezone.localdate(),
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(PagoTesoreria.objects.count(), 0)

    def test_supplier_batch_screen_lists_only_that_supplier_invoices(self):
        facturas = self._tres_facturas()
        otro = create_supplier(razon_social="Proveedor Dos SA", actor=self.admin)
        register_payable(
            proveedor=otro,
            categoria=self.category,
            concepto="Factura de otro proveedor",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("70.00"),
            sucursal=self.sucursal,
            actor=self.admin,
        )

        url = f"{reverse('treasury:pagos_proveedor_create')}?proveedor={self.supplier.pk}"
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, facturas[0].concepto)
        self.assertNotContains(response, "Factura de otro proveedor")

    def test_supplier_batch_is_atomic_when_one_line_fails(self):
        """Si una linea falla no queda ningun pago registrado."""
        facturas = self._tres_facturas()
        # La segunda se anula despues de armar el lote: el servicio la rechaza.
        annul_payable(payable=facturas[1], motivo="Cargada por error", actor=self.admin)

        with self.assertRaises(ValidationError):
            register_supplier_payment_batch(
                proveedor=self.supplier,
                lineas=[
                    (facturas[0], Decimal("100.00")),
                    (facturas[1], Decimal("100.00")),
                ],
                bank_account=self.bank_account,
                medio_pago=PagoTesoreria.MedioPago.TRANSFERENCIA,
                fecha_pago=timezone.localdate(),
                actor=self.admin,
            )

        self.assertEqual(PagoTesoreria.objects.count(), 0)
        facturas[0].refresh_from_db()
        self.assertEqual(facturas[0].saldo_pendiente, Decimal("100.00"))

    def test_supplier_batch_rejects_mixed_suppliers(self):
        factura = self._tres_facturas()[0]
        otro = create_supplier(razon_social="Proveedor Tres SA", actor=self.admin)
        ajena = register_payable(
            proveedor=otro,
            categoria=self.category,
            concepto="De otro",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("50.00"),
            sucursal=self.sucursal,
            actor=self.admin,
        )

        with self.assertRaises(ValidationError):
            register_supplier_payment_batch(
                proveedor=self.supplier,
                lineas=[(factura, Decimal("100.00")), (ajena, Decimal("50.00"))],
                bank_account=self.bank_account,
                medio_pago=PagoTesoreria.MedioPago.TRANSFERENCIA,
                fecha_pago=timezone.localdate(),
                actor=self.admin,
            )
        self.assertEqual(PagoTesoreria.objects.count(), 0)

    def test_payment_form_hides_payables_from_other_empresa(self):
        """A4: el desplegable de deudas del pago mezclaba TODAS las empresas (el
        listado de cuentas por pagar si filtraba). Una deuda de otra empresa no
        se ofrece ni se puede pagar, aunque se mande el id a mano."""
        otra_empresa = Empresa.objects.create(nombre="Otra Empresa SRL")
        otra_sucursal = Sucursal.objects.create(
            nombre="Sucursal Ajena",
            codigo="SA01",
            razon_social="Otra Empresa SRL",
            empresa=otra_empresa,
        )
        deuda_ajena = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura de otra empresa",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            sucursal=otra_sucursal,
            actor=self.admin,
        )

        # El admin solo tiene self.empresa habilitada: no debe verla en el form.
        get_response = self.client.get(reverse("treasury:pagos_transferencia_create"))
        self.assertEqual(get_response.status_code, 200)
        self.assertNotContains(get_response, "Factura de otra empresa")

        # Y forzando el id por POST, el form la rechaza.
        post_response = self.client.post(
            reverse("treasury:pagos_transferencia_create"),
            {
                "cuenta_por_pagar": deuda_ajena.pk,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_pago": timezone.localdate(),
                "monto": "100.00",
                "referencia": "TRF-AJENA",
            },
        )
        self.assertEqual(post_response.status_code, 400)
        deuda_ajena.refresh_from_db()
        self.assertEqual(deuda_ajena.saldo_pendiente, Decimal("500.00"))

    def test_transfer_payment_create_reduces_balance(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura de servicio",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("400.00"),
            actor=self.admin,
        )
        response = self.client.post(
            reverse("treasury:pagos_transferencia_create"),
            {
                "cuenta_por_pagar": payable.pk,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_pago": timezone.localdate(),
                "monto": "150.00",
                "referencia": "TRF-150",
                "observaciones": "Primer pago",
            },
        )
        self.assertEqual(response.status_code, 302)
        payable.refresh_from_db()
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PARCIAL)
        self.assertEqual(payable.saldo_pendiente, Decimal("250.00"))

    def test_cash_payment_create_reduces_balance_and_creates_central_movement(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura en efectivo",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("400.00"),
            actor=self.admin,
        )
        response = self.client.post(
            reverse("treasury:pagos_efectivo_create"),
            {
                "cuenta_por_pagar": payable.pk,
                "fecha_pago": timezone.localdate(),
                "monto": "150.00",
                "observaciones": "Pago interno en caja",
            },
        )
        self.assertEqual(response.status_code, 302)
        payable.refresh_from_db()
        payment = PagoTesoreria.objects.get(cuenta_por_pagar=payable, medio_pago=PagoTesoreria.MedioPago.EFECTIVO)
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PARCIAL)
        self.assertEqual(payable.saldo_pendiente, Decimal("250.00"))
        self.assertIsNone(payment.cuenta_bancaria)
        self.assertTrue(MovimientoCajaCentral.objects.filter(pago_tesoreria=payment).exists())

    def test_bank_movement_create_persists_financial_taxonomy(self):
        response = self.client.post(
            reverse("treasury:bank_movements_create"),
            {
                "cuenta_bancaria": self.bank_account.pk,
                "tipo": MovimientoBancario.Tipo.DEBITO,
                "clase": MovimientoBancario.Clase.IMPUESTO,
                "rubro_operativo": self.rubro_servicios.pk,
                "proveedor": "",
                "sucursal_gasto": self.sucursal.pk,
                "periodo_pago": timezone.localdate().isoformat(),
                "fecha": timezone.localdate(),
                "monto": "85.00",
                "concepto": "ARCA abril",
                "referencia": "IMP-85",
                "observaciones": "Carga tributaria",
            },
        )

        self.assertEqual(response.status_code, 302)
        movement = MovimientoBancario.objects.get(referencia="IMP-85")
        self.assertEqual(movement.clase, MovimientoBancario.Clase.IMPUESTO)
        self.assertIsNone(movement.categoria)
        self.assertEqual(movement.rubro_operativo, self.rubro_servicios)
        self.assertEqual(movement.sucursal_gasto, self.sucursal)
        self.assertEqual(movement.periodo_pago, timezone.localdate().replace(day=1))
        self.assertRedirects(response, reverse("treasury:bank_movements_detail", args=[movement.pk]))

    def test_bank_movement_create_form_uses_rubro_and_visible_submit(self):
        RubroOperativo.objects.create(nombre="Rubro inactivo", activo=False)
        RubroOperativo.objects.create(nombre="Rubro sistema", es_sistema=True)

        response = self.client.get(reverse("treasury:bank_movements_create"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Guardar movimiento")
        self.assertContains(response, ">Rubro<", html=False)
        self.assertContains(response, self.rubro_servicios.nombre)
        self.assertNotContains(response, "Rubro / categoria")
        self.assertNotContains(response, "Rubro inactivo")
        self.assertNotContains(response, "Rubro sistema")

    def test_bank_movement_create_requires_rubro_for_classified_debit(self):
        response = self.client.post(
            reverse("treasury:bank_movements_create"),
            {
                "cuenta_bancaria": self.bank_account.pk,
                "tipo": MovimientoBancario.Tipo.DEBITO,
                "clase": MovimientoBancario.Clase.IMPUESTO,
                "rubro_operativo": "",
                "proveedor": "",
                "sucursal_gasto": self.sucursal.pk,
                "fecha": timezone.localdate(),
                "monto": "85.00",
                "concepto": "ARCA sin rubro",
                "referencia": "IMP-SIN-RUBRO",
                "observaciones": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "El rubro es obligatorio para egresos bancarios.")
        self.assertContains(response, "El periodo es obligatorio para egresos bancarios.")
        self.assertFalse(MovimientoBancario.objects.filter(referencia="IMP-SIN-RUBRO").exists())

    def test_bank_movement_detail_exposes_edit_and_delete_for_manual_active_movement(self):
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.OTRO_EGRESO,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("75.00"),
            concepto="Debito editable",
            referencia="EDIT-75",
            actor=self.admin,
        )

        response = self.client.get(reverse("treasury:bank_movements_detail", args=[movement.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Editar")
        self.assertContains(response, "Eliminar")
        self.assertContains(response, "Vincular a pago")

    def test_bank_movement_edit_confirmation_and_update_recalculate_balance(self):
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("120.00"),
            concepto="Credito a corregir",
            referencia="EDIT-CONFIRM",
            actor=self.admin,
        )

        confirm = self.client.get(reverse("treasury:bank_movements_edit_confirm", args=[movement.pk]))
        self.assertEqual(confirm.status_code, 200)
        self.assertContains(confirm, "¿Seguro que quiere editar este movimiento?")
        self.assertContains(confirm, "Sí, editar")

        response = self.client.post(
            reverse("treasury:bank_movements_update", args=[movement.pk]),
            {
                "cuenta_bancaria": self.bank_account.pk,
                "tipo": MovimientoBancario.Tipo.DEBITO,
                "clase": MovimientoBancario.Clase.OTRO_EGRESO,
                "rubro_operativo": self.rubro_servicios.pk,
                "proveedor": "",
                "sucursal_gasto": self.sucursal.pk,
                "periodo_pago": timezone.localdate().isoformat(),
                "fecha": timezone.localdate().isoformat(),
                "monto": "55.00",
                "concepto": "Debito corregido",
                "referencia": "EDIT-CONFIRM-OK",
                "observaciones": "Corregido con confirmacion previa",
            },
        )

        self.assertRedirects(response, reverse("treasury:bank_movements_detail", args=[movement.pk]))
        movement.refresh_from_db()
        snapshot = build_financial_period_snapshot(
            date_from=timezone.localdate(),
            date_to=timezone.localdate(),
        )
        self.assertEqual(movement.tipo, MovimientoBancario.Tipo.DEBITO)
        self.assertEqual(movement.monto, Decimal("55.00"))
        self.assertEqual(snapshot["total_bank_balance"], Decimal("-55.00"))

    def test_bank_movement_delete_confirmation_annuls_and_hides_from_list(self):
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("90.00"),
            concepto="Credito a eliminar",
            referencia="DEL-CONFIRM",
            actor=self.admin,
        )

        confirm = self.client.get(reverse("treasury:bank_movements_delete_confirm", args=[movement.pk]))
        self.assertEqual(confirm.status_code, 200)
        self.assertContains(confirm, "¿Seguro que quiere eliminar este movimiento?")
        self.assertContains(confirm, "Motivo de eliminación")

        response = self.client.post(
            reverse("treasury:bank_movements_delete_confirm", args=[movement.pk]),
            {"motivo": "Movimiento duplicado en extracto"},
        )

        self.assertRedirects(response, reverse("treasury:bank_movements_detail", args=[movement.pk]))
        movement.refresh_from_db()
        self.assertEqual(movement.estado, MovimientoBancario.Estado.ANULADO)
        self.assertEqual(movement.motivo_anulacion, "Movimiento duplicado en extracto")

        listing = self.client.get(reverse("treasury:bank_movements_list"), {"q": "DEL-CONFIRM"})
        self.assertEqual(listing.status_code, 200)
        self.assertNotContains(listing, "Credito a eliminar")
        detail = self.client.get(reverse("treasury:bank_movements_detail", args=[movement.pk]))
        self.assertContains(detail, "Anulado")
        self.assertContains(detail, "Movimiento duplicado en extracto")

    def test_bank_movement_list_finds_by_amount_and_sucursal_gasto(self):
        otra_sucursal = Sucursal.objects.create(
            nombre="Sucursal Lejana",
            codigo="SL01",
            razon_social="Empresa Demo SA",
            empresa=self.empresa,
        )
        create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.IMPUESTO,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("345.67"),
            concepto="Transferencia Coca alquiler",
            referencia="TR-COCA",
            actor=self.admin,
        )
        create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.IMPUESTO,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=otra_sucursal,
            periodo_pago=timezone.localdate(),
            fecha=timezone.localdate(),
            monto=Decimal("100.00"),
            concepto="Otro movimiento",
            referencia="TR-OTRA",
            actor=self.admin,
        )

        response = self.client.get(
            reverse("treasury:bank_movements_list"),
            {"q": "345.67", "sucursal": self.sucursal.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Transferencia Coca alquiler")
        self.assertContains(response, "Rubro: Servicios")
        self.assertNotContains(response, "Otro movimiento")

    def test_bank_movement_list_keeps_legacy_category_visible(self):
        legacy_category = CategoriaCuentaPagar.objects.create(
            nombre="Categoria legacy banco",
            activo=True,
            creado_por=self.admin,
        )
        # Movimiento historico previo a US-10.13: sin rubro/sucursal/periodo,
        # creado directo porque el alta por servicio ya no lo permite.
        MovimientoBancario.objects.create(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.IMPUESTO,
            categoria=legacy_category,
            fecha=timezone.localdate(),
            monto=Decimal("90.00"),
            concepto="Debito legacy",
            referencia="LEG-BANCO",
            creado_por=self.admin,
        )

        response = self.client.get(reverse("treasury:bank_movements_list"), {"q": "LEG-BANCO"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Debito legacy")
        self.assertContains(response, "Categoria legacy banco (legacy)")

    def test_bank_movement_list_empty_filter_shows_filter_context_actions(self):
        response = self.client.get(reverse("treasury:bank_movements_list"), {"q": "sin-resultados"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No hay movimientos bancarios para los filtros aplicados.")
        self.assertContains(response, "Limpiar")

    def test_grouped_accreditation_create_persists_period_metadata(self):
        response = self.client.post(
            reverse("treasury:card_accreditations_register"),
            {
                "modo_registro": AcreditacionTarjeta.ModoRegistro.PERIODO,
                "cuenta_bancaria": self.bank_account.pk,
                "fecha_acreditacion": timezone.localdate(),
                "periodo_desde": (timezone.localdate() - timedelta(days=6)).isoformat(),
                "periodo_hasta": timezone.localdate().isoformat(),
                "monto_neto": "210.00",
                "canal": "Payway",
                "referencia_externa": "AGR-210",
                "lote_pos": "",
                "monto_descuentos": "10.00",
                "descripcion_descuentos": "Comision agrupada",
            },
        )

        self.assertEqual(response.status_code, 302)
        accreditation = AcreditacionTarjeta.objects.get(referencia_externa="AGR-210")
        self.assertEqual(accreditation.modo_registro, AcreditacionTarjeta.ModoRegistro.PERIODO)
        self.assertEqual(accreditation.periodo_desde, timezone.localdate() - timedelta(days=6))
        self.assertEqual(accreditation.periodo_hasta, timezone.localdate())

    def test_non_admin_is_blocked_from_treasury_dashboard(self):
        self.client.force_login(self.operator)
        response = self.client.get(reverse("treasury:dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_dashboard_supports_period_and_branch_financial_view(self):
        branch = Sucursal.objects.create(codigo="SUC-D", nombre="Sucursal Dashboard", razon_social="Dashboard SRL")
        empresa = Empresa.objects.create(nombre="Empresa Dashboard Snapshot")
        branch.empresa = empresa
        branch.save(update_fields=["empresa"])
        self.admin.empresas_permitidas.add(empresa)
        self.operator.empresas_permitidas.add(empresa)
        branch_account = create_bank_account(
            nombre="Cuenta Dashboard",
            banco="Banco Dashboard",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="456-789",
            sucursal=branch,
            actor=self.admin,
        )
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.localdate(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        rubro = RubroOperativo.objects.create(nombre="Dashboard Rubro")
        category = create_payable_category(
            nombre="Servicios Dashboard",
            rubro_operativo=rubro,
            actor=self.admin,
        )
        register_cash_income(
            caja=box,
            monto=Decimal("120.00"),
            categoria="Ingreso caja",
            observacion="Caja del periodo",
            actor=self.operator,
        )
        register_expense(
            caja=box,
            monto=Decimal("30.00"),
            rubro_operativo=rubro,
            categoria="Compra caja",
            observacion="Caja del periodo",
            actor=self.operator,
        )
        register_card_sale(
            caja=box,
            monto=Decimal("150.00"),
            observacion="Tarjeta dashboard",
            actor=self.operator,
        )
        create_bank_movement(
            cuenta_bancaria=branch_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("90.00"),
            concepto="Credito dashboard",
            actor=self.admin,
        )
        register_card_accreditation(
            cuenta_bancaria=branch_account,
            fecha_acreditacion=timezone.localdate(),
            monto_neto=Decimal("120.00"),
            canal="Payway",
            referencia_externa="ACC-DASH",
            descuentos=[
                {"tipo": "COMISION", "monto": Decimal("10.00"), "descripcion": "Comision dashboard"},
            ],
            actor=self.admin,
        )
        register_egreso_tesoreria(
            empresa=branch.empresa,
            fuente=EgresoTesoreriaForm.FUENTE_CAJA,
            fecha=timezone.localdate(),
            monto=Decimal("45.00"),
            concepto="Egreso central dashboard",
            rubro=rubro,
            sucursal=branch,
            periodo=timezone.localdate().replace(day=1),
            actor=self.admin,
        )
        MovimientoCajaCentral.objects.create(
            caja_central=CajaCentral.objects.create(nombre="Caja dashboard pendiente", sucursal=branch),
            fecha=timezone.localdate(),
            tipo=MovimientoCajaCentral.Tipo.EGRESO_ADMIN,
            monto=Decimal("25.00"),
            concepto="Egreso dashboard sin imputar",
            creado_por=self.admin,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=category,
            concepto="Vence hoy dashboard",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("70.00"),
            actor=self.admin,
        )
        ObjetivoRubroEconomico.objects.create(
            rubro_operativo=rubro,
            sucursal=branch,
            porcentaje_objetivo=Decimal("15.00"),
            vigencia_desde=timezone.localdate().replace(day=1),
            creado_por=self.admin,
        )

        response = self.client.get(
            reverse("treasury:analisis"),
            {
                "sucursal": branch.pk,
                "fecha_desde": timezone.localdate().isoformat(),
                "fecha_hasta": timezone.localdate().isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Percibido (Situación financiera)")
        self.assertContains(response, "Devengado (Rentabilidad)")
        self.assertFalse(response.context["snapshot"]["show_bank_credit_cards"])
        self.assertNotContains(response, "Banco creditos")
        self.assertNotContains(response, "Banco neto")
        self.assertContains(response, "Banco debitos")
        self.assertContains(response, "Gasto tesoreria")
        self.assertContains(response, "Resultado economico")
        self.assertContains(response, "Objetivo parametrizado")
        self.assertContains(response, "Desvio vs objetivo")
        self.assertContains(response, "Dashboard Rubro")
        self.assertContains(response, "Caja fuerte general")
        self.assertContains(response, "Salidas caja fuerte")
        self.assertContains(response, "Gastos caja fuerte")
        self.assertContains(response, "Incluye pagos, depositos, ajustes y gastos")
        self.assertContains(response, "Solo egresos administrativos de tesoreria")
        self.assertContains(response, "Gasto sin imputar")
        self.assertContains(response, "Ventas menos gasto caja, tesoreria y deuda del periodo")
        self.assertContains(response, "Pendiente de acreditación")
        # El listado de vencimientos vive solo en Deudas (pedido 12/2026).
        self.assertNotContains(response, "Vence hoy")
        self.assertContains(response, "$ 120,00")
        self.assertContains(response, "$ 30,00")
        self.assertContains(response, "$ 150,00")
        self.assertContains(response, "$ 45,00")
        self.assertContains(response, "$ 25,00")
        self.assertContains(response, "Ver composición")

    def test_economic_rubro_detail_view_explains_dashboard_total(self):
        empresa = Empresa.objects.create(nombre="Empresa Vista Detalle Economico")
        self.admin.empresas_permitidas.add(empresa)
        self.operator.empresas_permitidas.add(empresa)
        branch = Sucursal.objects.create(
            codigo="SUC-VDE",
            nombre="Sucursal Vista Detalle",
            razon_social="Vista Detalle SRL",
            empresa=empresa,
        )
        rubro = RubroOperativo.objects.create(nombre="Almacen Vista")
        category = create_payable_category(
            nombre="Almacen Vista",
            rubro_operativo=rubro,
            actor=self.admin,
        )
        turno = Turno.objects.create(
            empresa=empresa,
            tipo=Turno.Tipo.MANANA,
            creado_por=self.admin,
        )
        box = open_box(
            user=self.operator,
            turno=turno,
            sucursal=branch,
            fecha_operativa=timezone.datetime(2026, 5, 9).date(),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        register_expense(
            caja=box,
            monto=Decimal("70.00"),
            rubro_operativo=rubro,
            categoria="Almacen",
            observacion="Compra mostrador",
            actor=self.operator,
        )
        register_payable(
            sucursal=branch,
            proveedor=self.supplier,
            categoria=category,
            concepto="Factura almacen vista",
            fecha_emision=timezone.datetime(2026, 5, 1).date(),
            fecha_vencimiento=timezone.datetime(2026, 5, 20).date(),
            periodo_referencia=timezone.datetime(2026, 5, 1).date(),
            importe_total=Decimal("130.00"),
            actor=self.admin,
        )

        dashboard_response = self.client.get(
            reverse("treasury:analisis"),
            {
                "sucursal": branch.pk,
                "fecha_desde": "2026-05-01",
                "fecha_hasta": "2026-05-31",
            },
        )
        detail_response = self.client.get(
            reverse("treasury:economic_rubro_detail", args=[rubro.pk]),
            {
                "sucursal": branch.pk,
                "fecha_desde": "2026-05-01",
                "fecha_hasta": "2026-05-31",
            },
        )

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertContains(dashboard_response, "Almacen Vista")
        self.assertContains(dashboard_response, "Ver composición")
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "Composicion de Almacen Vista")
        self.assertContains(detail_response, "Compra mostrador")
        self.assertContains(detail_response, "Factura almacen vista")
        self.assertContains(detail_response, "$ 200,00")
        self.assertContains(detail_response, "Debe coincidir con el total explicado")


class EP04BankAccountEmpresaTests(TreasuryTestCase):
    """US-4.9: cuenta bancaria con empresa propietaria y aislamiento por empresa."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.empresa_b = Empresa.objects.create(nombre="Empresa Ajena SA")
        self.sucursal_b = Sucursal.objects.create(
            nombre="Sucursal Ajena",
            codigo="SA01",
            razon_social="Empresa Ajena SA",
            empresa=self.empresa_b,
        )
        self.admin.empresas_permitidas.set([self.empresa, self.empresa_b])

    def _set_company_context(self, empresas):
        session = self.client.session
        session["empresa_ids"] = [empresa.pk for empresa in empresas]
        session.save()

    def _create_foreign_account(self, **overrides):
        params = {
            "nombre": "Cuenta Ajena",
            "banco": "Banco Ajeno",
            "tipo_cuenta": CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            "numero_cuenta": "AJ-001",
            "empresa": self.empresa_b,
            "actor": self.admin,
        }
        params.update(overrides)
        return create_bank_account(**params)

    def test_create_bank_account_requires_empresa_when_no_branch(self):
        with self.assertRaises(ValidationError) as context:
            create_bank_account(
                nombre="Cuenta Sin Empresa",
                banco="Banco Sin Empresa",
                tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
                numero_cuenta="SE-001",
                actor=self.admin,
            )
        self.assertIn("empresa", context.exception.message_dict)

    def test_create_bank_account_derives_empresa_from_branch(self):
        account = create_bank_account(
            nombre="Cuenta Derivada",
            banco="Banco Derivado",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="DE-001",
            sucursal=self.sucursal,
            actor=self.admin,
        )
        self.assertEqual(account.empresa_id, self.empresa.pk)

    def test_create_bank_account_rejects_branch_of_other_company(self):
        with self.assertRaises(ValidationError) as context:
            create_bank_account(
                nombre="Cuenta Cruzada",
                banco="Banco Cruzado",
                tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
                numero_cuenta="CR-001",
                empresa=self.empresa,
                sucursal=self.sucursal_b,
                actor=self.admin,
            )
        self.assertIn("sucursal", context.exception.message_dict)

    def test_bank_account_list_hides_other_company_accounts(self):
        self._create_foreign_account()
        self._set_company_context([self.empresa])

        response = self.client.get(reverse("treasury:cuentas_bancarias_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cuenta principal")
        self.assertNotContains(response, "Cuenta Ajena")

        self._set_company_context([self.empresa_b])
        response = self.client.get(reverse("treasury:cuentas_bancarias_list"))
        self.assertContains(response, "Cuenta Ajena")
        self.assertNotContains(response, "Cuenta principal")

    def test_bank_account_direct_access_respects_company_context(self):
        foreign_account = self._create_foreign_account()
        self._set_company_context([self.empresa])

        update_response = self.client.get(
            reverse("treasury:cuentas_bancarias_update", args=[foreign_account.pk])
        )
        toggle_response = self.client.post(
            reverse("treasury:cuentas_bancarias_toggle", args=[foreign_account.pk])
        )

        self.assertEqual(update_response.status_code, 404)
        self.assertEqual(toggle_response.status_code, 404)

    def test_bank_movements_list_hides_other_company_account_movements(self):
        foreign_account = self._create_foreign_account()
        create_bank_movement(
            cuenta_bancaria=foreign_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            clase=MovimientoBancario.Clase.OTRO_INGRESO,
            fecha=timezone.localdate(),
            monto=Decimal("321.00"),
            concepto="Credito cuenta ajena",
            actor=self.admin,
        )
        self._set_company_context([self.empresa])

        response = self.client.get(reverse("treasury:bank_movements_list"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Credito cuenta ajena")

        self._set_company_context([self.empresa_b])
        response = self.client.get(reverse("treasury:bank_movements_list"))
        self.assertContains(response, "Credito cuenta ajena")

    def test_financial_snapshot_scopes_bank_balance_by_empresa(self):
        reference_date = timezone.localdate()
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("100.00"),
            motivo="Inicio cuenta propia",
            actor=self.admin,
        )
        foreign_account = self._create_foreign_account()
        set_initial_bank_balance(
            cuenta_bancaria=foreign_account,
            fecha_referencia=reference_date,
            importe=Decimal("40.00"),
            motivo="Inicio cuenta ajena",
            actor=self.admin,
        )

        snapshot_a = build_financial_period_snapshot(
            date_from=reference_date,
            date_to=reference_date,
            empresa_ids=[self.empresa.pk],
        )
        snapshot_b = build_financial_period_snapshot(
            date_from=reference_date,
            date_to=reference_date,
            empresa_ids=[self.empresa_b.pk],
        )

        self.assertEqual(snapshot_a["total_bank_balance"], Decimal("100.00"))
        self.assertEqual(snapshot_b["total_bank_balance"], Decimal("40.00"))

    def test_legacy_account_without_empresa_stays_visible_and_completable(self):
        legacy_account = CuentaBancaria.objects.create(
            nombre="Cuenta Legacy",
            banco="Banco Legacy",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="LEG-001",
            creado_por=self.admin,
        )
        self._set_company_context([self.empresa])

        response = self.client.get(reverse("treasury:cuentas_bancarias_list"))
        self.assertContains(response, "Cuenta Legacy")
        self.assertContains(response, "Sin empresa asignada")

        toggled = toggle_bank_account(bank_account=legacy_account, actor=self.admin)
        self.assertFalse(toggled.activa)

        completed = update_bank_account(
            bank_account=legacy_account,
            nombre="Cuenta Legacy",
            banco="Banco Legacy",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="LEG-001",
            empresa=self.empresa,
            activa=True,
            actor=self.admin,
        )
        self.assertEqual(completed.empresa_id, self.empresa.pk)

    def test_bank_account_form_requires_empresa_and_scopes_choices(self):
        form = BankAccountForm(
            data={
                "nombre": "Cuenta Form",
                "banco": "Banco Form",
                "tipo_cuenta": CuentaBancaria.Tipo.CUENTA_CORRIENTE,
                "numero_cuenta": "FO-001",
                "activa": "on",
            },
            empresa_ids=[self.empresa.pk],
        )

        self.assertFalse(form.is_valid())
        self.assertIn("empresa", form.errors)
        self.assertIn(self.empresa, form.fields["empresa"].queryset)
        self.assertNotIn(self.empresa_b, form.fields["empresa"].queryset)
        self.assertIn(self.sucursal, form.fields["sucursal"].queryset)
        self.assertNotIn(self.sucursal_b, form.fields["sucursal"].queryset)

    def test_backfill_migration_assigns_empresa_from_branch_and_movements(self):
        migration = import_module("treasury.migrations.0023_backfill_cuenta_bancaria_empresa")
        from django.apps import apps as live_apps

        branch_account = CuentaBancaria.objects.create(
            nombre="Backfill Sucursal",
            banco="Banco Backfill",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="BF-001",
            sucursal=self.sucursal,
            creado_por=self.admin,
        )
        unanimous_account = CuentaBancaria.objects.create(
            nombre="Backfill Movimientos",
            banco="Banco Backfill",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="BF-002",
            creado_por=self.admin,
        )
        ambiguous_account = CuentaBancaria.objects.create(
            nombre="Backfill Ambigua",
            banco="Banco Backfill",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="BF-003",
            creado_por=self.admin,
        )
        for index, sucursal_gasto in enumerate([self.sucursal_b, self.sucursal_b]):
            MovimientoBancario.objects.create(
                cuenta_bancaria=unanimous_account,
                tipo=MovimientoBancario.Tipo.DEBITO,
                clase=MovimientoBancario.Clase.OTRO_EGRESO,
                fecha=timezone.localdate(),
                monto=Decimal("10.00"),
                concepto=f"Debito unanimidad {index}",
                sucursal_gasto=sucursal_gasto,
            )
        for index, sucursal_gasto in enumerate([self.sucursal, self.sucursal_b]):
            MovimientoBancario.objects.create(
                cuenta_bancaria=ambiguous_account,
                tipo=MovimientoBancario.Tipo.DEBITO,
                clase=MovimientoBancario.Clase.OTRO_EGRESO,
                fecha=timezone.localdate(),
                monto=Decimal("10.00"),
                concepto=f"Debito ambiguo {index}",
                sucursal_gasto=sucursal_gasto,
            )

        migration.backfill_empresa(live_apps, None)

        branch_account.refresh_from_db()
        unanimous_account.refresh_from_db()
        ambiguous_account.refresh_from_db()
        self.assertEqual(branch_account.empresa_id, self.empresa.pk)
        self.assertEqual(unanimous_account.empresa_id, self.empresa_b.pk)
        self.assertIsNone(ambiguous_account.empresa_id)


class EP10BankDebitImputationTests(TreasuryTestCase):
    """US-10.13: rubro, sucursal y periodo obligatorios en todo debito bancario."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def _create_historic_incomplete_debit(self, **overrides):
        params = {
            "cuenta_bancaria": self.bank_account,
            "tipo": MovimientoBancario.Tipo.DEBITO,
            "clase": MovimientoBancario.Clase.OTRO_EGRESO,
            "fecha": timezone.datetime(2026, 7, 10).date(),
            "monto": Decimal("500.00"),
            "concepto": "Debito historico sin imputar",
            "creado_por": self.admin,
        }
        params.update(overrides)
        return MovimientoBancario.objects.create(**params)

    def test_manual_debit_creation_requires_rubro_sucursal_and_periodo(self):
        with self.assertRaises(ValidationError) as context:
            create_bank_movement(
                cuenta_bancaria=self.bank_account,
                tipo=MovimientoBancario.Tipo.DEBITO,
                clase=MovimientoBancario.Clase.OTRO_EGRESO,
                fecha=timezone.localdate(),
                monto=Decimal("50.00"),
                concepto="Debito manual incompleto",
                actor=self.admin,
            )

        self.assertIn("rubro_operativo", context.exception.message_dict)
        self.assertIn("sucursal_gasto", context.exception.message_dict)
        self.assertIn("periodo_pago", context.exception.message_dict)

    def test_credit_movements_do_not_require_imputation(self):
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.CREDITO,
            fecha=timezone.localdate(),
            monto=Decimal("50.00"),
            concepto="Credito sin imputacion",
            actor=self.admin,
        )
        self.assertIsNone(movement.rubro_operativo)
        self.assertIsNone(movement.sucursal_gasto)
        self.assertIsNone(movement.periodo_pago)

    def test_linking_payment_inherits_imputation_from_payable(self):
        payable = register_payable(
            sucursal=self.sucursal,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura con sucursal",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("120.00"),
            referencia="TRF-HEREDA",
            actor=self.admin,
        )
        self._discard_auto_generated_bank_movement(payment)
        movement = self._create_historic_incomplete_debit(
            monto=Decimal("120.00"),
            concepto="Debito historico a vincular",
        )

        link_payment_to_bank_movement(payment=payment, bank_movement=movement, actor=self.admin)

        movement.refresh_from_db()
        self.assertEqual(movement.origen, MovimientoBancario.Origen.PAGO_TESORERIA)
        self.assertEqual(movement.sucursal_gasto, self.sucursal)
        self.assertEqual(movement.periodo_pago, payable.periodo_referencia)
        self.assertEqual(movement.rubro_operativo, self.rubro_servicios)

    def test_linking_payment_blocks_when_imputation_stays_incomplete(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura sin sucursal",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("120.00"),
            referencia="TRF-BLOQUEA",
            actor=self.admin,
        )
        movement = self._create_historic_incomplete_debit(
            monto=Decimal("120.00"),
            concepto="Debito historico sin sucursal posible",
        )

        with self.assertRaises(ValidationError) as context:
            link_payment_to_bank_movement(payment=payment, bank_movement=movement, actor=self.admin)

        self.assertIn("sucursal_gasto", context.exception.message_dict)
        movement.refresh_from_db()
        self.assertEqual(movement.origen, MovimientoBancario.Origen.MANUAL)
        self.assertFalse(movement.pagos.exists())

    def test_completing_historic_debit_moves_it_into_economic_treasury_expense(self):
        movement = self._create_historic_incomplete_debit()
        period_from = timezone.datetime(2026, 7, 1).date()
        period_to = timezone.datetime(2026, 7, 31).date()

        before = build_economic_period_snapshot(
            date_from=period_from,
            date_to=period_to,
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )
        self.assertEqual(before["treasury_expense_total"], Decimal("0.00"))
        self.assertEqual(before["treasury_unmapped_expenses_total"], Decimal("500.00"))
        self.assertEqual(before["treasury_unmapped_expenses_count"], 1)

        complete_bank_movement_imputation(
            movement=movement,
            rubro_operativo=self.rubro_servicios,
            sucursal_gasto=self.sucursal,
            periodo_pago=timezone.datetime(2026, 7, 15).date(),
            actor=self.admin,
        )

        movement.refresh_from_db()
        self.assertEqual(movement.periodo_pago, timezone.datetime(2026, 7, 1).date())
        after = build_economic_period_snapshot(
            date_from=period_from,
            date_to=period_to,
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )
        self.assertEqual(after["treasury_expense_total"], Decimal("500.00"))
        self.assertEqual(after["treasury_unmapped_expenses_total"], Decimal("0.00"))
        self.assertEqual(after["treasury_unmapped_expenses_count"], 0)

    def test_annulling_historic_incomplete_debit_still_works(self):
        movement = self._create_historic_incomplete_debit()

        annul_bank_movement(movement=movement, motivo="Carga duplicada historica", actor=self.admin)

        movement.refresh_from_db()
        self.assertEqual(movement.estado, MovimientoBancario.Estado.ANULADO)

    def test_bank_withdrawal_to_central_cash_does_not_require_imputation(self):
        # Un retiro banco -> caja fuerte mueve fondos, no es gasto: no exige
        # rubro/sucursal/periodo y no entra al gasto tesoreria ni al pendiente.
        movement = create_bank_movement(
            cuenta_bancaria=self.bank_account,
            tipo=MovimientoBancario.Tipo.DEBITO,
            clase=MovimientoBancario.Clase.RETIRO,
            fecha=timezone.datetime(2026, 7, 10).date(),
            monto=Decimal("500.00"),
            concepto="Retiro para caja fuerte",
            actor=self.admin,
        )
        self.assertIsNone(movement.rubro_operativo)

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 7, 1).date(),
            date_to=timezone.datetime(2026, 7, 31).date(),
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )
        self.assertEqual(snapshot["treasury_expense_total"], Decimal("0.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_total"], Decimal("0.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_count"], 0)

        response = self.client.get(
            reverse("treasury:bank_movements_imputation", args=[movement.pk]), follow=True
        )
        self.assertContains(
            response, "Solo se puede completar la imputacion de un egreso bancario registrado."
        )

    def test_incomplete_debit_of_other_company_stays_out_of_economic_alert_and_worklist(self):
        empresa_b = Empresa.objects.create(nombre="Empresa Ajena Alerta")
        foreign_account = create_bank_account(
            nombre="Cuenta Ajena Alerta",
            banco="Banco Ajeno Alerta",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="AJA-001",
            empresa=empresa_b,
            actor=self.admin,
        )
        self._create_historic_incomplete_debit(
            cuenta_bancaria=foreign_account,
            concepto="Debito ajeno sin imputar",
        )

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 7, 1).date(),
            date_to=timezone.datetime(2026, 7, 31).date(),
            empresa_ids=[self.empresa.pk],
        )
        self.assertEqual(snapshot["treasury_unmapped_expenses_total"], Decimal("0.00"))
        self.assertEqual(snapshot["treasury_unmapped_expenses_count"], 0)

        imputation_response = self.client.post(
            reverse(
                "treasury:bank_movements_imputation",
                args=[MovimientoBancario.objects.get(concepto="Debito ajeno sin imputar").pk],
            ),
            {
                "rubro_operativo": self.rubro_servicios.pk,
                "sucursal_gasto": self.sucursal.pk,
                "periodo_pago": timezone.datetime(2026, 7, 1).date().isoformat(),
            },
        )
        self.assertEqual(imputation_response.status_code, 404)

    def test_imputation_rejects_sucursal_of_other_company(self):
        empresa_b = Empresa.objects.create(nombre="Empresa Ajena Imputacion")
        sucursal_b = Sucursal.objects.create(
            nombre="Sucursal Ajena Imputacion",
            codigo="SAI01",
            razon_social="Empresa Ajena Imputacion",
            empresa=empresa_b,
        )
        self.bank_account.empresa = self.empresa
        self.bank_account.save(update_fields=["empresa"])
        movement = self._create_historic_incomplete_debit(concepto="Debito cruce empresa")

        with self.assertRaises(ValidationError) as context:
            complete_bank_movement_imputation(
                movement=movement,
                rubro_operativo=self.rubro_servicios,
                sucursal_gasto=sucursal_b,
                periodo_pago=timezone.datetime(2026, 7, 1).date(),
                actor=self.admin,
            )
        self.assertIn("sucursal_gasto", context.exception.message_dict)

        form = BankMovementImputationForm(instance=movement, empresa_ids=[self.empresa.pk])
        self.assertIn(self.sucursal, form.fields["sucursal_gasto"].queryset)
        self.assertNotIn(sucursal_b, form.fields["sucursal_gasto"].queryset)

    def test_worklist_filter_and_imputation_view_complete_historic_debit(self):
        movement = self._create_historic_incomplete_debit(concepto="Debito worklist banco")

        pending_list = self.client.get(
            reverse("treasury:bank_movements_list"), {"imputacion": "pendientes"}
        )
        self.assertEqual(pending_list.status_code, 200)
        self.assertContains(pending_list, "Debito worklist banco")
        self.assertContains(pending_list, "PENDIENTE DE IMPUTAR")
        self.assertContains(pending_list, "Egresos pendientes de imputacion")

        detail = self.client.get(reverse("treasury:bank_movements_detail", args=[movement.pk]))
        self.assertContains(detail, "Completar imputacion")

        response = self.client.post(
            reverse("treasury:bank_movements_imputation", args=[movement.pk]),
            {
                "rubro_operativo": self.rubro_servicios.pk,
                "sucursal_gasto": self.sucursal.pk,
                "periodo_pago": timezone.datetime(2026, 7, 20).date().isoformat(),
            },
        )
        self.assertRedirects(response, reverse("treasury:bank_movements_detail", args=[movement.pk]))

        movement.refresh_from_db()
        self.assertEqual(movement.rubro_operativo, self.rubro_servicios)
        self.assertEqual(movement.sucursal_gasto, self.sucursal)
        self.assertEqual(movement.periodo_pago, timezone.datetime(2026, 7, 1).date())

        pending_after = self.client.get(
            reverse("treasury:bank_movements_list"), {"imputacion": "pendientes"}
        )
        self.assertNotContains(pending_after, "Debito worklist banco")

    def test_imputation_view_completes_payment_linked_historic_debit(self):
        payable = register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura legacy vinculada",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate(),
            importe_total=Decimal("500.00"),
            actor=self.admin,
        )
        payment = register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.localdate(),
            monto=Decimal("120.00"),
            referencia="TRF-LEGACY",
            actor=self.admin,
        )
        movement = self._create_historic_incomplete_debit(
            monto=Decimal("120.00"),
            concepto="Debito legacy vinculado a pago",
            clase=MovimientoBancario.Clase.TRANSFERENCIA_TERCEROS,
            origen=MovimientoBancario.Origen.PAGO_TESORERIA,
            proveedor=self.supplier,
            categoria=self.category,
        )
        # US-4.10: el vinculo vive del lado del pago.
        payment.movimiento_bancario = movement
        payment.save(skip_domain_guard=True)

        response = self.client.post(
            reverse("treasury:bank_movements_imputation", args=[movement.pk]),
            {
                "rubro_operativo": self.rubro_servicios.pk,
                "sucursal_gasto": self.sucursal.pk,
                "periodo_pago": timezone.datetime(2026, 7, 5).date().isoformat(),
            },
        )
        self.assertRedirects(response, reverse("treasury:bank_movements_detail", args=[movement.pk]))

        movement.refresh_from_db()
        self.assertEqual(movement.origen, MovimientoBancario.Origen.PAGO_TESORERIA)
        self.assertEqual(movement.rubro_operativo, self.rubro_servicios)
        self.assertEqual(movement.sucursal_gasto, self.sucursal)
        self.assertEqual(movement.periodo_pago, timezone.datetime(2026, 7, 1).date())


class EP10DebtVsBankCoverageTests(TreasuryTestCase):
    """US-10.14: diferencia entre deuda pendiente y disponibilidad real en banco."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def _register_pending_payable(self, importe):
        return register_payable(
            sucursal=self.sucursal,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Deuda para cobertura",
            fecha_emision=timezone.localdate(),
            fecha_vencimiento=timezone.localdate() + timedelta(days=5),
            importe_total=importe,
            actor=self.admin,
        )

    def test_snapshot_reports_positive_coverage_and_ignores_central_cash(self):
        reference_date = timezone.localdate()
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("1000.00"),
            motivo="Base para cobertura",
            actor=self.admin,
        )
        self._register_pending_payable(Decimal("400.00"))
        register_central_cash_movement(
            empresa=self.empresa,
            tipo=MovimientoCajaCentral.Tipo.APORTE,
            monto=Decimal("999.00"),
            concepto="Efectivo que no debe sumar al banco",
            fecha=reference_date,
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=reference_date,
            date_to=reference_date,
        )

        self.assertEqual(snapshot["total_bank_balance"], Decimal("1000.00"))
        self.assertEqual(snapshot["pending_total"], Decimal("400.00"))
        self.assertEqual(snapshot["debt_vs_bank_difference"], Decimal("600.00"))
        self.assertTrue(snapshot["debt_vs_bank_covered"])

    def test_snapshot_reports_negative_coverage_when_debt_exceeds_bank(self):
        reference_date = timezone.localdate()
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("100.00"),
            motivo="Base chica para cobertura",
            actor=self.admin,
        )
        self._register_pending_payable(Decimal("400.00"))

        snapshot = build_financial_period_snapshot(
            date_from=reference_date,
            date_to=reference_date,
        )

        self.assertEqual(snapshot["debt_vs_bank_difference"], Decimal("-300.00"))
        self.assertFalse(snapshot["debt_vs_bank_covered"])

    def test_dashboard_shows_coverage_card_with_cutoff_date(self):
        reference_date = timezone.localdate()
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("100.00"),
            motivo="Base dashboard cobertura",
            actor=self.admin,
        )
        self._register_pending_payable(Decimal("400.00"))

        response = self.client.get(reverse("treasury:analisis"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Banco menos deuda pendiente")
        self.assertContains(response, "El banco no alcanza para cubrir la deuda pendiente")
        self.assertContains(response, reference_date.strftime("%d/%m/%Y"))
        self.assertEqual(
            response.context["snapshot"]["debt_vs_bank_difference"], Decimal("-300.00")
        )
        self.assertFalse(response.context["snapshot"]["debt_vs_bank_covered"])

        # La tarjeta es del consolidado: en la vista particular por sucursal el
        # banco por sucursal no incluye cuentas de empresa y el numero enganaria.
        branch_response = self.client.get(
            reverse("treasury:analisis"), {"sucursal": self.sucursal.pk}
        )
        self.assertEqual(branch_response.status_code, 200)
        self.assertNotContains(branch_response, "Banco menos deuda pendiente")

    def test_pending_debt_includes_legacy_payables_without_branch_under_company_scope(self):
        reference_date = timezone.localdate()
        set_initial_bank_balance(
            cuenta_bancaria=self.bank_account,
            fecha_referencia=reference_date,
            importe=Decimal("100.00"),
            motivo="Base cobertura legacy",
            actor=self.admin,
        )
        register_payable(
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Deuda legacy sin sucursal",
            fecha_emision=reference_date,
            fecha_vencimiento=reference_date + timedelta(days=5),
            importe_total=Decimal("400.00"),
            actor=self.admin,
        )

        snapshot = build_financial_period_snapshot(
            date_from=reference_date,
            date_to=reference_date,
            empresa_ids=[self.empresa.pk],
        )

        self.assertEqual(snapshot["pending_total"], Decimal("400.00"))
        self.assertEqual(snapshot["debt_vs_bank_difference"], Decimal("-300.00"))
        self.assertFalse(snapshot["debt_vs_bank_covered"])


class EP13DebtEconomicFinancialTests(TreasuryTestCase):
    """US-13.1: la deuda impacta la economica al cargarse y la financiera solo al pagarse."""

    def _register_may_payable(self, importe, referencia):
        return register_payable(
            sucursal=self.sucursal,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura de servicios del periodo",
            fecha_emision=timezone.datetime(2026, 5, 10).date(),
            fecha_vencimiento=timezone.datetime(2026, 5, 25).date(),
            periodo_referencia=timezone.datetime(2026, 5, 1).date(),
            importe_total=Decimal(importe),
            referencia_comprobante=referencia,
            actor=self.admin,
        )

    def test_registered_payable_enters_economic_reading_before_any_payment(self):
        self._register_may_payable("300.00", "EP13-A-1")

        snapshot = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=self.sucursal,
        )

        self.assertEqual(snapshot["debt_period_total"], Decimal("300.00"))
        self.assertEqual(snapshot["sales_total"], Decimal("0.00"))
        self.assertEqual(snapshot["economic_result"], Decimal("-300.00"))
        servicios_item = next(item for item in snapshot["items"] if item["rubro_nombre"] == "Servicios")
        self.assertEqual(servicios_item["total_expense"], Decimal("300.00"))

    def test_unpaid_payable_does_not_move_any_financial_flow(self):
        self._register_may_payable("300.00", "EP13-B-1")

        snapshot = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
        )

        self.assertEqual(snapshot["cash_income"], Decimal("0.00"))
        self.assertEqual(snapshot["cash_expense"], Decimal("0.00"))
        self.assertEqual(snapshot["cash_net"], Decimal("0.00"))
        self.assertEqual(snapshot["bank_credits"], Decimal("0.00"))
        self.assertEqual(snapshot["bank_debits"], Decimal("0.00"))
        self.assertEqual(snapshot["central_cash_income_period"], Decimal("0.00"))
        self.assertEqual(snapshot["central_cash_expense_period"], Decimal("0.00"))
        self.assertEqual(snapshot["central_cash_total"], Decimal("0.00"))
        self.assertEqual(snapshot["total_consolidated"], Decimal("0.00"))
        self.assertEqual(snapshot["pending_count"], 1)
        self.assertEqual(snapshot["pending_total"], Decimal("300.00"))

    def test_cash_payment_moves_financial_in_its_period_without_duplicating_economic(self):
        payable = self._register_may_payable("300.00", "EP13-C-1")
        register_central_cash_movement(
            empresa=self.empresa,
            tipo=MovimientoCajaCentral.Tipo.APORTE,
            monto=Decimal("1000.00"),
            concepto="Fondo inicial de caja central",
            fecha=timezone.datetime(2026, 6, 1).date(),
            actor=self.admin,
        )

        register_cash_payment(
            payable=payable,
            fecha_pago=timezone.datetime(2026, 6, 5).date(),
            monto=Decimal("300.00"),
            actor=self.admin,
        )

        payable.refresh_from_db()
        self.assertEqual(payable.estado, CuentaPorPagar.Estado.PAGADA)
        self.assertEqual(payable.saldo_pendiente, Decimal("0.00"))
        economic_may = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=self.sucursal,
        )
        self.assertEqual(economic_may["debt_period_total"], Decimal("300.00"))
        economic_june = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=self.sucursal,
        )
        self.assertEqual(economic_june["debt_period_total"], Decimal("0.00"))
        self.assertEqual(economic_june["economic_result"], Decimal("0.00"))
        financial_june = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
        )
        self.assertEqual(financial_june["central_cash_expense_period"], Decimal("300.00"))
        self.assertEqual(financial_june["central_cash_total"], Decimal("700.00"))
        self.assertEqual(financial_june["pending_total"], Decimal("0.00"))

    def test_transfer_payment_hits_financial_when_paid_and_economic_counts_once(self):
        """Antes este test documentaba que el pago por transferencia NO tocaba el
        banco hasta que alguien cargara el debito a mano: la deuda bajaba y el banco
        no, asi que la cobertura quedaba optimista. Ahora register_payment genera el
        debito, y lo que se sigue cuidando es que el gasto NO se cuente dos veces en
        la lectura economica (la deuda ya lo conto al cargarse, y los debitos con
        origen PAGO_TESORERIA quedan fuera del gasto economico)."""
        payable = register_payable(
            sucursal=self.sucursal,
            proveedor=self.supplier,
            categoria=self.category,
            concepto="Factura pagada por transferencia",
            fecha_emision=timezone.datetime(2026, 6, 5).date(),
            fecha_vencimiento=timezone.datetime(2026, 6, 20).date(),
            periodo_referencia=timezone.datetime(2026, 6, 1).date(),
            importe_total=Decimal("400.00"),
            referencia_comprobante="EP13-D-1",
            actor=self.admin,
        )
        register_transfer_payment(
            payable=payable,
            bank_account=self.bank_account,
            fecha_pago=timezone.datetime(2026, 6, 10).date(),
            monto=Decimal("400.00"),
            referencia="TRF-EP13",
            actor=self.admin,
        )

        # El debito lo genera el propio pago: no hay que cargarlo a mano.
        movement = MovimientoBancario.objects.get(pagos=payable.pagos.get())
        self.assertEqual(movement.origen, MovimientoBancario.Origen.PAGO_TESORERIA)
        self.assertTrue(movement.generado_por_pago)

        after = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
        )
        self.assertEqual(after["bank_debits"], Decimal("400.00"))
        self.assertEqual(after["pending_total"], Decimal("0.00"))
        economic_june = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 6, 1).date(),
            date_to=timezone.datetime(2026, 6, 30).date(),
            sucursal=self.sucursal,
        )
        self.assertEqual(economic_june["debt_period_total"], Decimal("400.00"))
        self.assertEqual(economic_june["economic_result"], Decimal("-400.00"))

    def test_annulled_payable_leaves_economic_and_pending_readings(self):
        payable = self._register_may_payable("250.00", "EP13-E-1")
        annul_payable(payable=payable, motivo="Carga duplicada", actor=self.admin)

        economic_may = build_economic_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
            sucursal=self.sucursal,
        )
        self.assertEqual(economic_may["debt_period_total"], Decimal("0.00"))
        self.assertEqual(economic_may["economic_result"], Decimal("0.00"))
        financial_may = build_financial_period_snapshot(
            date_from=timezone.datetime(2026, 5, 1).date(),
            date_to=timezone.datetime(2026, 5, 31).date(),
        )
        self.assertEqual(financial_may["pending_total"], Decimal("0.00"))
