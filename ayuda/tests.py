"""/docs/: guías de uso públicas.

Riesgos que cubre:
- que las guías pidan login (son públicas: las lee cualquiera que quiera ver qué hace Gerayse);
- que el índice de una guía apunte a una sección que no existe, o dos preguntas tengan el mismo id;
- que el buscador no encuentre por acentos o plurales, o encuentre "hora" dentro de "horarios";
- que el buscador devuelva sin escapar lo que se escribió o el texto de una guía;
- que se cuele en una página pública el nombre de un cliente;
- que desde el sistema no haya cómo llegar a las guías.
"""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .busqueda import _fragmento, _patron, buscar, indice, preguntas, terminos
from .guias import GUIAS, MODULOS, guia_por_slug

# Nombres de clientes, empresas y personas reales que nunca van en una página pública.
NOMBRES_REALES = re.compile(r"\b(armadi|mapogo|tais|vivr[eé]|oveja negra|saltapor|barrag[aá]n)\b", re.IGNORECASE)


class PaginasPublicasTests(TestCase):
    def test_la_portada_no_pide_login_y_muestra_modulos_guias_y_preguntas(self):
        response = self.client.get(reverse("ayuda:portada"))
        self.assertEqual(response.status_code, 200)
        for modulo in MODULOS:
            self.assertContains(response, modulo.nombre)
        for guia in GUIAS:
            self.assertContains(response, reverse("ayuda:guia", args=[guia.slug]))
        self.assertContains(response, "#p-horas-del-mes-y-horas-extra")
        self.assertContains(response, reverse("users:login"))
        self.assertNotContains(response, "Volver al sistema")

    def test_cada_guia_es_publica_y_una_que_no_existe_da_404(self):
        for guia in GUIAS:
            with self.subTest(guia=guia.slug):
                response = self.client.get(reverse("ayuda:guia", args=[guia.slug]))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f"<title>{guia.titulo} | Gerayse</title>", html=False)
                self.assertContains(response, f"Actualizada el {guia.actualizada}")
        self.assertEqual(self.client.get(reverse("ayuda:guia", args=["no-existe"])).status_code, 404)

    def test_con_sesion_ofrece_volver_al_sistema(self):
        usuario = get_user_model().objects.create_user(username="lectora", password="x")
        self.client.force_login(usuario)
        response = self.client.get(reverse("ayuda:guia", args=["asistencia-cajeros"]))
        self.assertContains(response, "Volver al sistema")
        self.assertContains(response, reverse("cashops:dashboard"))

    def test_la_hoja_de_la_marca_va_adentro_sin_escapar(self):
        response = self.client.get(reverse("ayuda:portada"))
        self.assertContains(response, '.faq summary::after { content: "+";')
        self.assertNotContains(response, "&quot;+&quot;")

    def test_ninguna_pagina_publica_nombra_a_un_cliente(self):
        urls = [reverse("ayuda:portada"), reverse("ayuda:buscar") + "?q=local", reverse("ayuda:novedades")]
        urls += [reverse("ayuda:guia", args=[guia.slug]) for guia in GUIAS]
        for url in urls:
            with self.subTest(url=url):
                texto = self.client.get(url).content.decode()
                self.assertIsNone(NOMBRES_REALES.search(texto))


class GuiasBienArmadasTests(TestCase):
    def test_el_indice_de_cada_guia_apunta_a_secciones_que_existen(self):
        for guia in GUIAS:
            with self.subTest(guia=guia.slug):
                html = self.client.get(reverse("ayuda:guia", args=[guia.slug])).content.decode()
                indice_lateral = html.split('<nav aria-label="Contenido del manual">', 1)[1].split("</nav>", 1)[0]
                anclas = re.findall(r'href="#([^"]+)"', indice_lateral)
                self.assertTrue(anclas)
                for ancla in anclas:
                    self.assertIn(f'<section id="{ancla}">', html, ancla)

    def test_las_preguntas_tienen_id_unico_y_titulo(self):
        for guia in GUIAS:
            with self.subTest(guia=guia.slug):
                html = self.client.get(reverse("ayuda:guia", args=[guia.slug])).content.decode()
                ids = re.findall(r'<details class="faq" id="([^"]+)">', html)
                self.assertEqual(len(ids), html.count('<details class="faq"'), "una pregunta sin id")
                self.assertEqual(len(ids), len(set(ids)))
        todas = preguntas()
        self.assertTrue(todas)
        self.assertTrue(all(p.titulo and p.ancla.startswith("p-") for p in todas))

    def test_cada_seccion_de_cada_guia_entra_al_indice_de_busqueda(self):
        anclas = {(e.guia.slug, e.ancla) for e in indice()}
        for guia in GUIAS:
            html = self.client.get(reverse("ayuda:guia", args=[guia.slug])).content.decode()
            for ancla in re.findall(r'<section id="([^"]+)">', html):
                self.assertIn((guia.slug, ancla), anclas)

    def test_guia_por_slug(self):
        self.assertEqual(guia_por_slug("asistencia-cajeros").para, "Cajeros")
        self.assertIsNone(guia_por_slug("nada"))


class BuscadorTests(TestCase):
    def test_horas_extra_encuentra_primero_la_pregunta(self):
        resultados = buscar("horas extra")
        self.assertTrue(resultados)
        self.assertEqual(resultados[0].entrada.ancla, "p-horas-del-mes-y-horas-extra")
        self.assertEqual(resultados[0].entrada.url, "/docs/asistencia-administracion/#p-horas-del-mes-y-horas-extra")

    def test_sin_acentos_y_en_singular_encuentra_igual(self):
        con = {(r.entrada.guia.slug, r.entrada.ancla) for r in buscar("días sin horario")}
        sin = {(r.entrada.guia.slug, r.entrada.ancla) for r in buscar("DIA SIN HORARIOS")}
        self.assertTrue(con)
        self.assertEqual(con, sin)

    def test_palabra_entera_con_plural(self):
        self.assertEqual(terminos("las horas"), ["hora"])
        self.assertEqual(terminos("locales"), ["local"])
        self.assertTrue(_patron("hora").search("dos horas extra"))
        self.assertFalse(_patron("hora").search("los horarios"))
        self.assertTrue(_patron("local").search("otros locales"))

    def test_solo_palabras_vacias_busca_igual_y_nada_raro_no_encuentra(self):
        self.assertEqual(terminos("de la"), ["de", "la"])
        self.assertEqual(buscar("xyzzy"), [])
        self.assertEqual(buscar("   "), [])

    def test_el_fragmento_escapa_el_texto_y_marca_lo_buscado(self):
        fragmento = _fragmento("Tocá <b>Guardar</b> y listo: se guardan las horas.", [_patron("hora")])
        self.assertIn("&lt;b&gt;Guardar&lt;/b&gt;", fragmento)
        self.assertIn("<mark>horas</mark>", fragmento)

    def test_la_pagina_escapa_lo_que_se_busco(self):
        response = self.client.get(reverse("ayuda:buscar"), {"q": "<script>alert(1)</script>"})
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_pagina_de_resultados_sin_resultados_y_vacia(self):
        response = self.client.get(reverse("ayuda:buscar"), {"q": "feriados"})
        self.assertContains(response, "#p-y-los-feriados")
        self.assertContains(response, "<mark>feriado</mark>", html=False)
        self.assertContains(self.client.get(reverse("ayuda:buscar"), {"q": "xyzzy"}), "Sin resultados")
        vacia = self.client.get(reverse("ayuda:buscar"))
        self.assertEqual(vacia.status_code, 200)
        self.assertNotContains(vacia, "Sin resultados")

    def test_una_busqueda_larguisima_se_corta(self):
        response = self.client.get(reverse("ayuda:buscar"), {"q": "hora " * 200})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["q"]), 100)


class EnlacesDesdeElSistemaTests(TestCase):
    def test_la_landing_lleva_a_las_guias(self):
        self.assertContains(self.client.get(reverse("home")), reverse("ayuda:portada"))

    def test_los_dos_menus_tienen_ayuda(self):
        # Adónde lleva desde cada pantalla está en tests_sitio.py; acá, que el botón esté.
        admin = get_user_model().objects.create_superuser(username="jefa", password="x", email="")
        self.client.force_login(admin)
        for nombre in ("asistencia:inicio", "treasury:dashboard"):
            with self.subTest(pantalla=nombre):
                response = self.client.get(reverse(nombre))
                self.assertEqual(response.status_code, 200)
                self.assertRegex(response.content.decode(), r'<a class="chip" href="/docs/[^"]*"[^>]*>Ayuda</a>')


class GuiasDeCajaYTesoreriaTests(TestCase):
    def test_las_dos_guias_estan_en_el_buscador_con_sus_preguntas(self):
        self.assertIn("caja-cajeros", {r.entrada.guia.slug for r in buscar("cerrar la caja")})
        self.assertIn("tesoreria-administracion", {r.entrada.guia.slug for r in buscar("caja fuerte")})
        anclas = {(p.guia.slug, p.ancla) for p in preguntas()}
        self.assertIn(("caja-cajeros", "p-como-cargo-un-retiro-de-efectivo"), anclas)
        self.assertIn(("tesoreria-administracion", "p-donde-importo-el-extracto-del-banco"), anclas)
