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
        efectivo = reverse("treasury:composicion_efectivo")
        self.assertContains(response, f"{efectivo}?sentido=ingreso&amp;{rango}")
        self.assertContains(response, f"{efectivo}?sentido=egreso&amp;{rango}")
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


# --- Etapa 2: efectivo consolidado (cajas + Tesoreria, sin duplicar) ----------

from cashops.models import MovimientoCaja  # noqa: E402
from cashops.services import register_cash_income  # noqa: E402
from treasury.efectivo_consolidado import (  # noqa: E402
    CAJA_SUCURSAL,
    EGRESO,
    INGRESO,
    TESORERIA,
    leer_efectivo_consolidado,
    totales_efectivo_consolidado,
)


class EfectivoConsolidadoTests(VariasSucursalesBase):
    """Octubre de ARMADI. Cajas: ingreso 1.000 y gasto 80 en Centro. Tesoreria:
    aporte 100.000, pago de factura 300 (Centro), egresos 120 (Norte) y 45 (Sur)."""

    def setUp(self):
        super().setUp()
        register_cash_income(caja=self.caja, monto=Decimal("1000.00"), categoria="Ventas", actor=self.operator)

    def totales(self, **alcance):
        alcance.setdefault("empresa_ids", [self.armadi.pk])
        return totales_efectivo_consolidado(date_from=DESDE, date_to=HASTA, **alcance)

    def leer(self, **alcance):
        alcance.setdefault("empresa_ids", [self.armadi.pk])
        return leer_efectivo_consolidado(date_from=DESDE, date_to=HASTA, **alcance)

    def test_suma_cajas_y_tesoreria(self):
        totales = self.totales()
        self.assertEqual(totales["ingresos_cajas"], Decimal("1000.00"))
        self.assertEqual(totales["ingresos_tesoreria"], Decimal("100000.00"))
        self.assertEqual(totales["egresos_cajas"], Decimal("80.00"))
        self.assertEqual(totales["egresos_tesoreria"], Decimal("465.00"))
        self.assertEqual(totales["ingresos"], Decimal("101000.00"))
        self.assertEqual(totales["egresos"], Decimal("545.00"))
        self.assertEqual(totales["neto"], Decimal("100455.00"))

    def test_lo_que_la_caja_entrega_a_la_caja_fuerte_no_se_cuenta_dos_veces(self):
        antes = self.totales()
        register_central_cash_movement(
            empresa=self.armadi,
            tipo=MovimientoCajaCentral.Tipo.INGRESO_CAJA,
            monto=Decimal("920.00"),
            concepto="Cierre de caja Centro",
            fecha=date(2026, 10, 7),
            sucursal_origen=self.centro,
            actor=self.admin,
        )
        self.assertEqual(self.totales(), antes)
        # El saldo de la caja fuerte si lo recibe: es otra lectura.
        saldo = build_financial_period_snapshot(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])
        self.assertEqual(saldo["central_cash_total"], Decimal("100000.00") - Decimal("465.00") + Decimal("920.00"))

    def mover_con_el_banco(self):
        for tipo, monto in (
            (MovimientoCajaCentral.Tipo.DEPOSITO_BANCO, "5000.00"),
            (MovimientoCajaCentral.Tipo.RETIRO_BANCO, "700.00"),
        ):
            register_central_cash_movement(
                empresa=self.armadi, tipo=tipo, monto=Decimal(monto), concepto="Banco", fecha=date(2026, 10, 9), actor=self.admin
            )

    def test_depositos_y_retiros_del_banco_van_aparte(self):
        antes = self.totales()
        self.assertFalse(antes["hay_banco"])
        self.mover_con_el_banco()
        despues = self.totales()
        # No inflan Caja ingresos ni Caja egresos...
        self.assertEqual(despues["egresos"], antes["egresos"])
        self.assertEqual(despues["ingresos"], antes["ingresos"])
        self.assertEqual(despues["egresos_tesoreria"], antes["egresos_tesoreria"])
        self.assertEqual(despues["depositos_banco"], Decimal("5000.00"))
        self.assertEqual(despues["retiros_banco"], Decimal("700.00"))
        self.assertTrue(despues["hay_banco"])
        # ...pero el neto si los cuenta: es lo que vario el efectivo (arqueo).
        self.assertEqual(despues["neto"] - antes["neto"], Decimal("-4300.00"))
        self.assertEqual(
            despues["neto"],
            despues["ingresos"] - despues["egresos"] - despues["depositos_banco"] + despues["retiros_banco"],
        )

    def test_el_neto_de_tesoreria_coincide_con_lo_que_vario_la_caja_fuerte(self):
        """Sin cajas de por medio, Caja neto es la variacion del saldo de la caja fuerte."""
        self.mover_con_el_banco()
        saldo = build_financial_period_snapshot(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])
        totales = self.totales()
        neto_de_tesoreria = (
            totales["ingresos_tesoreria"] - totales["egresos_tesoreria"] - totales["depositos_banco"] + totales["retiros_banco"]
        )
        self.assertEqual(neto_de_tesoreria, saldo["central_cash_total"])

    def test_la_composicion_muestra_el_banco_solo_en_la_lista_completa(self):
        self.mover_con_el_banco()
        completa = self.leer()
        self.assertTrue(completa["hay_banco"])
        self.assertEqual(completa["total_depositos"], Decimal("5000.00"))
        self.assertEqual(completa["total_retiros"], Decimal("700.00"))
        self.assertEqual(completa["total_egresos"], completa["totales"]["egresos"])
        self.assertEqual(completa["total_ingresos"], completa["totales"]["ingresos"])
        self.assertEqual(sum(1 for m in completa["movimientos"] if m.con_banco), 2)
        self.assertNotIn("Depósito en Banco", {fila["rubro"] for fila in completa["por_rubro"]})
        self.assertEqual(
            sum(fila["egresos"] for fila in completa["por_origen"]), completa["total_egresos"]
        )

        egresos = self.leer(sentido=EGRESO)
        self.assertFalse(egresos["hay_banco"])
        self.assertFalse(any(m.con_banco for m in egresos["movimientos"]))
        self.assertEqual(egresos["total_egresos"], Decimal("545.00"))
        self.assertEqual(egresos["total_depositos"], Decimal("0.00"))
        self.assertFalse(any(m.con_banco for m in self.leer(sentido=INGRESO)["movimientos"]))

    def test_las_transferencias_entre_cajas_no_son_ingreso_ni_egreso(self):
        antes = self.totales()
        MovimientoCaja.objects.create(
            caja=self.caja,
            tipo=MovimientoCaja.Tipo.TRANSFERENCIA_SALIDA,
            sentido=MovimientoCaja.Sentido.EGRESO,
            monto=Decimal("250.00"),
            impacta_saldo_caja=True,
            creado_por=self.operator,
        )
        self.assertEqual(self.totales(), antes)

    def test_la_transferencia_entre_locales_cuenta_solo_al_mirar_un_local(self):
        MovimientoCaja.objects.create(
            caja=self.caja,
            tipo=MovimientoCaja.Tipo.TRANSFERENCIA_SUCURSAL_SALIDA,
            sentido=MovimientoCaja.Sentido.EGRESO,
            monto=Decimal("400.00"),
            impacta_saldo_caja=True,
            creado_por=self.operator,
        )
        self.assertEqual(self.totales()["egresos_cajas"], Decimal("80.00"))
        self.assertEqual(self.totales(sucursales=[self.centro])["egresos_cajas"], Decimal("480.00"))

    def test_por_sucursal_el_pago_de_factura_va_al_local_de_la_factura(self):
        centro = self.totales(sucursales=[self.centro])
        # Pago de la factura de Centro (300) + gasto de su caja (80); el aporte es de la empresa.
        self.assertEqual(centro["egresos"], Decimal("380.00"))
        self.assertEqual(centro["ingresos"], Decimal("1000.00"))
        dos = self.totales(sucursales=[self.centro, self.norte])
        self.assertEqual(dos["egresos"], Decimal("500.00"))

    def test_la_lista_coincide_con_los_totales(self):
        lectura = self.leer()
        self.assertEqual(lectura["total_ingresos"], lectura["totales"]["ingresos"])
        self.assertEqual(lectura["total_egresos"], lectura["totales"]["egresos"])
        por_origen = {fila["origen"]: fila for fila in lectura["por_origen"]}
        self.assertEqual(por_origen["Caja de sucursal"]["egresos"], Decimal("80.00"))
        self.assertEqual(por_origen["Tesorería"]["egresos"], Decimal("465.00"))
        pago = next(m for m in lectura["movimientos"] if m.cuenta_por_pagar_id == self.factura.pk)
        self.assertEqual((pago.origen, pago.sentido, pago.sucursal), (TESORERIA, EGRESO, self.centro))
        self.assertEqual(pago.tercero, "Pare Carrito")
        self.assertEqual(pago.comprobante, "A-0001")
        self.assertEqual(pago.rubro, self.verdura)
        gasto = next(m for m in lectura["movimientos"] if m.origen == CAJA_SUCURSAL and m.sentido == EGRESO)
        self.assertEqual((gasto.importe, gasto.caja_id), (Decimal("80.00"), self.caja.pk))
        # Lo que no es un gasto se agrupa por su clase, no bajo "Sin rubro".
        rubros = {fila["rubro"]: fila for fila in lectura["por_rubro"]}
        self.assertEqual(rubros["Cobro en efectivo"]["ingresos"], Decimal("1000.00"))
        self.assertEqual(rubros["Personal"]["egresos"], Decimal("165.00"))
        self.assertNotIn("Sin rubro", rubros)

    def test_el_filtro_de_sentido_acota_la_lista_y_no_los_totales(self):
        ingresos = self.leer(sentido=INGRESO)
        self.assertTrue(all(m.sentido == INGRESO for m in ingresos["movimientos"]))
        self.assertEqual(ingresos["total_egresos"], Decimal("0.00"))
        self.assertEqual(ingresos["totales"]["egresos"], Decimal("545.00"))

    def test_otra_empresa_no_se_mezcla(self):
        mapogo = self.totales(empresa_ids=[self.mapogo.pk])
        self.assertEqual(mapogo["egresos"], Decimal("999.00"))
        self.assertEqual(mapogo["ingresos"], Decimal("100000.00"))

    def test_la_pantalla_de_percibido_y_su_composicion_dan_lo_mismo(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session["empresa_ids"] = [self.armadi.pk]
        session.save()
        periodo = {"fecha_desde": DESDE.isoformat(), "fecha_hasta": HASTA.isoformat()}

        percibido = self.client.get(reverse("treasury:gerencial"), {**periodo, "vista": "percibido"})
        self.assertEqual(percibido.context["efectivo"]["egresos"], Decimal("545.00"))
        self.assertContains(percibido, "Cajas de sucursales + Tesorería")

        composicion = self.client.get(reverse("treasury:composicion_efectivo"), {**periodo, "sentido": "egreso"})
        self.assertEqual(composicion.status_code, 200)
        self.assertEqual(composicion.context["lectura"]["total_egresos"], Decimal("545.00"))
        self.assertContains(composicion, "Composición de Caja egresos")
        self.assertContains(composicion, "Pare Carrito")
        self.assertContains(composicion, reverse("treasury:egresos_efectivo"))

        # Sin movimientos con el banco no aparece el renglon aparte; con ellos, si.
        self.assertNotContains(percibido, "Depósitos y retiros del banco")
        self.mover_con_el_banco()
        percibido = self.client.get(reverse("treasury:gerencial"), {**periodo, "vista": "percibido"})
        self.assertEqual(percibido.context["efectivo"]["egresos"], Decimal("545.00"))
        self.assertContains(percibido, "Depósitos y retiros del banco")
        self.assertContains(percibido, "Depósitos al banco")
        neto = self.client.get(reverse("treasury:composicion_efectivo"), periodo)
        self.assertContains(neto, "Depósitos y retiros del banco (no son ingreso ni egreso)")
        self.assertContains(neto, "Caja neto del período")
        solo_egresos = self.client.get(reverse("treasury:composicion_efectivo"), {**periodo, "sentido": "egreso"})
        self.assertNotContains(solo_egresos, "Caja neto del período")

    def test_el_cajero_no_ve_la_composicion(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(reverse("treasury:composicion_efectivo")).status_code, 403)


class MovimientosBancariosVariasSucursalesTests(VariasSucursalesBase):
    def test_el_listado_de_banco_acepta_varias_sucursales(self):
        cuenta = create_bank_account(
            nombre="Cuenta ARMADI", banco="Macro", tipo_cuenta="CC", numero_cuenta="222", empresa=self.armadi, actor=self.admin
        )
        for sucursal, monto in ((self.centro, "10.00"), (self.norte, "20.00"), (self.sur, "40.00")):
            create_bank_movement(
                cuenta_bancaria=cuenta,
                tipo=MovimientoBancario.Tipo.DEBITO,
                clase=MovimientoBancario.Clase.OTRO_EGRESO,
                fecha=date(2026, 10, 12),
                monto=Decimal(monto),
                concepto=f"Debito {sucursal.nombre}",
                rubro_operativo=self.personal,
                sucursal_gasto=sucursal,
                periodo_pago=DESDE,
                actor=self.admin,
            )
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("treasury:bank_movements_list"),
            {"tipo": "DEBITO", "fecha_desde": DESDE.isoformat(), "fecha_hasta": HASTA.isoformat(), "sucursal": [self.centro.pk, self.sur.pk]},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Debito Centro")
        self.assertContains(response, "Debito Sur")
        self.assertNotContains(response, "Debito Norte")
        self.assertContains(response, "Sucursales: Centro y Sur")


# --- Etapa 2: composiciones de Devengado --------------------------------------

from treasury.composicion_devengado import leer_gastos_del_periodo, leer_ventas_del_periodo  # noqa: E402


class ComposicionDevengadoTests(VariasSucursalesBase):
    """La lista de cada composicion tiene que dar lo mismo que su cuadro."""

    def alcances(self):
        return (
            {"empresa_ids": self.todas},
            {"empresa_ids": [self.armadi.pk]},
            {"empresa_ids": self.todas, "sucursales": [self.centro]},
            {"empresa_ids": self.todas, "sucursales": [self.centro, self.norte]},
        )

    def test_los_gastos_coinciden_con_el_cuadro_en_todos_los_alcances(self):
        for alcance in self.alcances():
            cuadro = build_economic_period_snapshot(date_from=DESDE, date_to=HASTA, **alcance)
            lectura = leer_gastos_del_periodo(date_from=DESDE, date_to=HASTA, **alcance)
            self.assertEqual(lectura["total"], cuadro["expense_consolidated"], alcance)
            self.assertEqual(sum(g["total"] for g in lectura["por_rubro"]), lectura["total"], alcance)
            self.assertEqual(sum(g["total"] for g in lectura["por_origen"]), lectura["total"], alcance)
        # Hay datos de verdad: ARMADI tiene facturas, egresos de Tesoreria y un gasto de caja.
        self.assertGreater(cuadro["expense_consolidated"], Decimal("0.00"))

    def test_la_deuda_pendiente_coincide_con_el_cuadro(self):
        for alcance in self.alcances():
            cuadro = build_economic_period_snapshot(date_from=DESDE, date_to=HASTA, **alcance)
            lectura = leer_gastos_del_periodo(date_from=DESDE, date_to=HASTA, solo_pendientes=True, **alcance)
            self.assertEqual(lectura["total"], cuadro["debt_pending_total"], alcance)
        # La factura de Centro (300) esta pagada: quedan las de Sur (70) y Norte (55).
        armadi = leer_gastos_del_periodo(
            date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk], solo_pendientes=True
        )
        self.assertEqual(armadi["total"], Decimal("125.00"))
        self.assertEqual({fila.comprobante for fila in armadi["filas"]}, {"A-0002", "A-0003"})

    def test_las_ventas_coinciden_con_el_cuadro(self):
        for alcance in self.alcances():
            cuadro = build_economic_period_snapshot(date_from=DESDE, date_to=HASTA, **alcance)
            lectura = leer_ventas_del_periodo(date_from=DESDE, date_to=HASTA, **alcance)
            self.assertEqual(lectura["total"], cuadro["sales_consolidated"], alcance)
        armadi = leer_ventas_del_periodo(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])
        self.assertEqual(armadi["total"], Decimal("900.00"))
        self.assertEqual(armadi["filas"][0].caja_id, self.caja.pk)

    def test_cada_gasto_trae_los_datos_del_pago(self):
        lectura = leer_gastos_del_periodo(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])
        por_comprobante = {fila.comprobante: fila for fila in lectura["filas"]}

        pagada = por_comprobante["A-0001"]
        self.assertEqual(pagada.estado_pago, "Pagada")
        self.assertEqual(pagada.fecha_pago, date(2026, 10, 5))
        self.assertEqual((pagada.origen_fondos, pagada.medio_pago), ("Tesorería", "Efectivo"))
        self.assertEqual((pagada.proveedor, pagada.rubro, pagada.sucursal), ("Pare Carrito", "Verdura", self.centro))

        pendiente = por_comprobante["A-0002"]
        self.assertIsNone(pendiente.fecha_pago)
        self.assertEqual(pendiente.origen_fondos, "Sin pagar")

        de_caja = next(fila for fila in lectura["filas"] if fila.caja_id == self.caja.pk)
        self.assertEqual((de_caja.origen_fondos, de_caja.importe), ("Caja de sucursal", Decimal("80.00")))
        origenes = {grupo["nombre"]: grupo["total"] for grupo in lectura["por_origen"]}
        # Egresos de Tesoreria (120 y 45) y la factura pagada en efectivo (300).
        self.assertEqual(origenes["Tesorería"], Decimal("465.00"))
        self.assertEqual(origenes["Sin pagar"], Decimal("125.00"))

    def test_el_gasto_muestra_el_grupo_del_rubro_y_su_subtotal(self):
        from cashops.models import GrupoRubro

        sin_grupos = leer_gastos_del_periodo(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])
        self.assertEqual(sin_grupos["por_grupo"], [])

        materia_prima = GrupoRubro.objects.create(nombre="MATERIA PRIMA")
        self.verdura.grupo = materia_prima
        self.verdura.save()
        lectura = leer_gastos_del_periodo(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])

        factura = next(fila for fila in lectura["filas"] if fila.comprobante == "A-0001")
        self.assertEqual((factura.grupo, factura.rubro), ("MATERIA PRIMA", "Verdura"))
        grupos = {grupo["nombre"]: grupo["total"] for grupo in lectura["por_grupo"]}
        # Verdura: facturas de 300, 70 y 55 y el gasto de caja de 80. Personal no tiene grupo.
        self.assertEqual(grupos["MATERIA PRIMA"], Decimal("505.00"))
        self.assertEqual(grupos["Personal"], Decimal("165.00"))
        self.assertEqual(sum(grupos.values()), lectura["total"])

    def test_las_pantallas_abren_y_el_cuadro_lleva_a_cada_una(self):
        self.client.force_login(self.admin)
        periodo = {"fecha_desde": DESDE.isoformat(), "fecha_hasta": HASTA.isoformat()}
        rango = f"fecha_desde={DESDE.isoformat()}&amp;fecha_hasta={HASTA.isoformat()}"

        devengado = self.client.get(reverse("treasury:gerencial"), periodo)
        self.assertContains(devengado, f"{reverse('treasury:composicion_ventas')}?{rango}")
        self.assertContains(devengado, f"{reverse('treasury:composicion_gastos')}?{rango}")
        self.assertContains(devengado, f"{reverse('treasury:composicion_gastos')}?pendientes=1&amp;{rango}")

        gastos = self.client.get(reverse("treasury:composicion_gastos"), periodo)
        self.assertContains(gastos, "Composición de Gastos del período")
        self.assertContains(gastos, "Pare Carrito")
        self.assertContains(gastos, "Origen de los fondos")
        self.assertEqual(gastos.context["lectura"]["total"], devengado.context["economic_snapshot"]["expense_consolidated"])

        deuda = self.client.get(reverse("treasury:composicion_gastos"), {**periodo, "pendientes": "1"})
        self.assertContains(deuda, "Composición de Deuda pendiente sin pagar")
        self.assertNotContains(deuda, "A-0001")

        ventas = self.client.get(reverse("treasury:composicion_ventas"), periodo)
        self.assertContains(ventas, "Composición de Ventas del período")
        self.assertEqual(ventas.context["lectura"]["total"], devengado.context["economic_snapshot"]["sales_consolidated"])

    def test_el_cajero_no_ve_las_composiciones(self):
        self.client.force_login(self.operator)
        for nombre in ("treasury:composicion_gastos", "treasury:composicion_ventas"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 403)


# --- Etapa 2: libro de ingresos y egresos en Tesoreria ------------------------

from treasury.libro_tesoreria import leer_libro_tesoreria  # noqa: E402


class LibroTesoreriaTests(VariasSucursalesBase):
    """ARMADI en octubre: aporte 100.000 (dia 1), pago de factura 300 (dia 5) y
    egresos de 120 y 45 (dia 6)."""

    def leer(self, **alcance):
        alcance.setdefault("empresa_ids", [self.armadi.pk])
        alcance.setdefault("date_from", DESDE)
        alcance.setdefault("date_to", HASTA)
        return leer_libro_tesoreria(**alcance)

    def test_totales_y_saldo_acumulado(self):
        libro = self.leer()

        self.assertEqual(libro["total_ingresos"], Decimal("100000.00"))
        self.assertEqual(libro["total_egresos"], Decimal("465.00"))
        self.assertEqual(libro["neto"], Decimal("99535.00"))
        self.assertEqual(libro["saldo_anterior"], Decimal("0.00"))
        self.assertEqual([r.saldo for r in libro["renglones"]][0], Decimal("100000.00"))
        self.assertEqual(libro["renglones"][-1].saldo, Decimal("99535.00"))
        # El saldo de cierre del libro es el saldo real de la caja fuerte.
        real = build_financial_period_snapshot(date_from=DESDE, date_to=HASTA, empresa_ids=[self.armadi.pk])
        self.assertEqual(libro["saldo_final"], real["central_cash_total"])

    def test_el_saldo_anterior_arrastra_lo_de_antes_del_periodo(self):
        libro = self.leer(date_from=date(2026, 10, 6))

        self.assertEqual(libro["saldo_anterior"], Decimal("99700.00"))
        self.assertEqual(libro["total_egresos"], Decimal("165.00"))
        self.assertEqual(libro["saldo_final"], Decimal("99535.00"))

    def test_cada_renglon_trae_sucursal_rubro_y_proveedor(self):
        pago = next(r for r in self.leer()["renglones"] if r.cuenta_por_pagar_id == self.factura.pk)

        self.assertEqual((pago.sucursal, pago.rubro, pago.tercero), (self.centro, "Verdura", "Pare Carrito"))
        self.assertEqual((pago.ingreso, pago.egreso), (None, Decimal("300.00")))

    def test_con_sucursales_el_acumulado_arranca_en_cero(self):
        libro = self.leer(sucursales=[self.centro, self.norte])

        self.assertTrue(libro["por_sucursal"])
        self.assertEqual(libro["total_ingresos"], Decimal("0.00"))
        self.assertEqual(libro["total_egresos"], Decimal("420.00"))
        self.assertEqual(libro["saldo_final"], Decimal("-420.00"))

    def test_un_movimiento_anulado_no_figura(self):
        MovimientoCajaCentral.objects.filter(concepto="Sueldo Sur").update(estado=MovimientoCajaCentral.Estado.ANULADO)

        self.assertEqual(self.leer()["total_egresos"], Decimal("420.00"))

    def test_la_pantalla_muestra_el_libro_y_el_filtro_no_cambia_el_saldo(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session["empresa_ids"] = [self.armadi.pk]
        session.save()
        url = reverse("treasury:dashboard")

        completo = self.client.get(url, {"fecha_desde": DESDE.isoformat(), "fecha_hasta": HASTA.isoformat()})
        self.assertContains(completo, "Ingresos y egresos de caja fuerte")
        self.assertContains(completo, "Saldo acumulado")
        self.assertContains(completo, "Proveedor / beneficiario")
        self.assertContains(completo, "Neto del período (ingresos menos egresos)")
        self.assertContains(completo, "Pare Carrito")
        self.assertEqual(completo.context["libro"]["neto"], Decimal("99535.00"))

        filtrado = self.client.get(
            url, {"fecha_desde": "2026-10-06", "fecha_hasta": "2026-10-06", "sucursal": [self.norte.pk]}
        )
        self.assertEqual(filtrado.context["libro"]["total_egresos"], Decimal("120.00"))
        self.assertNotContains(filtrado, "Pare Carrito")
        # El saldo de arriba es el de hoy para la empresa: no depende del filtro.
        self.assertEqual(filtrado.context["saldo_caja_fuerte"], completo.context["saldo_caja_fuerte"])
        self.assertEqual(filtrado.context["saldo_caja_fuerte"], Decimal("99535.00"))
