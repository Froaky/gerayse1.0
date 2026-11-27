"""/docs/: recorrido con pantallas, entrada por rol, novedades y ayuda de cada pantalla.

Riesgos que cubre:
- que una captura de la portada apunte a un archivo que no existe, o que su tamaño
  salga con separador de miles ("1.600") y el navegador reserve un alto disparatado;
- que una novedad o la ayuda de una pantalla lleve a una sección que no existe;
- que se sume una pantalla de asistencia, caja o tesorería sin decir a qué parte de qué guía
  lleva su ayuda, o que quede en el mapa una pantalla que ya no existe;
- que el botón «Ayuda» mande al encargado o al cajero a la guía de administración;
- que una guía nueva se llame como una página fija del sitio (`novedades`, `buscar`);
- que las novedades nombren a un cliente o queden desordenadas;
- que el enlace compartido por WhatsApp salga sin título o con una imagen relativa.
"""

import re
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import get_resolver, reverse

from asistencia import urls as asistencia_urls
from cashops import urls as cashops_urls
from cashops.models import Empresa
from users.models import PermissionModule, Role, UserPermission

from .capturas import CAPTURAS
from .guias import GUIAS, MODULOS, guia_por_slug
from .novedades import NOVEDADES, por_mes, ultimas
from .pantallas import AYUDA_POR_PANTALLA, SIN_AYUDA, ayuda_de_la_pantalla
from .tests import NOMBRES_REALES
from treasury import urls as treasury_urls
from .views import ROLES


def _secciones_de(slug: str, client) -> set[str]:
    html = client.get(reverse("ayuda:guia", args=[slug])).content.decode()
    return set(re.findall(r'<section id="([^"]+)">', html))


class PortadaTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse("ayuda:portada")).content.decode()

    def test_entrada_por_rol_con_las_guias_de_cada_uno(self):
        roles = {rol for rol, _ in ROLES}
        for guia in GUIAS:
            # Una guía para alguien que no está entre los roles no aparecería en la entrada por rol.
            self.assertIn(guia.para, roles, guia.slug)
        bloque = self.html.split('<section id="rol">', 1)[1].split("</section>", 1)[0]
        for rol, _ in ROLES:
            self.assertIn(f"<h3>{rol}</h3>", bloque)
        for guia in GUIAS:
            self.assertIn(reverse("ayuda:guia", args=[guia.slug]), bloque)

    def test_cada_modulo_tiene_su_parte_del_recorrido(self):
        for modulo in MODULOS:
            with self.subTest(modulo=modulo.slug):
                self.assertIn(f'<article class="modulo" id="{modulo.slug}">', self.html)
                self.assertIn(modulo.nombre, self.html)

    def test_las_capturas_existen_y_llevan_su_tamano_sin_separador_de_miles(self):
        imagenes = re.findall(r'<img src="/static/([^"]+)" alt="([^"]+)" width="([^"]+)" height="([^"]+)"', self.html)
        self.assertGreaterEqual(len(imagenes), 9)
        for archivo, alt, ancho, alto in imagenes:
            with self.subTest(archivo=archivo):
                self.assertIsNotNone(finders.find(archivo), "la captura no está en static")
                self.assertRegex(ancho, r"^\d+$")
                self.assertRegex(alto, r"^\d+$")
                self.assertGreater(len(alt), 20)
        self.assertEqual(self.html.count("Datos inventados."), len(imagenes))

    def test_las_ultimas_novedades_y_el_enlace_a_todas(self):
        for novedad in ultimas(3):
            self.assertIn(novedad.titulo, self.html)
        self.assertIn(f'href="{reverse("ayuda:novedades")}"', self.html)


class CapturasTests(TestCase):
    def test_cada_captura_registrada_tiene_su_archivo_con_ese_tamano(self):
        try:
            from PIL import Image
        except ImportError:  # pragma: no cover - Pillow viene con reportlab
            self.skipTest("sin Pillow")
        for captura in CAPTURAS.values():
            with self.subTest(captura=captura.nombre):
                ruta = finders.find(captura.archivo)
                self.assertIsNotNone(ruta)
                with Image.open(ruta) as imagen:
                    self.assertEqual(imagen.size, (captura.ancho, captura.alto))
                # Livianas: la portada trae varias.
                self.assertLess(Path(ruta).stat().st_size, 150 * 1024)

    def test_la_imagen_de_vista_previa_existe(self):
        self.assertIsNotNone(finders.find("ayuda/vista-previa.png"))


class NovedadesTests(TestCase):
    def test_la_pagina_es_publica_y_trae_todas_agrupadas_por_mes(self):
        response = self.client.get(reverse("ayuda:novedades"))
        self.assertEqual(response.status_code, 200)
        for novedad in NOVEDADES:
            self.assertContains(response, novedad.titulo)
        for mes, _ in por_mes():
            self.assertContains(response, f"<h2>{mes}</h2>", html=True)
        self.assertIsNone(NOMBRES_REALES.search(response.content.decode()))

    def test_van_de_la_mas_nueva_a_la_mas_vieja_y_con_modulo_conocido(self):
        fechas = [novedad.fecha for novedad in NOVEDADES]
        self.assertEqual(fechas, sorted(fechas, reverse=True))
        self.assertEqual(sum(len(lista) for _, lista in por_mes()), len(NOVEDADES))
        for novedad in NOVEDADES:
            self.assertTrue(novedad.modulo_nombre)
            self.assertEqual(novedad.fecha_larga.split(" de ")[0], str(novedad.fecha.day))

    def test_el_enlace_de_una_novedad_lleva_a_una_seccion_que_existe(self):
        secciones = {}
        for novedad in NOVEDADES:
            if not novedad.guia:
                self.assertEqual(novedad.url, "")
                continue
            with self.subTest(novedad=novedad.titulo):
                self.assertIsNotNone(guia_por_slug(novedad.guia))
                if novedad.ancla:
                    if novedad.guia not in secciones:
                        secciones[novedad.guia] = _secciones_de(novedad.guia, self.client)
                    self.assertIn(novedad.ancla, secciones[novedad.guia])
                    self.assertTrue(novedad.url.endswith(f"#{novedad.ancla}"))

    def test_ninguna_guia_se_llama_como_una_pagina_fija(self):
        fijas = {patron.pattern._route.strip("/") for patron in get_resolver("ayuda.urls").url_patterns}
        for guia in GUIAS:
            self.assertNotIn(guia.slug, fijas)
        self.assertEqual(self.client.get("/docs/novedades/").resolver_match.view_name, "ayuda:novedades")


class AyudaDeCadaPantallaTests(TestCase):
    def setUp(self):
        User = get_user_model()
        empresa = Empresa.objects.create(nombre="Empresa de prueba")
        self.administracion = User.objects.create_user(
            username="administra", password="x", role=Role.objects.create(code="ADMIN", name="Administrador")
        )
        self.administracion.empresas_permitidas.set([empresa])
        comun = Role.objects.create(code="ENCARGADO", name="Encargado")
        self.encargado = User.objects.create_user(username="encargada", password="x", role=comun)
        UserPermission.objects.create(
            user=self.encargado, module=PermissionModule.ASISTENCIA_HORARIOS, can_read=True, can_write=True
        )
        self.cajero = User.objects.create_user(username="cajera", password="x", role=comun)
        UserPermission.objects.create(
            user=self.cajero, module=PermissionModule.ASISTENCIA_FICHAR, can_read=True, can_write=True
        )

    def test_cada_destino_es_una_guia_y_una_seccion_que_existen(self):
        secciones = {guia.slug: _secciones_de(guia.slug, self.client) for guia in GUIAS}
        for pantalla, destinos in AYUDA_POR_PANTALLA.items():
            for quien, (guia, ancla) in destinos.items():
                with self.subTest(pantalla=pantalla, quien=quien):
                    self.assertIn(guia, secciones)
                    if ancla:
                        self.assertIn(ancla, secciones[guia])

    def test_toda_pantalla_dice_adonde_lleva_su_ayuda_o_que_no_tiene(self):
        pantallas = set()
        for modulo in (asistencia_urls, cashops_urls, treasury_urls):
            pantallas |= {f"{modulo.app_name}:{patron.name}" for patron in modulo.urlpatterns}
        for pantalla in sorted(pantallas):
            with self.subTest(pantalla=pantalla):
                self.assertTrue(pantalla in AYUDA_POR_PANTALLA or pantalla in SIN_AYUDA)
        # Ni repetidas ni de pantallas que ya no existen.
        self.assertEqual(set(AYUDA_POR_PANTALLA) & SIN_AYUDA, set())
        self.assertEqual((set(AYUDA_POR_PANTALLA) | SIN_AYUDA) - pantallas, set())

    def test_cada_uno_va_a_su_guia(self):
        casos = [
            ("asistencia:horarios", self.administracion, "/docs/asistencia-administracion/#horarios"),
            ("asistencia:horarios", self.encargado, "/docs/asistencia-encargados/#cargar"),
            ("asistencia:fichar", self.cajero, "/docs/asistencia-cajeros/#fichar"),
            ("asistencia:fichar", self.administracion, "/docs/asistencia-administracion/#fichar"),
            ("asistencia:inicio", self.cajero, "/docs/asistencia-cajeros/"),
            # Una pantalla solo de administración, vista por otro: a la portada.
            ("asistencia:excel", self.cajero, "/docs/"),
            # En Caja, el cajero va a la guía de caja y la administración a la de tesorería.
            ("cashops:dashboard", self.cajero, "/docs/caja-cajeros/#pantalla"),
            ("cashops:dashboard", self.encargado, "/docs/caja-cajeros/#pantalla"),
            ("cashops:dashboard", self.administracion, "/docs/tesoreria-administracion/#cajas"),
            ("cashops:box_close", self.cajero, "/docs/caja-cajeros/#cierre"),
            ("cashops:box_close", self.administracion, "/docs/caja-cajeros/#cierre"),
            ("cashops:box_validation_queue", self.administracion, "/docs/tesoreria-administracion/#cajas"),
            ("treasury:dashboard", self.administracion, "/docs/tesoreria-administracion/#inicio"),
            ("treasury:bank_movements_pay_debt", self.administracion, "/docs/tesoreria-administracion/#pagos"),
            # Una pantalla de configuración que ninguna guía explica, y una que no existe.
            ("cashops:sucursal_list", self.administracion, "/docs/"),
            ("", self.administracion, "/docs/"),
        ]
        for pantalla, usuario, esperado in casos:
            with self.subTest(pantalla=pantalla, usuario=usuario.username):
                self.assertEqual(ayuda_de_la_pantalla(pantalla, usuario), esperado)

    def test_el_boton_del_menu_lleva_a_la_guia_de_la_pantalla(self):
        self.client.force_login(self.administracion)
        response = self.client.get(reverse("asistencia:por_local"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/docs/asistencia-administracion/#por-local"')
        response = self.client.get(reverse("treasury:cuentas_por_pagar_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/docs/tesoreria-administracion/#deudas"')


class VistaPreviaDelEnlaceTests(TestCase):
    def test_la_portada_y_una_guia_llevan_titulo_descripcion_e_imagen_completa(self):
        portada = self.client.get(reverse("ayuda:portada"))
        self.assertContains(portada, '<meta property="og:title" content="Qué hace Gerayse y cómo se usa">', html=False)
        self.assertContains(portada, '<meta property="og:image" content="http://testserver/static/ayuda/vista-previa.png">')
        self.assertContains(portada, '<meta property="og:url" content="http://testserver/docs/">')
        guia = GUIAS[0]
        response = self.client.get(reverse("ayuda:guia", args=[guia.slug]))
        self.assertContains(response, f'<meta property="og:title" content="{guia.titulo} | Gerayse">', html=False)
        self.assertContains(response, f'<meta property="og:description" content="{guia.resumen}">', html=False)

    def test_las_guias_ofrecen_copiar_el_enlace_de_una_seccion(self):
        response = self.client.get(reverse("ayuda:guia", args=[GUIAS[0].slug]))
        self.assertContains(response, "Copiar el enlace a esta pregunta")
