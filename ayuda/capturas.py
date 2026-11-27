"""Capturas de pantalla de /docs/: pantallas reales del sistema con datos inventados.

Salen de la base de demo (empresas ficticias), nunca de la de un cliente. Los
archivos están en `ayuda/static/ayuda/capturas/`. En una página se ponen con
`{% captura "nombre" "Qué se ve." %}`.

Cuando cambia una pantalla que tiene captura, se vuelve a sacar (ver `context.md`,
"Capturas de /docs/").
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Captura:
    nombre: str
    alt: str  # qué se ve, para quien no ve la imagen
    ancho: int
    alto: int
    celular: bool = False

    @property
    def archivo(self) -> str:
        return f"ayuda/capturas/{self.nombre}.webp"


CAPTURAS = {
    captura.nombre: captura
    for captura in [
        Captura(
            "caja-operacion",
            "Tablero de operación de cajas: ingresos, egresos, saldo neto y resultado del mes, y la lista de cajas abiertas con su cajero, local y efectivo.",
            1600, 820,
        ),
        Captura(
            "caja-celular",
            "La caja activa de un cajero en el celular, con las acciones: registrar venta, gasto como deuda, egreso operativo, traspaso de fondos y cerrar caja.",
            640, 1526, True,
        ),
        Captura(
            "caja-validaciones",
            "Cajas pendientes de validación: responsable, efectivo declarado al cierre, saldo esperado por el sistema y diferencia, con los botones Validar, Rechazar y Corregir declarado.",
            1600, 621,
        ),
        Captura(
            "caja-matriz",
            "Matriz diaria de control: totales del período y una tabla con una fila por día y columnas por canal de ingreso y rubro de egreso.",
            1600, 760,
        ),
        Captura(
            "tesoreria-tablero",
            "Tablero financiero: caja fuerte, banco, total consolidado, pendiente de acreditación, deuda pendiente y compromisos que vencen en los próximos días.",
            1600, 816,
        ),
        Captura(
            "tesoreria-deudas",
            "Cuentas por pagar pendientes: cada deuda con su proveedor, sucursal, rubro, período, vencimiento, importe y estado (vencida o pendiente).",
            1600, 674,
        ),
        Captura(
            "tesoreria-disponibilidades",
            "Disponibilidades del período: efectivo de la caja fuerte con saldo inicial, ingresos, egresos y saldo final, y las cuentas bancarias con su total.",
            1600, 839,
        ),
        Captura(
            "tesoreria-reportes",
            "Reportes PDF: situación económica, situación financiera y desglose de deudas, cada uno con su empresa, alcance y período para descargar.",
            1600, 470,
        ),
        Captura(
            "asistencia-por-local",
            "Asistencia por local: cuántos están trabajando ahora y cuántos ficharon hoy, y las personas de un local con la hora desde la que trabajan.",
            1600, 633,
        ),
        Captura(
            "asistencia-horarios",
            "Grilla de horarios de la semana de un local: una fila por persona y una columna por día, con la hora de entrada o Franco.",
            1600, 683,
        ),
        Captura(
            "asistencia-fichar-celular",
            "Pantalla Fichar en el celular: botón para usar la cámara y un campo para escribir los 6 números del carnet.",
            640, 1218, True,
        ),
    ]
}
