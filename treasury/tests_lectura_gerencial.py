"""Lectura gerencial (pedido de la administracion, 12/2026).

Inicio con las Disponibilidades a la fecha, la pantalla de Devengado y
Percibido, Tesoreria con el saldo de caja fuerte y la regla de la caja fuerte
que no se muestra en negativo.
"""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from cashops.models import Empresa, RubroOperativo, Sucursal
from treasury.models import MovimientoBancario, MovimientoCajaCentral
from treasury.services import (
    build_economic_period_snapshot,
    build_financial_period_snapshot,
    create_bank_account,
    create_bank_movement,
    register_central_cash_movement,
    separar_descubierto_de_caja_fuerte,
)
from users.models import Role

User = get_user_model()


class LecturaGerencialBase(TestCase):
    """ARMADI (Centro) y MAPOGO (Vivre), con la administracion viendo las dos."""

    def setUp(self):
        admin_role, _ = Role.objects.get_or_create(code="ADMIN", defaults={"name": "Administrador"})
        cajero_role, _ = Role.objects.get_or_create(code="CAJERO", defaults={"name": "Cajero"})
        self.admin = User.objects.create_user(username="admin-gerencial", password="test", role=admin_role)
        self.cajero = User.objects.create_user(username="cajero-gerencial", password="test", role=cajero_role)
        self.armadi = Empresa.objects.create(nombre="ARMADI Gerencial SRL")
        self.mapogo = Empresa.objects.create(nombre="MAPOGO Gerencial SRL")
        for user in (self.admin, self.cajero):
            user.empresas_permitidas.set([self.armadi, self.mapogo])
        self.centro = Sucursal.objects.create(codigo="CEN", nombre="Centro", razon_social="ARMADI", empresa=self.armadi)
        self.vivre = Sucursal.objects.create(codigo="VIV", nombre="Vivre", razon_social="MAPOGO", empresa=self.mapogo)
        self.hoy = timezone.localdate()

    def mover_caja_fuerte(self, empresa, tipo, monto):
        return register_central_cash_movement(
            empresa=empresa,
            tipo=tipo,
            monto=Decimal(monto),
            concepto="Movimiento de prueba",
            fecha=self.hoy,
            actor=self.admin,
        )

    def solo_empresa(self, empresa):
        session = self.client.session
        session["empresa_ids"] = [empresa.pk]
        session.save()

    def snapshot(self, **alcance):
        return build_financial_period_snapshot(date_from=self.hoy.replace(day=1), date_to=self.hoy, **alcance)


class CajaFuerteSinNegativoTests(LecturaGerencialBase):
    def test_saldo_positivo_no_tiene_descubierto(self):
        self.assertEqual(
            separar_descubierto_de_caja_fuerte(Decimal("1500.00")), (Decimal("1500.00"), Decimal("0.00"))
        )

    def test_saldo_negativo_se_muestra_en_cero_con_el_descubierto_aparte(self):
        self.assertEqual(
            separar_descubierto_de_caja_fuerte(Decimal("-320.50")), (Decimal("0.00"), Decimal("-320.50"))
        )

    def test_la_empresa_que_gasto_de_mas_muestra_cero_y_el_descubierto(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.APORTE, "100.00")
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.AJUSTE_NEGATIVO, "600.00")
        self.mover_caja_fuerte(self.mapogo, MovimientoCajaCentral.Tipo.APORTE, "800.00")

        armadi = self.snapshot(empresa_ids=[self.armadi.pk])
        self.assertEqual(armadi["central_cash_total"], Decimal("-500.00"))
        self.assertEqual(armadi["central_cash_shown"], Decimal("0.00"))
        self.assertEqual(armadi["central_cash_uncovered"], Decimal("-500.00"))

        mapogo = self.snapshot(empresa_ids=[self.mapogo.pk])
        self.assertEqual(mapogo["central_cash_shown"], Decimal("800.00"))
        self.assertEqual(mapogo["central_cash_uncovered"], Decimal("0.00"))

    def test_con_las_dos_empresas_el_prestamo_se_compensa_solo(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.AJUSTE_NEGATIVO, "500.00")
        self.mover_caja_fuerte(self.mapogo, MovimientoCajaCentral.Tipo.APORTE, "800.00")

        todo = self.snapshot(empresa_ids=[self.armadi.pk, self.mapogo.pk])
        self.assertEqual(todo["central_cash_shown"], Decimal("300.00"))
        self.assertEqual(todo["central_cash_uncovered"], Decimal("0.00"))

    def test_el_total_de_disponibilidades_sigue_restando_el_descubierto(self):
        cuenta = create_bank_account(
            nombre="Cuenta ARMADI", banco="Macro", tipo_cuenta="CC", numero_cuenta="111", sucursal=self.centro, actor=self.admin
        )
        create_bank_movement(
            cuenta_bancaria=cuenta,
            tipo=MovimientoBancario.Tipo.CREDITO,
            clase=MovimientoBancario.Clase.OTRO_INGRESO,
            fecha=self.hoy,
            monto=Decimal("1000.00"),
            concepto="Ingreso de prueba",
            actor=self.admin,
        )
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.AJUSTE_NEGATIVO, "400.00")

        snapshot = self.snapshot(empresa_ids=[self.armadi.pk])
        self.assertEqual(snapshot["total_bank_balance"], Decimal("1000.00"))
        self.assertEqual(snapshot["central_cash_shown"], Decimal("0.00"))
        self.assertEqual(snapshot["central_cash_uncovered"], Decimal("-400.00"))
        self.assertEqual(snapshot["total_consolidated"], Decimal("600.00"))
        self.assertEqual(
            snapshot["central_cash_shown"] + snapshot["central_cash_uncovered"] + snapshot["total_bank_balance"],
            snapshot["total_consolidated"],
        )

    def test_por_sucursal_el_neto_imputado_no_es_un_descubierto(self):
        rubro = RubroOperativo.objects.create(nombre="Mantenimiento")
        movimiento = self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.EGRESO_ADMIN, "85.00")
        MovimientoCajaCentral.objects.filter(pk=movimiento.pk).update(sucursal_gasto=self.centro, rubro_operativo=rubro)

        por_sucursal = self.snapshot(sucursal=self.centro)
        self.assertEqual(por_sucursal["central_cash_total"], Decimal("-85.00"))
        self.assertEqual(por_sucursal["central_cash_shown"], Decimal("-85.00"))
        self.assertEqual(por_sucursal["central_cash_uncovered"], Decimal("0.00"))


class InicioDisponibilidadesTests(LecturaGerencialBase):
    def test_la_administracion_entra_a_disponibilidades_a_la_fecha(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("home")), reverse("treasury:inicio"))
        self.assertRedirects(self.client.get(reverse("treasury:index")), reverse("treasury:inicio"))

    def test_el_cajero_sigue_entrando_a_caja_y_no_ve_el_inicio(self):
        self.client.force_login(self.cajero)
        self.assertRedirects(
            self.client.get(reverse("home")), reverse("cashops:dashboard"), fetch_redirect_response=False
        )
        self.assertEqual(self.client.get(reverse("treasury:inicio")).status_code, 403)

    def test_al_iniciar_sesion_la_administracion_cae_en_el_inicio(self):
        response = self.client.post(
            reverse("users:login"), {"username": "admin-gerencial", "password": "test"}, follow=True
        )
        self.assertEqual(response.redirect_chain[-1][0], reverse("treasury:inicio"))

    def test_muestra_los_cuatro_conceptos_sin_filtros(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.APORTE, "2500.00")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("treasury:inicio"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["snapshot"]["central_cash_shown"], Decimal("2500.00"))
        self.assertEqual(response.context["snapshot"]["date_to"], self.hoy)
        for concepto in ("Caja fuerte", "Banco", "Total de disponibilidades", "Pendiente de acreditación"):
            self.assertContains(response, concepto)
        self.assertNotContains(response, "Efectivo erogado descubierto")
        self.assertNotContains(response, 'type="date"')
        self.assertNotContains(response, "Deuda pendiente")

    def test_con_saldo_negativo_dice_cero_y_muestra_el_descubierto(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.AJUSTE_NEGATIVO, "700.00")
        self.solo_empresa(self.armadi)
        self.client.force_login(self.admin)
        self.solo_empresa(self.armadi)
        response = self.client.get(reverse("treasury:inicio"))

        self.assertEqual(response.context["snapshot"]["central_cash_shown"], Decimal("0.00"))
        self.assertEqual(response.context["snapshot"]["central_cash_uncovered"], Decimal("-700.00"))
        self.assertContains(response, "Efectivo erogado descubierto")

    def test_respeta_la_empresa_seleccionada(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.APORTE, "100.00")
        self.mover_caja_fuerte(self.mapogo, MovimientoCajaCentral.Tipo.APORTE, "900.00")
        self.client.force_login(self.admin)
        self.solo_empresa(self.mapogo)

        response = self.client.get(reverse("treasury:inicio"))
        self.assertEqual(response.context["snapshot"]["central_cash_shown"], Decimal("900.00"))


class PantallaGerencialTests(LecturaGerencialBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.periodo = {"fecha_desde": self.hoy.replace(day=1).isoformat(), "fecha_hasta": self.hoy.isoformat()}

    def test_devengado_es_la_vista_por_defecto_con_sus_cuatro_cuadros(self):
        response = self.client.get(reverse("treasury:gerencial"), self.periodo)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["vista"], "devengado")
        self.assertNotIn("snapshot", response.context)
        esperado = build_economic_period_snapshot(
            date_from=self.hoy.replace(day=1), date_to=self.hoy, empresa_ids=[self.armadi.pk, self.mapogo.pk]
        )
        for clave in ("sales_total", "expense_total", "debt_pending_total", "economic_result", "margin_pct"):
            self.assertEqual(response.context["economic_snapshot"][clave], esperado[clave])
        for cuadro in ("Ventas del período", "Gastos del período", "Deuda pendiente sin pagar", "Margen estimado"):
            self.assertContains(response, cuadro)
        self.assertNotContains(response, "Objetivo parametrizado")
        self.assertNotContains(response, "Caja ingresos")

    def test_percibido_muestra_efectivo_y_banco_con_sus_composiciones(self):
        response = self.client.get(reverse("treasury:gerencial"), {**self.periodo, "vista": "percibido"})

        self.assertEqual(response.context["vista"], "percibido")
        self.assertNotIn("economic_snapshot", response.context)
        for cuadro in ("Caja ingresos", "Caja egresos", "Caja neto", "Créditos", "Débitos", "Banco neto"):
            self.assertContains(response, cuadro)
        rango = f"fecha_desde={self.periodo['fecha_desde']}&amp;fecha_hasta={self.periodo['fecha_hasta']}"
        self.assertContains(response, f"{reverse('treasury:bank_movements_list')}?tipo=CREDITO&amp;{rango}")
        self.assertContains(response, f"{reverse('treasury:bank_movements_list')}?tipo=DEBITO&amp;{rango}")
        self.assertContains(response, f"{reverse('treasury:egresos_efectivo')}?{rango}")
        self.assertNotContains(response, "Vencimientos")
        self.assertNotContains(response, "Saldos bancarios")

    def test_por_sucursal_no_muestra_creditos_ni_banco_neto(self):
        response = self.client.get(
            reverse("treasury:gerencial"), {**self.periodo, "vista": "percibido", "sucursal": self.centro.pk}
        )

        self.assertEqual(response.context["sucursales_elegidas"], [self.centro])
        self.assertNotContains(response, "Ingresos bancarios del período")
        self.assertContains(response, "Los créditos bancarios no se separan por sucursal")

    def test_una_vista_desconocida_cae_en_devengado(self):
        response = self.client.get(reverse("treasury:gerencial"), {"vista": "cualquiera"})
        self.assertEqual(response.context["vista"], "devengado")

    def test_la_barra_del_margen_nunca_se_sale_de_cero_a_cien(self):
        response = self.client.get(reverse("treasury:gerencial"), self.periodo)
        self.assertEqual(response.context["barra_gastos"] + response.context["barra_margen"], 100)
        self.assertGreaterEqual(response.context["barra_margen"], 0)

    def test_el_cajero_no_entra(self):
        self.client.force_login(self.cajero)
        self.assertEqual(self.client.get(reverse("treasury:gerencial")).status_code, 403)
        self.assertEqual(self.client.get(reverse("treasury:analisis")).status_code, 403)


class AnalisisYTesoreriaTests(LecturaGerencialBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_el_analisis_conserva_el_detalle_sin_vencimientos_ni_accesos(self):
        response = self.client.get(reverse("treasury:analisis"))

        self.assertEqual(response.status_code, 200)
        for bloque in (
            "Percibido (Situación financiera)",
            "Devengado (Rentabilidad)",
            "Acreditaciones y pendientes",
            "Saldos bancarios",
            "Objetivo parametrizado",
            "Critico (menos de 4 dias)",
        ):
            self.assertContains(response, bloque)
        self.assertNotContains(response, "<h2>Vencimientos</h2>")
        self.assertNotContains(response, "Accesos rapidos")
        self.assertContains(response, reverse("treasury:cuentas_por_pagar_list"))

    def test_tesoreria_muestra_solo_el_saldo_y_los_accesos(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.APORTE, "4200.00")
        response = self.client.get(reverse("treasury:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["saldo_caja_fuerte"], Decimal("4200.00"))
        self.assertEqual(response.context["descubierto"], Decimal("0.00"))
        self.assertContains(response, "Saldo caja fuerte")
        etiquetas = [seccion["label"] for seccion in response.context["sections"]]
        self.assertEqual(
            etiquetas,
            [
                "Disponibilidades",
                "Efectivo Central",
                "Deudas",
                "Pagos",
                "Movimientos",
                "Compromisos especiales",
                "Efectivo",
                "Proveedores",
            ],
        )
        for fuera in ("Vencimientos", "Critico", "Margen estimado", "Banco menos deuda", "Gasto caja"):
            self.assertNotContains(response, fuera)

    def test_tesoreria_no_muestra_el_saldo_en_negativo(self):
        self.mover_caja_fuerte(self.armadi, MovimientoCajaCentral.Tipo.AJUSTE_NEGATIVO, "150.00")
        response = self.client.get(reverse("treasury:dashboard"))

        self.assertEqual(response.context["saldo_caja_fuerte"], Decimal("0.00"))
        self.assertEqual(response.context["descubierto"], Decimal("-150.00"))
        self.assertContains(response, "Efectivo erogado descubierto")

    def test_el_saldo_de_tesoreria_no_cuenta_movimientos_futuros(self):
        register_central_cash_movement(
            empresa=self.armadi,
            tipo=MovimientoCajaCentral.Tipo.APORTE,
            monto=Decimal("999.00"),
            concepto="Aporte con fecha futura",
            fecha=date(self.hoy.year + 1, 1, 1),
            actor=self.admin,
        )
        response = self.client.get(reverse("treasury:dashboard"))
        self.assertEqual(response.context["saldo_caja_fuerte"], Decimal("0.00"))


# --- Etapa 2: seleccion multiple de sucursales -------------------------------

from cashops.services import register_card_sale, register_expense  # noqa: E402
from treasury.services import build_economic_rubro_detail  # noqa: E402
from treasury.tests_egresos_efectivo import DESDE, HASTA, EgresosEfectivoBase  # noqa: E402


class VariasSucursalesBase(EgresosEfectivoBase):
    """Octubre de ARMADI con tres locales (Centro, Norte y Sur) y MAPOGO (Vivre)."""

    def setUp(self):
        super().setUp()
        self.sur = Sucursal.objects.create(codigo="SUR", nombre="Sur", razon_social="ARMADI", empresa=self.armadi)
        self._factura(self.sur, Decimal("70.00"), "A-0002")
        self._factura(self.norte, Decimal("55.00"), "A-0003")
        self._egreso(self.armadi, self.sur, Decimal("45.00"), self.personal, "Sueldo Sur")
        register_card_sale(caja=self.caja, monto=Decimal("900.00"), actor=self.operator)
        self.todas = [self.armadi.pk, self.mapogo.pk]

    def economico(self, **alcance):
        alcance.setdefault("empresa_ids", self.todas)
        return build_economic_period_snapshot(date_from=DESDE, date_to=HASTA, **alcance)

    def financiero(self, **alcance):
        alcance.setdefault("empresa_ids", self.todas)
        return build_financial_period_snapshot(date_from=DESDE, date_to=HASTA, **alcance)


class VariasSucursalesServicioTests(VariasSucursalesBase):
    ECONOMICAS = (
        "sales_total",
        "cash_expense_total",
        "treasury_expense_total",
        "debt_period_total",
        "debt_pending_total",
        "expense_total",
        "economic_result",
    )
    FINANCIERAS = ("cash_income", "cash_expense", "cash_net", "bank_debits", "pending_total", "central_cash_total")

    def test_dos_sucursales_dan_la_suma_de_cada_una(self):
        juntas = self.economico(sucursales=[self.centro, self.norte])
        centro, norte = self.economico(sucursal=self.centro), self.economico(sucursal=self.norte)
        for clave in self.ECONOMICAS:
            self.assertEqual(juntas[clave], centro[clave] + norte[clave], clave)
        # Hay datos de verdad: una factura de 300 en Centro, otra de 55 en Norte
        # y un egreso de Tesoreria de 120 en Norte.
        self.assertEqual(juntas["debt_period_total"], Decimal("355.00"))
        self.assertEqual(juntas["treasury_expense_total"], Decimal("120.00"))
        self.assertEqual(juntas["cash_expense_total"], Decimal("80.00"))

    def test_dos_sucursales_no_son_el_consolidado(self):
        juntas = self.economico(sucursales=[self.centro, self.norte])
        armadi = self.economico(empresa_ids=[self.armadi.pk])
        # Sur queda afuera: su factura de 70 y su egreso de 45.
        self.assertEqual(armadi["expense_total"] - juntas["expense_total"], Decimal("115.00"))

    def test_lo_financiero_tambien_suma_por_sucursal(self):
        juntas = self.financiero(sucursales=[self.centro, self.sur])
        centro, sur = self.financiero(sucursal=self.centro), self.financiero(sucursal=self.sur)
        for clave in self.FINANCIERAS:
            self.assertEqual(juntas[clave], centro[clave] + sur[clave], clave)
        self.assertFalse(juntas["show_bank_credit_cards"])
        self.assertEqual(juntas["central_cash_uncovered"], Decimal("0.00"))
        self.assertEqual(juntas["sucursales"], [self.centro, self.sur])
        self.assertIsNone(juntas["sucursal"])

    def test_una_sola_en_la_lista_es_lo_mismo_que_la_firma_de_siempre(self):
        lista, suelta = self.economico(sucursales=[self.norte]), self.economico(sucursal=self.norte)
        for clave in self.ECONOMICAS:
            self.assertEqual(lista[clave], suelta[clave], clave)
        self.assertEqual(lista["sucursal"], self.norte)
        self.assertTrue(lista["branch_objectives_enabled"])

    def test_seleccion_vacia_es_todas_las_sucursales(self):
        vacia, todas = self.economico(sucursales=[]), self.economico()
        for clave in self.ECONOMICAS:
            self.assertEqual(vacia[clave], todas[clave], clave)
        self.assertIsNone(vacia["sucursales"])
        self.assertTrue(self.financiero(sucursales=[])["show_bank_credit_cards"])

    def test_varias_sucursales_no_habilitan_objetivos_por_local(self):
        self.assertFalse(self.economico(sucursales=[self.centro, self.norte])["branch_objectives_enabled"])

    def test_la_composicion_del_rubro_junta_las_sucursales_elegidas(self):
        detalle = build_economic_rubro_detail(
            rubro_id=self.verdura.pk,
            date_from=DESDE,
            date_to=HASTA,
            sucursales=[self.centro, self.sur],
            empresa_ids=self.todas,
        )
        sucursales = {item["sucursal"] for item in detalle["items"]}
        self.assertEqual(sucursales, {self.centro, self.sur})
        # Factura de 300 y gasto de caja de 80 en Centro, factura de 70 en Sur.
        self.assertEqual(sum(item["amount"] for item in detalle["items"]), Decimal("450.00"))


class VariasSucursalesPantallaTests(VariasSucursalesBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        session = self.client.session
        session["empresa_ids"] = [self.armadi.pk]
        session.save()
        self.periodo = {"fecha_desde": DESDE.isoformat(), "fecha_hasta": HASTA.isoformat()}

    def test_la_lectura_gerencial_acepta_varias_sucursales(self):
        response = self.client.get(
            reverse("treasury:gerencial"), {**self.periodo, "sucursal": [self.centro.pk, self.norte.pk]}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["sucursales_elegidas"], [self.centro, self.norte])
        self.assertEqual(response.context["sucursales_label"], "Centro y Norte")
        esperado = self.economico(sucursales=[self.centro, self.norte], empresa_ids=[self.armadi.pk])
        self.assertEqual(response.context["economic_snapshot"]["expense_total"], esperado["expense_total"])
        self.assertContains(response, f"sucursal={self.centro.pk}&amp;sucursal={self.norte.pk}")

    def test_tildar_todas_es_lo_mismo_que_no_tildar_ninguna(self):
        todas = [self.centro.pk, self.norte.pk, self.sur.pk]
        response = self.client.get(reverse("treasury:gerencial"), {**self.periodo, "sucursal": todas})

        self.assertIsNone(response.context["sucursales_elegidas"])
        self.assertEqual(response.context["sucursales_label"], "Todas las sucursales")
        sin_tildar = self.client.get(reverse("treasury:gerencial"), self.periodo)
        self.assertEqual(
            response.context["economic_snapshot"]["expense_total"],
            sin_tildar.context["economic_snapshot"]["expense_total"],
        )

    def test_una_sucursal_de_otra_empresa_no_se_puede_elegir(self):
        response = self.client.get(reverse("treasury:gerencial"), {**self.periodo, "sucursal": [self.vivre.pk]})

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["sucursales_elegidas"])

    def test_el_analisis_y_las_composiciones_respetan_la_seleccion(self):
        elegidas = {**self.periodo, "sucursal": [self.centro.pk, self.sur.pk]}
        analisis = self.client.get(reverse("treasury:analisis"), elegidas)
        self.assertEqual(analisis.context["snapshot"]["sucursales"], [self.centro, self.sur])
        self.assertNotContains(analisis, "Banco menos deuda pendiente")
        enlace = f"{reverse('treasury:economic_rubro_detail', args=[self.verdura.pk])}?"
        self.assertContains(analisis, enlace)
        self.assertContains(analisis, f"sucursal={self.centro.pk}&amp;sucursal={self.sur.pk}")

        composicion = self.client.get(reverse("treasury:economic_rubro_detail", args=[self.verdura.pk]), elegidas)
        self.assertEqual(composicion.status_code, 200)
        self.assertEqual({item["sucursal"] for item in composicion.context["detail"]["items"]}, {self.centro, self.sur})
        self.assertContains(composicion, "Centro y Sur")
