"""Aviso de vencimiento del servicio: cuando sale, con que tono y quien lo ve.

El servicio vence el 9 de cada mes. Es un cartel de presentacion, sin reglas de
dinero. Lo que si se puede romper en silencio y por eso se fija aca:

1. La ventana: aparece cuando faltan 7 dias (el 2), se pone rojo cuando faltan 3
   (el 6), y pasado el 9 cambia a "se encuentra vencido" si el mes no figura
   pagado. Un error de un dia en el calculo no lo nota nadie hasta que el cartel
   sale un dia de mas o de menos frente al cliente.
2. Que el aviso del 2 al 9 lo vea solo el administrador: si le aparece a un
   operador se alarma a gente que no decide el pago.
3. Que el texto no diga cosas falsas ("Quedan 1 dias", un mes en mayuscula) ni
   cosas que no van (nombres propios, "base de datos", voseo).
"""
from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from cashops.models import Empresa
from core.service_notice import build_service_notice, proximo_vencimiento
from users.models import Role

User = get_user_model()
MARCA = "data-service-notice"


def _con_fecha(hoy):
    """Fija la fecha de hoy que ve el aviso, sin tocar el resto del sistema."""
    return mock.patch("core.service_notice.timezone.localdate", return_value=hoy)


def _registrar_pago(mes, **otros):
    """Deja registrado en la configuracion el ultimo mes pagado (y otros campos, si se piden)."""
    from core.models import ConfiguracionSistema

    configuracion = ConfiguracionSistema.cargar()
    configuracion.mes_pagado = mes
    for campo, valor in otros.items():
        setattr(configuracion, campo, valor)
    configuracion.save()
    return configuracion


class VentanaDelAvisoTests(SimpleTestCase):
    def _aviso(self, hoy, dia=9):
        return build_service_notice(hoy=hoy, dia_vencimiento=dia)

    def test_faltando_mas_de_siete_dias_no_hay_cartel(self):
        self.assertIsNone(self._aviso(date(2026, 9, 1)))

    def test_el_dia_2_arranca_en_advertencia(self):
        aviso = self._aviso(date(2026, 9, 2))
        self.assertEqual(aviso["nivel"], "warning")
        self.assertEqual(aviso["dias"], 7)
        self.assertEqual(
            aviso["texto"],
            "El servicio de alojamiento de Gerayse vence el 9 de septiembre de 2026. Quedan 7 días. "
            "Para evitar la interrupción del sistema, regularice el saldo del mes antes de esa fecha.",
        )

    def test_el_dia_5_sigue_en_advertencia(self):
        aviso = self._aviso(date(2026, 9, 5))
        self.assertEqual(aviso["nivel"], "warning")
        self.assertIn("Quedan 4 días", aviso["texto"])

    def test_el_dia_6_se_pone_rojo(self):
        aviso = self._aviso(date(2026, 9, 6))
        self.assertEqual(aviso["nivel"], "danger")
        self.assertIn("Quedan 3 días", aviso["texto"])

    def test_un_solo_dia_va_en_singular(self):
        self.assertIn("Queda 1 día.", self._aviso(date(2026, 9, 8))["texto"])

    def test_el_dia_del_vencimiento_es_rojo_y_dice_hoy(self):
        aviso = self._aviso(date(2026, 9, 9))
        self.assertEqual(aviso["nivel"], "danger")
        self.assertEqual(aviso["dias"], 0)
        self.assertIn("vence hoy, 9 de septiembre de 2026", aviso["texto"])
        self.assertIn("regularice el saldo del mes", aviso["texto"])

    def test_pasado_el_vencimiento_desaparece_hasta_el_mes_siguiente(self):
        self.assertIsNone(self._aviso(date(2026, 9, 10)))
        self.assertIsNone(self._aviso(date(2026, 9, 25)))
        self.assertIsNone(self._aviso(date(2026, 10, 1)))
        self.assertEqual(self._aviso(date(2026, 10, 2))["vence"], date(2026, 10, 9))

    def test_vuelve_todos_los_meses_con_la_fecha_del_mes(self):
        self.assertIn("vence el 9 de octubre de 2026", self._aviso(date(2026, 10, 4))["texto"])
        self.assertIn("vence el 9 de enero de 2027", self._aviso(date(2027, 1, 3))["texto"])

    def test_cruce_de_anio(self):
        self.assertEqual(proximo_vencimiento(date(2026, 12, 31), 9), date(2027, 1, 9))
        self.assertIsNone(self._aviso(date(2026, 12, 31)))

    def test_un_dia_que_el_mes_no_tiene_se_corre_al_ultimo_dia(self):
        # Vencimiento "el 31": en febrero cae el 28.
        self.assertEqual(proximo_vencimiento(date(2027, 2, 10), 31), date(2027, 2, 28))
        aviso = self._aviso(date(2027, 2, 25), dia=31)
        self.assertEqual(aviso["nivel"], "danger")
        self.assertIn("vence el 28 de febrero de 2027", aviso["texto"])

    def test_dia_cero_o_invalido_apaga_el_cartel(self):
        for dia in (0, -1, 32, "nueve", "  "):
            self.assertIsNone(self._aviso(date(2026, 9, 5), dia=dia), dia)

    def test_es_un_aviso_formal_sin_nombres_ni_amenazas_sobre_los_datos(self):
        for hoy in (date(2026, 9, 2), date(2026, 9, 5), date(2026, 9, 6), date(2026, 9, 8), date(2026, 9, 9)):
            texto = self._aviso(hoy)["texto"].lower()
            self.assertNotIn("base de datos", texto, hoy)
            self.assertNotIn("mateo", texto, hoy)
            self.assertNotIn("coordiná", texto, hoy)  # trato de usted, no voseo
            self.assertNotIn("venció", texto, hoy)    # nunca se afirma que vencio
            self.assertIn("regularice", texto, hoy)


class QuienVeElAvisoTests(TestCase):
    def setUp(self):
        admin_rol = Role.objects.create(code="ADMIN", name="Administrador")
        operador_rol = Role.objects.create(code="OPERADOR", name="Operador")
        self.empresa = Empresa.objects.create(nombre="Empresa Aviso SA")
        self.admin = User.objects.create_user(username="admin_aviso", password="test", role=admin_rol)
        self.operador = User.objects.create_user(username="oper_aviso", password="test", role=operador_rol)
        for usuario in (self.admin, self.operador):
            usuario.empresas_permitidas.set([self.empresa])
        # agosto pagado: en septiembre se ve el aviso del mes, no el de vencido
        _registrar_pago(date(2026, 8, 1))

    def _html(self, url_name):
        respuesta = self.client.get(reverse(url_name))
        self.assertEqual(respuesta.status_code, 200, url_name)
        return respuesta.content.decode()

    def test_el_administrador_lo_ve_en_cajas_y_en_tesoreria(self):
        self.client.force_login(self.admin)
        with _con_fecha(date(2026, 9, 3)):
            for url_name in ("cashops:dashboard", "treasury:dashboard"):
                html = self._html(url_name)
                self.assertIn(MARCA, html, url_name)
                self.assertIn("service-notice--warning", html, url_name)
                self.assertIn("Quedan 6 días", html, url_name)
                self.assertIn("regularice el saldo del mes", html, url_name)

    def test_en_los_ultimos_tres_dias_sale_en_rojo(self):
        self.client.force_login(self.admin)
        with _con_fecha(date(2026, 9, 7)):
            html = self._html("cashops:dashboard")
        self.assertIn("service-notice--danger", html)
        self.assertIn("Quedan 2 días", html)

    def test_fuera_de_la_ventana_y_con_el_mes_pagado_no_lo_ve_ni_el_administrador(self):
        _registrar_pago(date(2026, 9, 1))
        self.client.force_login(self.admin)
        with _con_fecha(date(2026, 9, 15)):
            self.assertNotIn(MARCA, self._html("cashops:dashboard"))

    def test_un_superusuario_sin_rol_tambien_lo_ve(self):
        root = User.objects.create_superuser(username="root_aviso", password="test", email="root@example.com")
        root.empresas_permitidas.set([self.empresa])
        self.client.force_login(root)
        with _con_fecha(date(2026, 9, 3)):
            self.assertIn(MARCA, self._html("cashops:dashboard"))

    def test_un_operador_no_lo_ve(self):
        self.client.force_login(self.operador)
        with _con_fecha(date(2026, 9, 3)):
            self.assertNotIn(MARCA, self._html("cashops:dashboard"))

    def test_la_pantalla_publica_no_lo_muestra(self):
        with _con_fecha(date(2026, 9, 3)):
            self.assertNotIn(MARCA, self._html("home"))

    def test_se_puede_apagar_por_entorno(self):
        self.client.force_login(self.admin)
        with _con_fecha(date(2026, 9, 3)), override_settings(SERVICE_NOTICE_DUE_DAY=0):
            self.assertNotIn(MARCA, self._html("cashops:dashboard"))


class InterruptorDesdeElAdminTests(TestCase):
    """El superusuario apaga y prende el aviso desde /admin/ sin tocar variables de entorno."""

    def setUp(self):
        from core.models import ConfiguracionSistema

        self.Config = ConfiguracionSistema
        admin_rol = Role.objects.create(code="ADMIN", name="Administrador")
        self.empresa = Empresa.objects.create(nombre="Empresa Interruptor SA")
        self.admin = User.objects.create_user(username="admin_sw", password="test", role=admin_rol)
        self.admin.empresas_permitidas.set([self.empresa])
        self.root = User.objects.create_superuser(username="root_sw", password="test", email="r@example.com")

    def _ve_el_cartel(self):
        self.client.force_login(self.admin)
        with _con_fecha(date(2026, 10, 2)):
            return MARCA in self.client.get(reverse("cashops:dashboard")).content.decode()

    def test_por_defecto_esta_activo(self):
        self.assertTrue(self.Config.cargar().aviso_vencimiento_activo)
        self.assertTrue(self._ve_el_cartel())

    def test_leer_el_interruptor_no_crea_la_fila(self):
        self.assertTrue(self._ve_el_cartel())
        self.assertEqual(self.Config.objects.count(), 0)

    def test_destildado_no_lo_ve_ningun_administrador(self):
        self.Config.objects.update_or_create(pk=1, defaults={"aviso_vencimiento_activo": False})
        self.assertFalse(self._ve_el_cartel())

    def test_volver_a_tildar_lo_reactiva(self):
        self.Config.objects.update_or_create(pk=1, defaults={"aviso_vencimiento_activo": False})
        self.Config.objects.filter(pk=1).update(aviso_vencimiento_activo=True)
        self.assertTrue(self._ve_el_cartel())

    def test_es_singleton(self):
        self.Config.objects.create(aviso_vencimiento_activo=False)
        self.Config.objects.create(aviso_vencimiento_activo=True)
        self.assertEqual(self.Config.objects.count(), 1)

    def test_fuera_de_la_ventana_consulta_la_configuracion_una_sola_vez(self):
        # Desde el interruptor de servicio vencido la fila se lee en cada pedido
        # (puede estar tildado cualquier dia), pero es UNA consulta por pk.
        _registrar_pago(date(2026, 10, 1))
        self.client.force_login(self.admin)
        with _con_fecha(date(2026, 10, 15)):
            self.client.get(reverse("cashops:dashboard"))  # calienta sesion y contexto
            with self.assertNumQueries(1):
                from core.service_notice import service_notice_for

                self.assertIsNone(service_notice_for(self.admin))

    def test_el_superusuario_edita_la_configuracion_en_el_admin(self):
        self.client.force_login(self.root)
        url = reverse("admin:core_configuracionsistema_changelist")
        respuesta = self.client.get(url)  # sin fila todavia: la crea y manda a editarla
        self.assertRedirects(respuesta, reverse("admin:core_configuracionsistema_change", args=[1]))
        self.assertEqual(self.client.get(respuesta.url).status_code, 200)
        cambio = reverse("admin:core_configuracionsistema_change", args=[1])
        self.assertEqual(self.client.post(cambio, {}).status_code, 302)  # sin el campo = destildado
        self.assertFalse(self.Config.objects.get(pk=1).aviso_vencimiento_activo)

    def test_un_administrador_de_negocio_no_entra_a_la_configuracion(self):
        staff_no_super = User.objects.create_user(
            username="staff_sw", password="test", is_staff=True, role=self.admin.role
        )
        self.client.force_login(staff_no_super)
        url = reverse("admin:core_configuracionsistema_changelist")
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_no_se_puede_borrar_ni_agregar_otra_fila_desde_el_admin(self):
        self.Config.cargar()
        self.client.force_login(self.root)
        self.assertEqual(self.client.get(reverse("admin:core_configuracionsistema_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:core_configuracionsistema_delete", args=[1])).status_code, 403)


class ServicioVencidoTests(TestCase):
    """Interruptor "Servicio vencido" (09/11/2026): el superusuario lo tilda y el cartel sale
    en rojo todos los dias hasta que lo destilde. Aca noviembre figura pagado, para mirar el
    tilde solo; el vencido por mes impago esta en ``VencidoPorMesImpagoTests``. Lo que se fija:

    1. Que salga cualquier dia y le gane al aviso mensual, aunque este apagado por entorno o
       por el admin (es una decision explicita de quien cobra).
    2. Que lo vea la administracion del cliente (lectura de tesoreria), que con el aviso
       mensual no lo veia, y que NO lo vean los cajeros.
    3. Que el texto siga siendo formal, sin fecha (no puede decir un mes equivocado) y sin
       hablar de los datos.
    """

    def setUp(self):
        from core.models import ConfiguracionSistema
        from users.models import PermissionModule, RolePermission

        self.Config = ConfiguracionSistema
        self.empresa = Empresa.objects.create(nombre="Empresa Vencida SA")
        admin_rol = Role.objects.create(code="ADMIN", name="Administrador")
        tesoreria_rol = Role.objects.create(code="TESORERIA", name="Tesoreria")
        RolePermission.objects.create(
            role=tesoreria_rol, module=PermissionModule.TREASURY, can_read=True, can_write=True
        )
        cajero_rol = Role.objects.create(code="OPERADOR", name="Operador")
        self.admin = User.objects.create_user(username="admin_venc", password="test", role=admin_rol)
        self.tesoreria = User.objects.create_user(username="teso_venc", password="test", role=tesoreria_rol)
        self.cajero = User.objects.create_user(username="caja_venc", password="test", role=cajero_rol)
        for usuario in (self.admin, self.tesoreria, self.cajero):
            usuario.empresas_permitidas.set([self.empresa])
        _registrar_pago(date(2026, 11, 1))

    def _marcar_vencido(self, vencido=True):
        configuracion = self.Config.cargar()
        configuracion.servicio_vencido = vencido
        configuracion.save()

    def _html(self, usuario, url_name="cashops:dashboard", hoy=date(2026, 11, 15)):
        self.client.force_login(usuario)
        with _con_fecha(hoy):
            respuesta = self.client.get(reverse(url_name))
        self.assertEqual(respuesta.status_code, 200, url_name)
        return respuesta.content.decode()

    def test_por_defecto_el_servicio_esta_al_dia(self):
        self.assertFalse(self.Config.cargar().servicio_vencido)
        self.assertNotIn(MARCA, self._html(self.admin))

    def test_tildado_sale_en_rojo_pasado_el_9(self):
        self._marcar_vencido()
        for url_name in ("cashops:dashboard", "treasury:dashboard"):
            html = self._html(self.admin, url_name)
            self.assertIn(MARCA, html, url_name)
            self.assertIn("service-notice--danger", html, url_name)
            self.assertIn("se encuentra vencido", html, url_name)

    def test_lo_ve_tesoreria_pero_no_el_cajero(self):
        self._marcar_vencido()
        html = self._html(self.tesoreria, "treasury:dashboard")
        self.assertIn(MARCA, html)
        self.assertIn("se encuentra vencido", html)
        self.assertNotIn(MARCA, self._html(self.cajero))

    def test_sin_tildar_tesoreria_sigue_sin_ver_el_aviso_mensual(self):
        self.assertNotIn(MARCA, self._html(self.tesoreria, "treasury:dashboard", hoy=date(2026, 11, 7)))

    def test_le_gana_al_aviso_mensual_dentro_de_la_ventana(self):
        self._marcar_vencido()
        html = self._html(self.admin, hoy=date(2026, 11, 3))
        self.assertIn("se encuentra vencido", html)
        self.assertNotIn("Quedan", html)

    def test_sale_aunque_el_aviso_mensual_este_apagado(self):
        configuracion = self.Config.cargar()
        configuracion.aviso_vencimiento_activo = False
        configuracion.servicio_vencido = True
        configuracion.save()
        with override_settings(SERVICE_NOTICE_DUE_DAY=0):
            self.assertIn("se encuentra vencido", self._html(self.admin))

    def test_destildado_vuelve_a_la_normalidad(self):
        self._marcar_vencido()
        self._marcar_vencido(False)
        self.assertNotIn(MARCA, self._html(self.admin))
        self.assertNotIn(MARCA, self._html(self.tesoreria, "treasury:dashboard"))

    def test_es_un_aviso_formal_sin_fecha_ni_amenazas_sobre_los_datos(self):
        from core.service_notice import build_overdue_notice

        aviso = build_overdue_notice()
        texto = aviso["texto"].lower()
        self.assertEqual(aviso["nivel"], "danger")
        self.assertEqual(
            aviso["texto"], "El servicio de alojamiento de Gerayse se encuentra vencido."
        )
        self.assertNotIn("base de datos", texto)
        self.assertNotIn("datos", texto)
        self.assertNotIn("mateo", texto)
        for mes in ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                    "septiembre", "octubre", "noviembre", "diciembre"):
            self.assertNotIn(mes, texto)

    def test_no_bloquea_nada(self):
        self._marcar_vencido()
        self.assertEqual(self.client.get(reverse("treasury:dashboard")).status_code, 302)  # sin login, igual que siempre
        html = self._html(self.tesoreria, "treasury:dashboard")
        self.assertIn(MARCA, html)

    def test_el_superusuario_lo_tilda_desde_el_admin(self):
        root = User.objects.create_superuser(username="root_venc", password="test", email="rv@example.com")
        self.client.force_login(root)
        cambio = reverse("admin:core_configuracionsistema_change", args=[self.Config.cargar().pk])
        self.assertContains(self.client.get(cambio), "Servicio vencido")
        datos = {"aviso_vencimiento_activo": "on", "servicio_vencido": "on"}
        self.assertEqual(self.client.post(cambio, datos).status_code, 302)
        configuracion = self.Config.objects.get(pk=1)
        self.assertTrue(configuracion.servicio_vencido)
        self.assertTrue(configuracion.aviso_vencimiento_activo)


class ReglaDelMesImpagoTests(SimpleTestCase):
    """Cuentas puras: que vencimiento ya paso y si su mes figura pagado."""

    def test_el_ultimo_vencimiento_pasado(self):
        from core.service_notice import ultimo_vencimiento_pasado

        self.assertEqual(ultimo_vencimiento_pasado(date(2026, 12, 10), 9), date(2026, 12, 9))
        self.assertEqual(ultimo_vencimiento_pasado(date(2026, 12, 9), 9), date(2026, 11, 9))  # el 9 esta en plazo
        self.assertEqual(ultimo_vencimiento_pasado(date(2027, 1, 5), 9), date(2026, 12, 9))  # cruce de anio
        self.assertEqual(ultimo_vencimiento_pasado(date(2027, 3, 10), 31), date(2027, 2, 28))  # mes corto

    def test_vale_el_mes_no_el_dia(self):
        from core.service_notice import servicio_impago

        hoy = date(2026, 12, 10)
        self.assertTrue(servicio_impago(hoy, None, 9))
        self.assertTrue(servicio_impago(hoy, date(2026, 11, 1), 9))
        self.assertFalse(servicio_impago(hoy, date(2026, 12, 1), 9))
        self.assertFalse(servicio_impago(hoy, date(2026, 12, 31), 9))
        self.assertFalse(servicio_impago(hoy, date(2027, 2, 1), 9))  # pagado por adelantado

    def test_el_aviso_del_2_al_9_no_sale_si_el_mes_ya_figura_pagado(self):
        self.assertIsNone(build_service_notice(hoy=date(2026, 12, 5), dia_vencimiento=9, mes_pagado=date(2026, 12, 1)))
        aviso = build_service_notice(hoy=date(2026, 12, 5), dia_vencimiento=9, mes_pagado=date(2026, 11, 1))
        self.assertIn("vence el 9 de diciembre de 2026", aviso["texto"])

    def test_meses_para_elegir_en_el_admin(self):
        from core.admin import opciones_de_mes_pagado

        opciones = opciones_de_mes_pagado(date(2026, 12, 10), None)
        self.assertEqual(opciones[0], ("", "Ninguno registrado"))
        valores = [valor for valor, _ in opciones[1:]]
        self.assertEqual(valores[0], "2026-08-01")
        self.assertEqual(valores[-1], "2027-02-01")
        self.assertIn(("2026-12-01", "Diciembre de 2026"), opciones)
        # un valor guardado viejo no se pierde al volver a guardar
        viejas = opciones_de_mes_pagado(date(2026, 12, 10), date(2025, 3, 1))
        self.assertEqual(viejas[1], ("2025-03-01", "Marzo de 2025"))


class VencidoPorMesImpagoTests(TestCase):
    """Pedido de Mateo (10/12/2026): "el 10 deberia decir servicio vencido hasta que yo lo
    saque". Desde el dia siguiente al vencimiento, si el mes no figura pagado en /admin/,
    sale "se encuentra vencido" en rojo todos los dias; se saca registrando el mes pagado.
    """

    def setUp(self):
        from core.models import ConfiguracionSistema
        from users.models import PermissionModule, RolePermission

        self.Config = ConfiguracionSistema
        self.empresa = Empresa.objects.create(nombre="Empresa Impaga SA")
        admin_rol = Role.objects.create(code="ADMIN", name="Administrador")
        tesoreria_rol = Role.objects.create(code="TESORERIA", name="Tesoreria")
        RolePermission.objects.create(
            role=tesoreria_rol, module=PermissionModule.TREASURY, can_read=True, can_write=True
        )
        cajero_rol = Role.objects.create(code="OPERADOR", name="Operador")
        self.admin = User.objects.create_user(username="admin_imp", password="test", role=admin_rol)
        self.tesoreria = User.objects.create_user(username="teso_imp", password="test", role=tesoreria_rol)
        self.cajero = User.objects.create_user(username="caja_imp", password="test", role=cajero_rol)
        for usuario in (self.admin, self.tesoreria, self.cajero):
            usuario.empresas_permitidas.set([self.empresa])

    def _html(self, usuario, hoy, url_name="cashops:dashboard"):
        self.client.force_login(usuario)
        with _con_fecha(hoy):
            respuesta = self.client.get(reverse(url_name))
        self.assertEqual(respuesta.status_code, 200, url_name)
        return respuesta.content.decode()

    def test_el_10_sin_el_mes_pagado_dice_vencido_en_rojo(self):
        _registrar_pago(date(2026, 11, 1))
        for url_name in ("cashops:dashboard", "treasury:dashboard"):
            html = self._html(self.admin, date(2026, 12, 10), url_name)
            self.assertIn("service-notice--danger", html, url_name)
            self.assertIn("El servicio de alojamiento de Gerayse se encuentra vencido.", html, url_name)

    def test_el_9_todavia_es_el_aviso_de_vence_hoy(self):
        _registrar_pago(date(2026, 11, 1))
        html = self._html(self.admin, date(2026, 12, 9))
        self.assertIn("vence hoy, 9 de diciembre de 2026", html)
        self.assertNotIn("se encuentra vencido", html)

    def test_lo_ven_administracion_y_tesoreria_pero_no_el_cajero(self):
        _registrar_pago(date(2026, 11, 1))
        hoy = date(2026, 12, 10)
        self.assertIn("se encuentra vencido", self._html(self.tesoreria, hoy, "treasury:dashboard"))
        self.assertNotIn(MARCA, self._html(self.cajero, hoy))

    def test_sigue_todos_los_dias_hasta_registrar_el_pago(self):
        _registrar_pago(date(2026, 11, 1))
        for hoy in (date(2026, 12, 10), date(2026, 12, 25), date(2027, 1, 3), date(2027, 1, 20)):
            html = self._html(self.admin, hoy)
            self.assertIn("se encuentra vencido", html, hoy)
            self.assertNotIn("Quedan", html, hoy)  # en enero no tapa la deuda con el aviso del mes

    def test_registrar_el_mes_pagado_lo_saca_hasta_el_proximo_vencimiento(self):
        _registrar_pago(date(2026, 11, 1))
        self.assertIn("se encuentra vencido", self._html(self.admin, date(2026, 12, 15)))
        _registrar_pago(date(2026, 12, 1))
        self.assertNotIn(MARCA, self._html(self.admin, date(2026, 12, 15)))
        self.assertNotIn(MARCA, self._html(self.tesoreria, date(2026, 12, 15), "treasury:dashboard"))
        self.assertIn("vence el 9 de enero de 2027", self._html(self.admin, date(2027, 1, 2)))
        self.assertIn("se encuentra vencido", self._html(self.admin, date(2027, 1, 10)))

    def test_pagado_antes_del_vencimiento_no_avisa_ni_vence(self):
        _registrar_pago(date(2026, 12, 1))
        self.assertNotIn(MARCA, self._html(self.admin, date(2026, 12, 5)))
        self.assertNotIn(MARCA, self._html(self.admin, date(2026, 12, 10)))

    def test_sin_ningun_mes_registrado_cuenta_como_impago_y_no_crea_la_fila(self):
        self.assertEqual(self.Config.estado_de_avisos(), (True, False, None))
        self.assertIn("se encuentra vencido", self._html(self.admin, date(2026, 12, 10)))
        self.assertEqual(self.Config.objects.count(), 0)

    def test_con_el_aviso_apagado_no_vence_solo(self):
        _registrar_pago(date(2026, 11, 1), aviso_vencimiento_activo=False)
        self.assertNotIn(MARCA, self._html(self.admin, date(2026, 12, 10)))
        self.Config.objects.filter(pk=1).update(aviso_vencimiento_activo=True)
        with override_settings(SERVICE_NOTICE_DUE_DAY=0):
            self.assertNotIn(MARCA, self._html(self.admin, date(2026, 12, 10)))

    def test_el_tilde_manual_le_gana_al_mes_pagado(self):
        _registrar_pago(date(2026, 12, 1), servicio_vencido=True)
        self.assertIn("se encuentra vencido", self._html(self.admin, date(2026, 12, 15)))

    def test_el_mes_se_guarda_como_mes_no_como_dia(self):
        self.assertEqual(_registrar_pago(date(2026, 12, 17)).mes_pagado, date(2026, 12, 1))
        self.assertEqual(self.Config.objects.get(pk=1).mes_pagado, date(2026, 12, 1))

    def test_con_el_mes_pagado_sigue_siendo_una_sola_consulta(self):
        from core.service_notice import service_notice_for

        _registrar_pago(date(2026, 12, 1))
        with _con_fecha(date(2026, 12, 15)), self.assertNumQueries(1):
            self.assertIsNone(service_notice_for(self.admin))
        _registrar_pago(date(2026, 11, 1))
        with _con_fecha(date(2026, 12, 15)), self.assertNumQueries(1):
            self.assertEqual(service_notice_for(self.admin)["nivel"], "danger")

    def test_el_superusuario_registra_el_mes_pagado_en_el_admin(self):
        root = User.objects.create_superuser(username="root_imp", password="test", email="ri@example.com")
        self.client.force_login(root)
        cambio = reverse("admin:core_configuracionsistema_change", args=[self.Config.cargar().pk])
        with _con_fecha(date(2026, 12, 10)):
            pagina = self.client.get(cambio)
            self.assertContains(pagina, "Último mes pagado")
            self.assertContains(pagina, "Diciembre de 2026")
            datos = {"mes_pagado": "2026-12-01", "aviso_vencimiento_activo": "on"}
            self.assertEqual(self.client.post(cambio, datos).status_code, 302)
            self.assertEqual(self.Config.objects.get(pk=1).mes_pagado, date(2026, 12, 1))
            self.assertContains(self.client.get(cambio), '<option value="2026-12-01" selected>')

            self.assertEqual(self.client.post(cambio, {"mes_pagado": "", "aviso_vencimiento_activo": "on"}).status_code, 302)
            self.assertIsNone(self.Config.objects.get(pk=1).mes_pagado)

            # un mes que no esta en la lista no se guarda
            self.assertEqual(self.client.post(cambio, {"mes_pagado": "2020-01-01"}).status_code, 200)
            self.assertIsNone(self.Config.objects.get(pk=1).mes_pagado)
