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
            "Análisis administrativo: el filtro de sucursales y fechas y las tarjetas de caja fuerte, banco, total consolidado, pendiente de acreditación, deuda pendiente y deuda por urgencia.",
            1600, 963,
        ),
        Captura(
            "tesoreria-inicio",
            "Inicio de tesorería, Disponibilidades a la fecha: cuatro tarjetas con caja fuerte, banco, total de disponibilidades y pendiente de acreditación.",
            1600, 356,
        ),
        Captura(
            "tesoreria-devengado",
            "Devengado y Percibido en la pestaña Devengado: filtro de sucursales y fechas, y los cuadros de ventas, gastos, deuda pendiente sin pagar y margen estimado, cada uno con Ver composición.",
            1600, 826,
        ),
        Captura(
            "tesoreria-percibido",
            "Percibido: Caja ingresos, Caja egresos y Caja neto, el renglón de depósitos y retiros del banco, y Créditos, Débitos y Banco neto.",
            1600, 715,
        ),
        Captura(
            "tesoreria-composicion",
            "Composición de los gastos, comprobante por comprobante: fecha, sucursal, concepto, rubro, proveedor, importe, estado y fecha de pago, origen de los fondos y medio de pago.",
            1600, 584,
        ),
        Captura(
            "tesoreria-libro",
            "Ingresos y egresos de caja fuerte: totales del período y el libro con fecha, sucursal, concepto, ingresos, egresos y saldo acumulado.",
            1600, 953,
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
            "caja-abrir",
            "Formulario Abrir caja de un cajero: responsable, sucursal, turno, fecha operativa y efectivo inicial.",
            1600, 819,
        ),
        Captura(
            "caja-cerrar",
            "Cerrar caja con el saldo físico escrito: la previsualización del cierre muestra saldo esperado, saldo físico y diferencia.",
            1600, 989,
        ),
        Captura(
            "caja-rechazada",
            "La caja de un cajero devuelta por rechazo: cartel «Validación de efectivo rechazada» con el motivo y quién la rechazó.",
            1600, 683,
        ),
        Captura(
            "caja-seguimiento",
            "Seguimiento de cajas de un cajero: una caja devuelta por rechazo, con el botón Retomar carga, y otra con el efectivo validado.",
            1600, 936,
        ),
        Captura(
            "tesoreria-pagar-transferencia",
            "Pagar deudas con esta transferencia: importe de la transferencia, lo que queda por asignar y las facturas impagas del proveedor para tildar.",
            1600, 1207,
        ),
        Captura(
            "tesoreria-pago-proveedor",
            "Pagar facturas de un proveedor: datos del pago (medio, cuenta, fecha y referencia) y sus facturas impagas, con el importe a pagar de cada una.",
            1600, 1722,
        ),
        Captura(
            "tesoreria-bancos",
            "Movimientos bancarios de un día: totales del filtro y la lista, con un débito marcado como pendiente de imputar.",
            1600, 771,
        ),
        Captura(
            "tesoreria-caja-fuerte",
            "Libro de efectivo central del mes: totales de ingresos y egresos y los movimientos, con pagos a proveedores e ingresos por cierre de cajas.",
            1600, 1204,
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
