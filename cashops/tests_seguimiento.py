"""Seguimiento de cajas: que no se ponga lento a medida que se juntan cajas.

En diciembre de 2026 la pantalla mostraba todas las cajas de la historia y hacia
unas cuatro consultas por cada una (dos del saldo esperado, una de los canales
de ingreso y una del usuario que valido). Con un solo worker en produccion,
mientras cargaba dejaba esperando al resto del sistema.

Ahora va de a paginas y la cantidad de consultas no depende de cuantas cajas hay.
"""

from datetime import timedelta
from decimal import Decimal
from unittest import mock
from urllib.parse import quote

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from cashops.models import Caja, MovimientoCaja
from cashops.services import (
    annul_box_movement,
    build_box_sales_breakdown,
    close_box,
    get_income_channel_map,
    open_box,
    register_cash_income,
    register_expense,
    register_general_sale,
    validate_box_cash,
)
from cashops.tests import CashopsTestCase


class SeguimientoTestCase(CashopsTestCase):
    def _abrir(self, dias: int = 0, *, sucursal=None, turno=None, usuario=None) -> Caja:
        """Abre una caja `dias` despues de la fecha base (mas dias = mas arriba en el listado)."""
        return open_box(
            user=usuario or self.operator,
            turno=turno or self.turno_a,
            sucursal=sucursal or self.branch_a,
            fecha_operativa=self.fecha_op + timedelta(days=dias),
            monto_inicial=Decimal("1000.00"),
            actor=self.admin,
        )

    def _cargar(self, caja: Caja) -> None:
        register_cash_income(
            caja=caja, monto=Decimal("300.00"), categoria="Ingreso", creado_por=self.admin, actor=self.admin
        )
        register_general_sale(
            caja=caja,
            monto=Decimal("80.00"),
            tipo_venta=MovimientoCaja.Tipo.VENTA_QR,
            rubro=self.rubro_insumos,
            observacion="QR",
            creado_por=self.admin,
            actor=self.admin,
        )
        register_expense(
            caja=caja,
            monto=Decimal("120.00"),
            rubro_operativo=self.rubro_insumos,
            categoria="Compra",
            observacion="Gasto del turno",
            creado_por=self.admin,
            actor=self.admin,
        )


class SaldoEsperadoSegunMovimientosTests(SeguimientoTestCase):
    """El saldo sumado en memoria tiene que dar lo mismo que el que suma la base."""

    def test_coincide_con_el_saldo_esperado_de_la_base(self):
        caja = self._abrir()
        self._cargar(caja)
        de_mas = register_cash_income(
            caja=caja, monto=Decimal("50.00"), categoria="Ingreso", creado_por=self.admin, actor=self.admin
        )
        annul_box_movement(movement=de_mas, motivo="Cargado de mas", actor=self.admin)

        movimientos = list(caja.movimientos.all())

        # 1000 de apertura + 300 de ingreso - 120 de gasto. El QR no es efectivo y
        # el ingreso anulado no cuenta.
        self.assertEqual(caja.saldo_esperado, Decimal("1180.00"))
        self.assertEqual(caja.saldo_esperado_segun(movimientos), caja.saldo_esperado)

    def test_no_consulta_la_base(self):
        caja = self._abrir()
        self._cargar(caja)
        movimientos = list(caja.movimientos.all())

        with self.assertNumQueries(0):
            caja.saldo_esperado_segun(movimientos)

    def test_caja_sin_movimientos_cargados_da_el_monto_inicial(self):
        caja = self._abrir()

        self.assertEqual(caja.saldo_esperado_segun([]), Decimal("1000.00"))


class ComposicionDeVentasConCanalesDadosTests(SeguimientoTestCase):
    def test_con_los_canales_ya_leidos_no_consulta_y_da_lo_mismo(self):
        caja = self._abrir()
        self._cargar(caja)
        movimientos = list(caja.movimientos.all())
        esperado = build_box_sales_breakdown(movimientos)
        canales = get_income_channel_map()

        with self.assertNumQueries(0):
            resultado = build_box_sales_breakdown(movimientos, channel_map=canales)

        self.assertEqual(resultado["total"], esperado["total"])
        self.assertEqual(resultado["groups"], esperado["groups"])


class SeguimientoConsultasTests(SeguimientoTestCase):
    def _consultas_del_listado(self) -> int:
        with CaptureQueriesContext(connection) as consultas:
            respuesta = self.client.get(reverse("cashops:box_tracking"))
        self.assertEqual(respuesta.status_code, 200)
        return len(consultas)

    def test_las_consultas_no_crecen_con_la_cantidad_de_cajas(self):
        self.client.force_login(self.admin)
        primera = self._abrir(0)
        self._cargar(primera)
        # La primera visita guarda el contexto de empresas en la sesion: no se mide.
        self._consultas_del_listado()
        con_una = self._consultas_del_listado()

        # Seis cajas mas, en todos los estados que muestra la pantalla: abierta
        # con carga, cerrada pendiente de validar y cerrada ya validada.
        for dias in range(1, 7):
            caja = self._abrir(dias)
            self._cargar(caja)
            if dias % 3:
                close_box(caja=caja, saldo_fisico=Decimal("1180.00"), cerrado_por=self.admin, actor=self.admin)
            if dias % 3 == 2:
                validate_box_cash(caja=caja, actor=self.admin)
        con_siete = self._consultas_del_listado()

        self.assertEqual(con_siete, con_una)

    def test_muestra_el_mismo_saldo_y_las_mismas_ventas_que_antes(self):
        self.client.force_login(self.admin)
        caja = self._abrir()
        self._cargar(caja)

        respuesta = self.client.get(reverse("cashops:box_tracking"))

        fila = respuesta.context["rows"][0]
        self.assertEqual(fila["box"].pk, caja.pk)
        self.assertEqual(fila["saldo_esperado"], Decimal("1180.00"))
        self.assertEqual(fila["saldo_esperado"], caja.saldo_esperado)
        self.assertEqual(fila["sales_breakdown"]["total"], Decimal("380.00"))
        self.assertEqual(fila["follow_up"]["label"], "Carga en curso")

    def test_caja_validada_muestra_quien_la_valido(self):
        self.client.force_login(self.admin)
        caja = self._abrir()
        self._cargar(caja)
        close_box(caja=caja, saldo_fisico=Decimal("1180.00"), cerrado_por=self.admin, actor=self.admin)
        validate_box_cash(caja=caja, actor=self.admin)

        respuesta = self.client.get(reverse("cashops:box_tracking"))

        self.assertContains(respuesta, "Efectivo validado")
        self.assertContains(respuesta, f"validado por {self.admin}")


@mock.patch("cashops.views.CAJAS_POR_PAGINA", 2)
class SeguimientoPaginadoTests(SeguimientoTestCase):
    def setUp(self):
        super().setUp()
        # La mas nueva queda arriba: tercera, segunda, primera.
        self.primera = self._abrir(0)
        self.segunda = self._abrir(1)
        self.tercera = self._abrir(2)
        self.url = reverse("cashops:box_tracking")
        self.client.force_login(self.admin)

    def _ids(self, respuesta) -> list[int]:
        return [fila["box"].pk for fila in respuesta.context["rows"]]

    def test_la_primera_pagina_trae_las_mas_nuevas(self):
        respuesta = self.client.get(self.url)

        self.assertEqual(self._ids(respuesta), [self.tercera.pk, self.segunda.pk])
        self.assertNotContains(respuesta, f"Caja #{self.primera.pk}")

    def test_cuenta_todas_las_cajas_no_solo_las_de_la_pagina(self):
        respuesta = self.client.get(self.url)

        self.assertContains(respuesta, "3 cajas encontradas")
        self.assertContains(respuesta, "Pagina 1 de 2 (3 cajas)")

    def test_la_segunda_pagina_trae_el_resto(self):
        respuesta = self.client.get(self.url, {"page": 2})

        self.assertEqual(self._ids(respuesta), [self.primera.pk])
        self.assertContains(respuesta, "Pagina 2 de 2 (3 cajas)")
        self.assertContains(respuesta, "Anterior")
        self.assertNotContains(respuesta, "Siguiente")

    def test_una_pagina_que_no_existe_no_rompe(self):
        pasada = self.client.get(self.url, {"page": 99})
        invalida = self.client.get(self.url, {"page": "abc"})

        self.assertEqual(self._ids(pasada), [self.primera.pk])
        self.assertEqual(self._ids(invalida), [self.tercera.pk, self.segunda.pk])

    def test_siguiente_conserva_los_filtros(self):
        otra = self._abrir(3, sucursal=self.branch_b, turno=self.turno_b, usuario=self.other)

        respuesta = self.client.get(
            self.url,
            {"estado": "abiertas", "sucursal": [self.branch_a.pk, self.branch_b.pk]},
        )

        self.assertEqual(self._ids(respuesta), [otra.pk, self.tercera.pk])
        siguiente = respuesta.context["pagination"]["next_url"]
        self.assertIn("estado=abiertas", siguiente)
        self.assertIn(f"sucursal={self.branch_a.pk}", siguiente)
        self.assertIn(f"sucursal={self.branch_b.pk}", siguiente)
        self.assertIn("page=2", siguiente)
        self.assertEqual(self._ids(self.client.get(self.url + siguiente)), [self.segunda.pk, self.primera.pk])

    def test_el_filtro_achica_la_cuenta_y_saca_el_paginado(self):
        close_box(caja=self.primera, saldo_fisico=Decimal("1000.00"), cerrado_por=self.admin, actor=self.admin)

        respuesta = self.client.get(self.url, {"estado": "cerradas"})

        self.assertEqual(self._ids(respuesta), [self.primera.pk])
        self.assertContains(respuesta, "1 caja encontrada")
        self.assertIsNone(respuesta.context["pagination"])
        self.assertNotContains(respuesta, "Siguiente")

    def test_editar_vuelve_a_la_misma_pagina(self):
        respuesta = self.client.get(self.url, {"page": 2})

        vuelta = quote(f"{self.url}?page=2", safe="")
        self.assertContains(respuesta, f"{reverse('cashops:box_edit', args=[self.primera.pk])}?next={vuelta}")

    def test_el_cajero_solo_cuenta_sus_cajas(self):
        self._abrir(3, sucursal=self.branch_b, turno=self.turno_b, usuario=self.other)
        self.client.force_login(self.operator)

        respuesta = self.client.get(self.url)

        self.assertContains(respuesta, "3 cajas encontradas")
        self.assertEqual(self._ids(respuesta), [self.tercera.pk, self.segunda.pk])
