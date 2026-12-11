"""Modificar rubro desde la composicion del rubro (pedido del 11/12/2026).

Cada registro de "Ver composicion" lleva un boton para pasarlo a otro rubro.
Lo que se verifica: que solo cambie la clasificacion economica (importe, fecha,
sucursal, periodo, estado y pagos quedan igual), que el total del periodo no se
mueva, que quede el rastro en `CambioRubro` y que no se pueda pisar un cambio
hecho por otro ni tocar registros de otra empresa.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from cashops.models import Empresa, MovimientoCaja, MovimientoCajaCorreccion, RubroOperativo, Sucursal, Turno
from cashops.services import open_box, register_expense
from treasury.forms import EgresoTesoreriaForm
from treasury.models import (
    CambioRubro,
    CategoriaCuentaPagar,
    CuentaBancaria,
    CuentaPorPagar,
    MovimientoBancario,
    MovimientoCajaCentral,
    PagoTesoreria,
)
from treasury.services import (
    build_economic_period_snapshot,
    build_economic_rubro_detail,
    cambiar_rubro_de_registro,
    create_bank_account,
    create_payable_category,
    create_supplier,
    register_egreso_tesoreria,
    register_payable,
    register_payment,
)
from users.models import Role

User = get_user_model()


def _fecha(dia, mes=11):
    return timezone.datetime(2026, mes, dia).date()


class CambioRubroFixtureMixin:
    def setUp(self):
        self.admin_role = Role.objects.create(code="ADMIN", name="Administrador")
        self.operator_role = Role.objects.create(code="ENCARGADO", name="Encargado")
        self.admin = User.objects.create_user(username="admin-cambio-rubro", password="test", role=self.admin_role)
        self.operator = User.objects.create_user(
            username="cajero-cambio-rubro", password="test", role=self.operator_role
        )
        self.empresa = Empresa.objects.create(nombre="Empresa Cambio Rubro SA")
        self.admin.empresas_permitidas.set([self.empresa])
        self.operator.empresas_permitidas.set([self.empresa])
        self.sucursal = Sucursal.objects.create(
            codigo="CRB",
            nombre="Sucursal Cambio",
            razon_social="Empresa Cambio Rubro SA",
            empresa=self.empresa,
        )
        self.mantenimiento = RubroOperativo.objects.create(nombre="MANTENIMIENTO")
        self.limpieza = RubroOperativo.objects.create(nombre="LIMPIEZA")
        self.categoria_jardin = create_payable_category(
            nombre="Jardineria", rubro_operativo=self.mantenimiento, actor=self.admin
        )
        self.categoria_limpieza = create_payable_category(
            nombre="Articulos de limpieza", rubro_operativo=self.limpieza, actor=self.admin
        )
        self.proveedor = create_supplier(razon_social="JARDINERO ALEJANDRO", actor=self.admin)
        self.cuenta = create_bank_account(
            nombre="Cuenta Cambio Rubro",
            banco="Banco Uno",
            tipo_cuenta=CuentaBancaria.Tipo.CUENTA_CORRIENTE,
            numero_cuenta="CR-001",
            empresa=self.empresa,
            actor=self.admin,
        )
        self.desde = _fecha(1)
        self.hasta = _fecha(30)

    def _deuda(self, importe=Decimal("130000.00"), concepto="pago mensual", categoria=None):
        return register_payable(
            sucursal=self.sucursal,
            proveedor=self.proveedor,
            categoria=categoria or self.categoria_jardin,
            concepto=concepto,
            fecha_emision=_fecha(1),
            fecha_vencimiento=_fecha(10),
            periodo_referencia=_fecha(1),
            importe_total=importe,
            actor=self.admin,
        )

    def _gasto_de_caja(self, rubro, monto=Decimal("5000.00")):
        turno = Turno.objects.create(empresa=self.empresa, tipo=Turno.Tipo.MANANA, creado_por=self.admin)
        caja = open_box(
            user=self.operator,
            turno=turno,
            sucursal=self.sucursal,
            fecha_operativa=_fecha(12),
            monto_inicial=Decimal("0.00"),
            actor=self.admin,
        )
        return register_expense(
            caja=caja,
            monto=monto,
            rubro_operativo=rubro,
            categoria="Gasto",
            observacion="arreglo de interruptores",
            actor=self.operator,
        )

    def _egreso_tesoreria(self, fuente, rubro, monto=Decimal("8000.00")):
        return register_egreso_tesoreria(
            empresa=self.empresa,
            fuente=fuente,
            cuenta_bancaria=self.cuenta if fuente == EgresoTesoreriaForm.FUENTE_BANCO else None,
            fecha=_fecha(13),
            monto=monto,
            concepto="Egreso de tesoreria",
            rubro=rubro,
            sucursal=self.sucursal,
            periodo=_fecha(1),
            actor=self.admin,
        )

    def _detalle(self, rubro):
        return build_economic_rubro_detail(
            rubro_id=rubro.pk,
            date_from=self.desde,
            date_to=self.hasta,
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )

    def _gasto_total_del_periodo(self):
        snapshot = build_economic_period_snapshot(
            date_from=self.desde,
            date_to=self.hasta,
            sucursal=self.sucursal,
            empresa_ids=[self.empresa.pk],
        )
        return sum(item["total_expense"] for item in snapshot["rubro_items"])


class CambiarRubroDeudaTests(CambioRubroFixtureMixin, TestCase):
    def test_deuda_pagada_pasa_de_rubro_sin_tocar_importe_ni_pagos(self):
        deuda = self._deuda()
        register_payment(
            payable=deuda,
            bank_account=self.cuenta,
            medio_pago=PagoTesoreria.MedioPago.TRANSFERENCIA,
            fecha_pago=_fecha(5),
            monto=Decimal("130000.00"),
            actor=self.admin,
        )
        deuda.refresh_from_db()
        self.assertEqual(deuda.estado, CuentaPorPagar.Estado.PAGADA)
        total_antes = self._gasto_total_del_periodo()
        pagos_antes = list(PagoTesoreria.objects.filter(cuenta_por_pagar=deuda).values_list("pk", "monto"))

        cambio = cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.DEUDA,
            registro=deuda,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )

        deuda.refresh_from_db()
        self.assertEqual(deuda.categoria, self.categoria_limpieza)
        self.assertEqual(deuda.estado, CuentaPorPagar.Estado.PAGADA)
        self.assertEqual(deuda.importe_total, Decimal("130000.00"))
        self.assertEqual(deuda.saldo_pendiente, Decimal("0.00"))
        self.assertEqual(deuda.actualizado_por, self.admin)
        self.assertEqual(
            list(PagoTesoreria.objects.filter(cuenta_por_pagar=deuda).values_list("pk", "monto")), pagos_antes
        )
        # La categoria vieja no se toco: sigue en MANTENIMIENTO.
        self.categoria_jardin.refresh_from_db()
        self.assertEqual(self.categoria_jardin.rubro_operativo, self.mantenimiento)
        # Se movio de una composicion a la otra y el total del periodo no cambio.
        self.assertEqual(self._detalle(self.mantenimiento)["debt_total"], Decimal("0.00"))
        self.assertEqual(self._detalle(self.limpieza)["debt_total"], Decimal("130000.00"))
        self.assertEqual(self._gasto_total_del_periodo(), total_antes)
        # Rastro.
        self.assertEqual(cambio.origen, CambioRubro.Origen.DEUDA)
        self.assertEqual(cambio.registro_id, deuda.pk)
        self.assertEqual(cambio.rubro_anterior, self.mantenimiento)
        self.assertEqual(cambio.rubro_nuevo, self.limpieza)
        self.assertEqual(cambio.importe, Decimal("130000.00"))
        self.assertEqual(cambio.creado_por, self.admin)
        self.assertIn("JARDINERO ALEJANDRO", cambio.descripcion)

    def test_solo_se_mueve_la_deuda_elegida_no_las_demas_de_su_categoria(self):
        elegida = self._deuda(concepto="pago mensual")
        otra = self._deuda(concepto="poda", importe=Decimal("20000.00"))

        cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.DEUDA,
            registro=elegida,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )

        otra.refresh_from_db()
        self.assertEqual(otra.categoria, self.categoria_jardin)
        self.assertEqual(self._detalle(self.mantenimiento)["debt_total"], Decimal("20000.00"))

    def test_rubro_sin_categoria_crea_una_con_su_nombre(self):
        personal = RubroOperativo.objects.create(nombre="PERSONAL")
        deuda = self._deuda()

        cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.DEUDA,
            registro=deuda,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=personal,
            actor=self.admin,
        )

        deuda.refresh_from_db()
        self.assertEqual(deuda.categoria.rubro_operativo, personal)
        self.assertEqual(deuda.categoria.nombre, "PERSONAL")
        self.assertEqual(CategoriaCuentaPagar.objects.filter(rubro_operativo=personal).count(), 1)

    def test_deuda_anulada_no_se_mueve(self):
        deuda = self._deuda()
        CuentaPorPagar.objects.filter(pk=deuda.pk).update(
            estado=CuentaPorPagar.Estado.ANULADA, saldo_pendiente=Decimal("0.00"), motivo_anulacion="test"
        )

        with self.assertRaises(ValidationError):
            cambiar_rubro_de_registro(
                origen=CambioRubro.Origen.DEUDA,
                registro=deuda,
                rubro_esperado=self.mantenimiento,
                rubro_nuevo=self.limpieza,
                actor=self.admin,
            )
        self.assertFalse(CambioRubro.objects.exists())


class CambiarRubroEgresosTests(CambioRubroFixtureMixin, TestCase):
    def test_egreso_de_caja_cambia_rubro_con_rastro_de_la_caja(self):
        gasto = self._gasto_de_caja(self.mantenimiento)

        cambio = cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.EGRESO_CAJA,
            registro=gasto,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )

        gasto.refresh_from_db()
        self.assertEqual(gasto.rubro_operativo, self.limpieza)
        self.assertEqual(gasto.monto, Decimal("5000.00"))
        self.assertEqual(gasto.observacion, "arreglo de interruptores")
        self.assertEqual(gasto.estado, MovimientoCaja.Estado.REGISTRADO)
        correccion = MovimientoCajaCorreccion.objects.get(movimiento=gasto)
        self.assertEqual(correccion.rubro_operativo_anterior, self.mantenimiento)
        self.assertEqual(correccion.rubro_operativo_nuevo, self.limpieza)
        self.assertEqual(correccion.monto_anterior, correccion.monto_nuevo)
        self.assertIn("MANTENIMIENTO", correccion.motivo)
        self.assertEqual(cambio.origen, CambioRubro.Origen.EGRESO_CAJA)
        self.assertEqual(self._detalle(self.limpieza)["cash_expense_total"], Decimal("5000.00"))
        self.assertEqual(self._detalle(self.mantenimiento)["cash_expense_total"], Decimal("0.00"))

    def test_egreso_de_caja_fuerte_cambia_solo_el_rubro(self):
        egreso = self._egreso_tesoreria(EgresoTesoreriaForm.FUENTE_CAJA, self.mantenimiento)
        self.assertIsInstance(egreso, MovimientoCajaCentral)
        total_antes = self._gasto_total_del_periodo()

        cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.EGRESO_CAJA_FUERTE,
            registro=egreso,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )

        egreso.refresh_from_db()
        self.assertEqual(egreso.rubro_operativo, self.limpieza)
        self.assertEqual(egreso.sucursal_gasto, self.sucursal)
        self.assertEqual(egreso.periodo_pago, _fecha(1))
        self.assertEqual(egreso.monto, Decimal("8000.00"))
        self.assertEqual(self._detalle(self.limpieza)["treasury_expense_total"], Decimal("8000.00"))
        self.assertEqual(self._gasto_total_del_periodo(), total_antes)

    def test_egreso_de_banco_cambia_solo_el_rubro(self):
        egreso = self._egreso_tesoreria(EgresoTesoreriaForm.FUENTE_BANCO, self.mantenimiento)
        self.assertIsInstance(egreso, MovimientoBancario)

        cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.EGRESO_BANCO,
            registro=egreso,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )

        egreso.refresh_from_db()
        self.assertEqual(egreso.rubro_operativo, self.limpieza)
        self.assertEqual(egreso.sucursal_gasto, self.sucursal)
        self.assertEqual(egreso.periodo_pago, _fecha(1))
        self.assertEqual(egreso.monto, Decimal("8000.00"))
        self.assertEqual(self._detalle(self.limpieza)["treasury_expense_total"], Decimal("8000.00"))
        self.assertEqual(self._detalle(self.mantenimiento)["treasury_expense_total"], Decimal("0.00"))


class CambiarRubroResguardosTests(CambioRubroFixtureMixin, TestCase):
    def test_no_pisa_un_cambio_que_ya_hizo_otro(self):
        deuda = self._deuda()
        cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.DEUDA,
            registro=deuda,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )
        personal = RubroOperativo.objects.create(nombre="PERSONAL")

        # Otra pestaña que seguia mirando la composicion de MANTENIMIENTO.
        with self.assertRaisesMessage(ValidationError, "ya no está en MANTENIMIENTO"):
            cambiar_rubro_de_registro(
                origen=CambioRubro.Origen.DEUDA,
                registro=deuda,
                rubro_esperado=self.mantenimiento,
                rubro_nuevo=personal,
                actor=self.admin,
            )
        deuda.refresh_from_db()
        self.assertEqual(deuda.categoria.rubro_operativo, self.limpieza)
        self.assertEqual(CambioRubro.objects.count(), 1)

    def test_mismo_rubro_inactivo_o_de_sistema_se_rechazan(self):
        deuda = self._deuda()
        inactivo = RubroOperativo.objects.create(nombre="VIEJO", activo=False)
        sistema = RubroOperativo.objects.create(nombre="SISTEMA", es_sistema=True)
        for rubro_nuevo in (self.mantenimiento, inactivo, sistema):
            with self.subTest(rubro=rubro_nuevo.nombre), self.assertRaises(ValidationError):
                cambiar_rubro_de_registro(
                    origen=CambioRubro.Origen.DEUDA,
                    registro=deuda,
                    rubro_esperado=self.mantenimiento,
                    rubro_nuevo=rubro_nuevo,
                    actor=self.admin,
                )
        deuda.refresh_from_db()
        self.assertEqual(deuda.categoria, self.categoria_jardin)
        self.assertFalse(CambioRubro.objects.exists())


class ModificarRubroPantallaTests(CambioRubroFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.deuda = self._deuda()
        self.filtros = {
            "fecha_desde": self.desde.isoformat(),
            "fecha_hasta": self.hasta.isoformat(),
            "sucursal": str(self.sucursal.pk),
        }
        self.url = reverse(
            "treasury:economic_rubro_change", args=[self.mantenimiento.pk, "deuda", self.deuda.pk]
        )

    def test_la_composicion_muestra_el_boton_con_los_filtros(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("treasury:economic_rubro_detail", args=[self.mantenimiento.pk]), self.filtros
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Modificar rubro")
        self.assertContains(
            response,
            f"{self.url}?fecha_desde={self.desde.isoformat()}&amp;fecha_hasta={self.hasta.isoformat()}"
            f"&amp;sucursal={self.sucursal.pk}",
        )

    def test_el_formulario_ofrece_los_otros_rubros(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url, self.filtros)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Modificar rubro")
        self.assertContains(response, "JARDINERO ALEJANDRO - pago mensual")
        self.assertContains(response, "Hoy suma en MANTENIMIENTO")
        opciones = list(response.context["form"].fields["rubro_nuevo"].queryset)
        self.assertEqual(opciones, [self.limpieza])

    def test_guardar_vuelve_a_la_composicion_con_los_mismos_filtros(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            f"{self.url}?fecha_desde={self.desde.isoformat()}&fecha_hasta={self.hasta.isoformat()}"
            f"&sucursal={self.sucursal.pk}",
            {"rubro_nuevo": self.limpieza.pk},
            follow=True,
        )

        self.assertRedirects(
            response,
            reverse("treasury:economic_rubro_detail", args=[self.mantenimiento.pk])
            + f"?fecha_desde={self.desde.isoformat()}&fecha_hasta={self.hasta.isoformat()}"
            f"&sucursal={self.sucursal.pk}",
        )
        self.assertContains(response, "pasó al rubro LIMPIEZA")
        self.assertNotContains(response, "JARDINERO ALEJANDRO - pago mensual")
        self.deuda.refresh_from_db()
        self.assertEqual(self.deuda.categoria.rubro_operativo, self.limpieza)

    def test_por_htmx_redirige_con_cabecera(self):
        self.client.force_login(self.admin)

        response = self.client.post(self.url, {"rubro_nuevo": self.limpieza.pk}, HTTP_HX_REQUEST="true")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            response["HX-Redirect"], reverse("treasury:economic_rubro_detail", args=[self.mantenimiento.pk])
        )

    def test_sin_permiso_de_tesoreria_no_entra(self):
        self.client.force_login(self.operator)

        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {"rubro_nuevo": self.limpieza.pk}).status_code, 403)
        self.deuda.refresh_from_db()
        self.assertEqual(self.deuda.categoria, self.categoria_jardin)

    def test_registro_de_otra_empresa_u_origen_desconocido_da_404(self):
        otra_empresa = Empresa.objects.create(nombre="Otra Empresa SA")
        otra_sucursal = Sucursal.objects.create(
            codigo="OTR", nombre="Otra", razon_social="Otra Empresa SA", empresa=otra_empresa
        )
        ajena = register_payable(
            sucursal=otra_sucursal,
            proveedor=self.proveedor,
            categoria=self.categoria_jardin,
            concepto="deuda ajena",
            fecha_emision=_fecha(1),
            fecha_vencimiento=_fecha(10),
            periodo_referencia=_fecha(1),
            importe_total=Decimal("100.00"),
            actor=self.admin,
        )
        self.client.force_login(self.admin)
        session = self.client.session
        session["empresa_ids"] = [self.empresa.pk]
        session.save()

        url_ajena = reverse("treasury:economic_rubro_change", args=[self.mantenimiento.pk, "deuda", ajena.pk])
        url_mala = reverse("treasury:economic_rubro_change", args=[self.mantenimiento.pk, "otra-cosa", self.deuda.pk])

        self.assertEqual(self.client.get(url_ajena).status_code, 404)
        self.assertEqual(self.client.post(url_ajena, {"rubro_nuevo": self.limpieza.pk}).status_code, 404)
        self.assertEqual(self.client.get(url_mala).status_code, 404)
        ajena.refresh_from_db()
        self.assertEqual(ajena.categoria, self.categoria_jardin)

    def test_pantalla_vieja_muestra_error_y_no_cambia_nada(self):
        cambiar_rubro_de_registro(
            origen=CambioRubro.Origen.DEUDA,
            registro=self.deuda,
            rubro_esperado=self.mantenimiento,
            rubro_nuevo=self.limpieza,
            actor=self.admin,
        )
        personal = RubroOperativo.objects.create(nombre="PERSONAL")
        self.client.force_login(self.admin)

        response = self.client.post(self.url, {"rubro_nuevo": personal.pk})

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "ya no está en MANTENIMIENTO", status_code=400)
        self.deuda.refresh_from_db()
        self.assertEqual(self.deuda.categoria.rubro_operativo, self.limpieza)
