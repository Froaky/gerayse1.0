"""Los permisos se leen una vez por pedido, no una vez por cada pregunta.

En diciembre de 2026 cada pantalla hacia entre 22 y 31 consultas de permisos
para cualquier usuario que no fuera superusuario: el menu y las vistas preguntan
modulo por modulo, y cada pregunta iba a la base (permiso propio y permiso del
rol).

Ahora `PermisosDelPedidoMiddleware` le pide al usuario del pedido que los
recuerde. Fuera de un pedido (servicios, comandos, tests que llaman al modelo)
nada cambia: cada pregunta sigue leyendo la base.
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from cashops.models import Empresa
from users.models import PermissionModule, Role, RolePermission, User, UserPermission

TABLAS_DE_PERMISOS = ("users_userpermission", "users_rolepermission")


class PermisosTestCase(TestCase):
    def setUp(self):
        self.rol = Role.objects.create(code="TESORERIA", name="Tesoreria")
        RolePermission.objects.create(role=self.rol, module=PermissionModule.TREASURY, can_read=True, can_write=True)
        RolePermission.objects.create(role=self.rol, module=PermissionModule.CONFIG, can_read=True, can_write=False)
        self.usuario = User.objects.create_user(username="tesorera", password="test", role=self.rol)
        # Uno propio que le da mas que el rol y otro que le saca lo que el rol le da.
        UserPermission.objects.create(
            user=self.usuario, module=PermissionModule.CASHOPS_VALIDATE, can_read=True, can_write=True
        )
        UserPermission.objects.create(
            user=self.usuario, module=PermissionModule.CONFIG, can_read=False, can_write=False
        )

    def _todos(self, usuario) -> dict:
        return {modulo: usuario.configured_permission_values(modulo) for modulo in PermissionModule.values}


class RecordarPermisosTests(PermisosTestCase):
    def _usuarios_de_cada_tipo(self) -> list[User]:
        sin_rol = User.objects.create_user(username="sin-rol", password="test")
        admin = User.objects.create_user(
            username="administradora", password="test", role=Role.objects.create(code="ADMIN", name="Administrador")
        )
        superusuario = User.objects.create_superuser(username="root", password="test")
        return [self.usuario, sin_rol, admin, superusuario]

    def test_recordando_da_lo_mismo_que_leyendo_cada_vez(self):
        for usuario in self._usuarios_de_cada_tipo():
            with self.subTest(usuario=usuario.username):
                esperado = self._todos(User.objects.get(pk=usuario.pk))
                recordando = User.objects.get(pk=usuario.pk)
                recordando.recordar_permisos()

                self.assertEqual(self._todos(recordando), esperado)
                for modulo in PermissionModule.values:
                    for accion in ("read", "write"):
                        self.assertEqual(
                            recordando.has_module_permission(modulo, accion),
                            usuario.has_module_permission(modulo, accion),
                            (modulo, accion),
                        )

    def test_los_casos_que_importan(self):
        self.usuario.recordar_permisos()

        # Del rol.
        self.assertTrue(self.usuario.has_module_permission(PermissionModule.TREASURY, "write"))
        # Propio, que el rol no tiene.
        self.assertTrue(self.usuario.has_module_permission(PermissionModule.CASHOPS_VALIDATE, "write"))
        # Propio que le saca lo que el rol le daba: manda el propio.
        self.assertFalse(self.usuario.has_module_permission(PermissionModule.CONFIG, "read"))
        # Sin nada configurado: compatibilidad (caja si, usuarios no).
        self.assertTrue(self.usuario.has_module_permission(PermissionModule.CASHOPS, "write"))
        self.assertFalse(self.usuario.has_module_permission(PermissionModule.USERS, "read"))

    def test_recordando_lee_la_base_una_sola_vez(self):
        usuario = User.objects.select_related("role").get(pk=self.usuario.pk)
        usuario.recordar_permisos()

        # Una consulta por los permisos propios y una por los del rol.
        with self.assertNumQueries(2):
            self._todos(usuario)
        with self.assertNumQueries(0):
            self._todos(usuario)
            usuario.has_module_permission(PermissionModule.TREASURY, "write")

    def test_sin_recordar_un_permiso_nuevo_se_ve_enseguida(self):
        """Lo de siempre: quien no pidio recordar ve cada cambio al momento."""
        self.assertFalse(self.usuario.has_module_permission(PermissionModule.USERS, "write"))

        UserPermission.objects.create(
            user=self.usuario, module=PermissionModule.USERS, can_read=True, can_write=True
        )

        self.assertTrue(self.usuario.has_module_permission(PermissionModule.USERS, "write"))

    def test_usuario_inactivo_no_tiene_permisos_aunque_los_recuerde(self):
        self.usuario.is_active = False
        self.usuario.recordar_permisos()

        self.assertFalse(self.usuario.has_module_permission(PermissionModule.TREASURY, "read"))


class PermisosEnUnPedidoTests(PermisosTestCase):
    def setUp(self):
        super().setUp()
        empresa = Empresa.objects.create(nombre="Empresa de prueba")
        self.usuario.empresas_permitidas.set([empresa])
        self.client.force_login(self.usuario)
        self.url = reverse("cashops:box_tracking")
        # La primera visita guarda el contexto de empresas en la sesion.
        self.client.get(self.url)

    def _consultas_de_permisos(self) -> list[str]:
        with CaptureQueriesContext(connection) as consultas:
            respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        return [c["sql"] for c in consultas if any(tabla in c["sql"] for tabla in TABLAS_DE_PERMISOS)]

    def test_una_pantalla_lee_los_permisos_una_sola_vez(self):
        consultas = self._consultas_de_permisos()

        self.assertEqual(len(consultas), 2)

    def test_el_menu_muestra_lo_mismo_que_antes(self):
        respuesta = self.client.get(self.url)

        # Tiene validar efectivo (propio) y tesoreria (rol); no tiene usuarios.
        self.assertContains(respuesta, reverse("cashops:box_validation_queue"))
        self.assertTrue(respuesta.context["user"].can_read_treasury())
        self.assertFalse(respuesta.context["user"].can_read_users())

    def test_un_permiso_quitado_vale_desde_el_pedido_siguiente(self):
        self.assertContains(self.client.get(self.url), reverse("cashops:box_validation_queue"))

        UserPermission.objects.filter(user=self.usuario, module=PermissionModule.CASHOPS_VALIDATE).delete()

        self.assertNotContains(self.client.get(self.url), reverse("cashops:box_validation_queue"))
        self.assertEqual(self.client.get(reverse("cashops:box_validation_queue")).status_code, 403)
