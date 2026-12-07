from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Sum
from django.db.models.functions import Lower
from django.utils import timezone


class Empresa(models.Model):
    nombre = models.CharField(max_length=160, unique=True)
    identificador_fiscal = models.CharField(max_length=40, blank=True, null=True, unique=True)
    activa = models.BooleanField(default=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]

    def clean(self) -> None:
        self.nombre = (self.nombre or "").strip()
        if not self.nombre:
            raise ValidationError({"nombre": "El nombre de la empresa es obligatorio."})
        if self.identificador_fiscal:
            self.identificador_fiscal = self.identificador_fiscal.strip().upper()

    def __str__(self) -> str:
        return self.nombre


class Sucursal(models.Model):
    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sucursales",
    )
    nombre = models.CharField(max_length=120, unique=True)
    codigo = models.CharField(max_length=20, unique=True)
    razon_social = models.CharField(max_length=160, default="")
    activa = models.BooleanField(default=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]

    def clean(self) -> None:
        self.nombre = (self.nombre or "").strip()
        self.codigo = (self.codigo or "").strip().upper()
        self.razon_social = (self.razon_social or "").strip()
        errors = {}
        if not self.nombre:
            errors["nombre"] = "El nombre de la sucursal es obligatorio."
        if not self.codigo:
            errors["codigo"] = "El codigo de la sucursal es obligatorio."
        if not self.razon_social:
            errors["razon_social"] = "La razon social es obligatoria."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.codigo} - {self.nombre}"


class Turno(models.Model):
    class Tipo(models.TextChoices):
        MANANA = "TM", "Turno Mañana"
        TARDE = "TT", "Turno Tarde"

    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="turnos")
    tipo = models.CharField(max_length=2, choices=Tipo.choices)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="turnos_creados",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["empresa__nombre", "tipo"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "tipo"],
                name="unique_turno_per_empresa",
                violation_error_message="Ya existe ese turno para esta empresa.",
            ),
        ]
        indexes = [
            models.Index(fields=["empresa", "tipo"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} — {self.empresa}"


class Caja(models.Model):
    class Estado(models.TextChoices):
        ABIERTA = "ABIERTA", "Abierta"
        CERRADA = "CERRADA", "Cerrada"
        ANULADA = "ANULADA", "Anulada"

    # EP-13: una caja con efectivo no contabiliza en ningun total del sistema
    # hasta que un usuario con permiso la valide contra el efectivo fisico.
    class ValidacionEstado(models.TextChoices):
        NO_REQUERIDA = "NO_REQUERIDA", "No requiere validación"
        PENDIENTE = "PENDIENTE", "Pendiente de validación"
        RECHAZADA = "RECHAZADA", "Validación rechazada"
        VALIDADA = "VALIDADA", "Validada"

    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="cajas")
    turno = models.ForeignKey(Turno, on_delete=models.PROTECT, related_name="cajas")
    fecha_operativa = models.DateField()
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cajas",
    )
    monto_inicial = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ABIERTA)
    abierta_en = models.DateTimeField(auto_now_add=True)
    cerrada_en = models.DateTimeField(null=True, blank=True)
    cerrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cajas_cerradas",
    )
    validacion_estado = models.CharField(
        max_length=20,
        choices=ValidacionEstado.choices,
        default=ValidacionEstado.NO_REQUERIDA,
    )
    validada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cajas_validadas",
    )
    validada_en = models.DateTimeField(null=True, blank=True)

    # Estados que excluyen la caja de todo saldo, snapshot, reporte o alerta.
    VALIDACION_BLOQUEA_TOTALES = (
        ValidacionEstado.PENDIENTE,
        ValidacionEstado.RECHAZADA,
    )

    class Meta:
        ordering = ["-abierta_en", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "turno", "sucursal", "fecha_operativa"],
                condition=Q(estado="ABIERTA"),
                name="unique_open_box_by_user_turn_branch_date",
                violation_error_message="Ya existe una caja abierta para ese usuario en este turno, sucursal y fecha.",
            ),
            models.CheckConstraint(
                check=Q(monto_inicial__gte=0),
                name="box_initial_amount_non_negative",
                violation_error_message="El monto inicial de la caja no puede ser negativo.",
            ),
        ]
        indexes = [
            models.Index(fields=["sucursal", "estado"]),
            models.Index(fields=["usuario", "estado"]),
            models.Index(fields=["fecha_operativa", "sucursal"]),
            models.Index(fields=["estado", "validacion_estado"]),
        ]

    @property
    def saldo_esperado(self) -> Decimal:
        movimientos = self.movimientos.filter(
            impacta_saldo_caja=True,
            estado=MovimientoCaja.Estado.REGISTRADO,
        ).exclude(
            tipo=MovimientoCaja.Tipo.APERTURA
        )
        ingresos = movimientos.filter(sentido=MovimientoCaja.Sentido.INGRESO).aggregate(
            total=Sum("monto")
        )["total"] or Decimal("0.00")
        egresos = movimientos.filter(sentido=MovimientoCaja.Sentido.EGRESO).aggregate(
            total=Sum("monto")
        )["total"] or Decimal("0.00")
        return self.monto_inicial + ingresos - egresos

    def saldo_esperado_segun(self, movimientos) -> Decimal:
        """El mismo saldo que `saldo_esperado`, sumado en memoria.

        `movimientos` tienen que ser TODOS los de la caja, ya leidos (por ejemplo
        con un prefetch). Es para los listados: `saldo_esperado` hace dos
        consultas por caja. La regla es la de arriba y hay un test que exige que
        den lo mismo (`cashops.tests_seguimiento`): si cambia una, cambia la otra.
        """
        ingresos = Decimal("0.00")
        egresos = Decimal("0.00")
        for movimiento in movimientos:
            if (
                not movimiento.impacta_saldo_caja
                or movimiento.estado != MovimientoCaja.Estado.REGISTRADO
                or movimiento.tipo == MovimientoCaja.Tipo.APERTURA
            ):
                continue
            if movimiento.sentido == MovimientoCaja.Sentido.INGRESO:
                ingresos += movimiento.monto
            elif movimiento.sentido == MovimientoCaja.Sentido.EGRESO:
                egresos += movimiento.monto
        return self.monto_inicial + ingresos - egresos

    def __str__(self) -> str:
        return f"Caja {self.id} - {self.usuario}"


class Transferencia(models.Model):
    class Tipo(models.TextChoices):
        ENTRE_CAJAS = "ENTRE_CAJAS", "Entre cajas"
        ENTRE_SUCURSALES = "ENTRE_SUCURSALES", "Entre sucursales"

    class Clase(models.TextChoices):
        DINERO = "DINERO", "Dinero"
        MERCADERIA = "MERCADERIA", "Mercaderia"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    clase = models.CharField(max_length=20, choices=Clase.choices)
    caja_origen = models.ForeignKey(
        Caja,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transferencias_salida",
    )
    caja_destino = models.ForeignKey(
        Caja,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transferencias_entrada",
    )
    sucursal_origen = models.ForeignKey(
        Sucursal,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transferencias_origen",
    )
    sucursal_destino = models.ForeignKey(
        Sucursal,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transferencias_destino",
    )
    monto = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    observacion = models.CharField(max_length=255, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transferencias_creadas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["tipo", "clase"]),
            models.Index(fields=["creado_en"]),
        ]

    def clean(self) -> None:
        errors = {}
        if self.caja_origen and self.caja_destino and self.caja_origen_id == self.caja_destino_id:
            errors["caja_destino"] = "El origen y el destino no pueden ser la misma caja."
        if self.sucursal_origen and self.sucursal_destino and self.sucursal_origen_id == self.sucursal_destino_id:
            errors["sucursal_destino"] = "El origen y el destino no pueden ser la misma sucursal."
        if self.clase == self.Clase.DINERO and (self.monto is None or self.monto <= 0):
            errors["monto"] = "El monto es obligatorio para transferencias de dinero."
        if self.clase == self.Clase.MERCADERIA and not self.observacion:
            errors["observacion"] = "La observacion es obligatoria para mercaderia."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} - {self.get_clase_display()} #{self.id}"


class GrupoRubro(models.Model):
    """Nivel de lectura por encima del rubro: junta varios rubros en una sola
    fila de la situacion economica (por ejemplo MATERIA PRIMA con almacen,
    verdura, carne y pollo adentro).

    Es SOLO agrupacion para leer. Un grupo no recibe plata: no se le imputa un
    gasto, ni una deuda, ni un limite. Por eso vive en un modelo aparte y no
    como rubro padre: asi no puede aparecer en ningun selector de rubro y el
    total del grupo siempre es la suma exacta de sus rubros.
    """

    nombre = models.CharField(max_length=120)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Grupo de rubros"
        verbose_name_plural = "Grupos de rubros"
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="unique_rubro_group_name_ci",
                violation_error_message="Ya existe un grupo con ese nombre.",
            ),
        ]
        indexes = [
            models.Index(fields=["activo", "nombre"]),
        ]

    def clean(self) -> None:
        if self.nombre:
            self.nombre = self.nombre.strip()
        if not self.nombre:
            raise ValidationError({"nombre": "El nombre del grupo es obligatorio."})

    def __str__(self) -> str:
        return self.nombre


class RubroOperativo(models.Model):
    nombre = models.CharField(max_length=120)
    grupo = models.ForeignKey(
        GrupoRubro,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rubros",
        verbose_name="Grupo de lectura",
        help_text="Opcional. Si tiene grupo, el rubro se muestra dentro de ese grupo en la situacion economica.",
    )
    activo = models.BooleanField(default=True)
    es_sistema = models.BooleanField(default=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="unique_operational_category_name_ci",
                violation_error_message="Ya existe un rubro con ese nombre.",
            ),
        ]
        indexes = [
            models.Index(fields=["activo", "nombre"]),
            models.Index(fields=["grupo", "nombre"]),
        ]

    def clean(self) -> None:
        if self.nombre:
            self.nombre = self.nombre.strip()
        if not self.nombre:
            raise ValidationError({"nombre": "El nombre del rubro es obligatorio."})

    @property
    def grupo_de_lectura(self):
        """Grupo con el que se agrupa este rubro, o None si va como fila propia.

        Un grupo desactivado no agrupa: sus rubros vuelven al listado sueltos
        sin perder importes.
        """
        grupo = self.grupo if self.grupo_id else None
        if grupo is None or not grupo.activo:
            return None
        return grupo

    def __str__(self) -> str:
        return self.nombre


class CanalIngreso(models.Model):
    codigo = models.CharField(max_length=40, unique=True)
    nombre = models.CharField(max_length=100)
    impacta_saldo_caja = models.BooleanField(default=False)
    excluir_de_totales = models.BooleanField(
        default=False,
        help_text="Si está activo, los ingresos de este canal NO se suman al total de ventas digitales ni al efectivo.",
    )
    es_sistema = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    orden = models.IntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]

    def clean(self) -> None:
        if self.codigo:
            self.codigo = self.codigo.strip().upper()
        if not self.codigo:
            raise ValidationError({"codigo": "El código es obligatorio."})
        if self.nombre:
            self.nombre = self.nombre.strip()
        if not self.nombre:
            raise ValidationError({"nombre": "El nombre es obligatorio."})

    def __str__(self) -> str:
        return self.nombre


class Producto(models.Model):
    nombre = models.CharField(max_length=120)
    rubro = models.ForeignKey(RubroOperativo, on_delete=models.PROTECT, related_name="productos")
    precio_referencia = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="unique_product_name_ci",
                violation_error_message="Ya existe un producto con ese nombre.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.rubro.nombre})"


class LimiteRubroOperativo(models.Model):
    rubro = models.ForeignKey(RubroOperativo, on_delete=models.CASCADE, related_name="limites")
    sucursal = models.ForeignKey(
        Sucursal,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="limites_rubros_operativos",
    )
    porcentaje_maximo = models.DecimalField(max_digits=6, decimal_places=2)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["rubro__nombre", "sucursal__nombre", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["rubro", "sucursal"],
                condition=Q(sucursal__isnull=False),
                name="unique_operational_limit_by_branch",
                violation_error_message="Ya existe un límite para ese rubro en esa sucursal.",
            ),
            models.UniqueConstraint(
                fields=["rubro"],
                condition=Q(sucursal__isnull=True),
                name="unique_operational_limit_global",
                violation_error_message="Ya existe un límite global para ese rubro.",
            ),
            models.CheckConstraint(
                check=Q(porcentaje_maximo__gt=0),
                name="operational_limit_positive",
                violation_error_message="El porcentaje máximo debe ser mayor que cero.",
            ),
            models.CheckConstraint(
                check=Q(porcentaje_maximo__lte=100),
                name="operational_limit_max_100",
                violation_error_message="El porcentaje máximo no puede superar 100%.",
            ),
        ]
        indexes = [
            models.Index(fields=["sucursal", "rubro"]),
        ]

    def clean(self) -> None:
        if self.porcentaje_maximo is not None and self.porcentaje_maximo <= 0:
            raise ValidationError({"porcentaje_maximo": "El porcentaje maximo debe ser mayor que cero."})
        if self.porcentaje_maximo is not None and self.porcentaje_maximo > Decimal("100.00"):
            raise ValidationError({"porcentaje_maximo": "El porcentaje maximo no puede superar 100%."})

    def __str__(self) -> str:
        scope = self.sucursal.nombre if self.sucursal_id else "Global"
        return f"{self.rubro} - {scope} ({self.porcentaje_maximo}%)"


class MovimientoCaja(models.Model):
    class Tipo(models.TextChoices):
        APERTURA = "APERTURA", "Apertura"
        INGRESO_EFECTIVO = "INGRESO_EFECTIVO", "Ingreso efectivo"
        GASTO = "GASTO", "Gasto"
        VENTA_TARJETA = "VENTA_TARJETA", "Venta tarjeta (POS)"
        VENTA_TRANSFERENCIA = "VENTA_TRANSFERENCIA", "Venta transferencia"
        VENTA_PEDIDOSYA = "VENTA_PEDIDOSYA", "Venta PedidosYa"
        VENTA_QR = "VENTA_QR", "Venta QR / MercadoPago"
        TRANSFERENCIA_SALIDA = "TRANSFERENCIA_SALIDA", "Transferencia salida"
        TRANSFERENCIA_ENTRADA = "TRANSFERENCIA_ENTRADA", "Transferencia entrada"
        TRANSFERENCIA_SUCURSAL_SALIDA = "TRANSFERENCIA_SUCURSAL_SALIDA", "Transferencia sucursal salida"
        TRANSFERENCIA_SUCURSAL_ENTRADA = "TRANSFERENCIA_SUCURSAL_ENTRADA", "Transferencia sucursal entrada"
        AJUSTE_CIERRE = "AJUSTE_CIERRE", "Ajuste de cierre"

    class Sentido(models.TextChoices):
        INGRESO = "INGRESO", "Ingreso"
        EGRESO = "EGRESO", "Egreso"

    class Estado(models.TextChoices):
        REGISTRADO = "REGISTRADO", "Registrado"
        ANULADO = "ANULADO", "Anulado"

    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=40)
    sentido = models.CharField(max_length=10, choices=Sentido.choices)
    monto = models.DecimalField(max_digits=14, decimal_places=2)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.REGISTRADO)
    impacta_saldo_caja = models.BooleanField(default=True)
    categoria = models.CharField(max_length=80, blank=True)
    observacion = models.CharField(max_length=255, blank=True)
    rubro_operativo = models.ForeignKey(
        RubroOperativo,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movimientos",
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos",
    )
    transferencia = models.ForeignKey(
        Transferencia,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos",
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_creados",
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_actualizados",
    )
    actualizado_en = models.DateTimeField(auto_now=True)
    anulado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_anulados",
    )
    anulado_en = models.DateTimeField(null=True, blank=True)
    motivo_anulacion = models.TextField(blank=True)
    # Token del envio que creo el movimiento, unico por render de formulario.
    # Si vuelve el mismo token (doble click, reintento despues de un timeout,
    # volver atras y reenviar), el servicio devuelve el movimiento ya creado en
    # lugar de grabar otro. Nulo en los movimientos historicos y en las altas
    # que no nacen de un formulario (apertura, cierre, contrapartidas).
    token_alta = models.UUIDField(
        null=True,
        blank=True,
        editable=False,
        verbose_name="Token de alta",
    )

    class Meta:
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["caja", "tipo"]),
            models.Index(fields=["caja", "estado"]),
            models.Index(fields=["caja", "creado_en"]),
            models.Index(fields=["caja", "impacta_saldo_caja", "creado_en"]),
            models.Index(fields=["tipo", "rubro_operativo"]),
        ]
        constraints = [
            models.CheckConstraint(
                check=Q(monto__gt=0),
                name="movement_amount_positive",
                violation_error_message="El monto del movimiento debe ser mayor que cero.",
            ),
            models.CheckConstraint(
                check=~Q(tipo="GASTO") | Q(rubro_operativo__isnull=False),
                name="expense_requires_operational_category",
                violation_error_message="El rubro es obligatorio para gastos operativos.",
            ),
            # Ultima linea de defensa contra el alta duplicada: si dos envios
            # simultaneos del mismo formulario pasan el chequeo del servicio, la
            # base rechaza al segundo. Parcial para no tocar las filas historicas
            # ni las altas sin token.
            models.UniqueConstraint(
                fields=["token_alta"],
                condition=Q(token_alta__isnull=False),
                name="unique_movement_creation_token",
                violation_error_message="Este movimiento ya fue registrado.",
            ),
        ]

    def clean(self) -> None:
        if self.monto is not None and self.monto <= 0:
            raise ValidationError({"monto": "El monto debe ser mayor que cero."})
        if self.tipo == self.Tipo.GASTO and not self.rubro_operativo_id:
            raise ValidationError({"rubro_operativo": "El rubro es obligatorio para gastos operativos."})
        if self.tipo == self.Tipo.VENTA_TARJETA and self.impacta_saldo_caja:
            raise ValidationError(
                {"impacta_saldo_caja": "Las ventas por tarjeta no pueden impactar saldo de caja."}
            )
        if self.estado == self.Estado.ANULADO and not (self.motivo_anulacion or "").strip():
            raise ValidationError({"motivo_anulacion": "El motivo es obligatorio para anular un movimiento."})
        if (
            self.rubro_operativo_id
            and not self.rubro_operativo.activo
            and not self.rubro_operativo.es_sistema
        ):
            raise ValidationError({"rubro_operativo": "Solo podes usar rubros operativos activos."})

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} {self.monto} - Caja {self.caja_id}"


class MovimientoCajaCorreccion(models.Model):
    class Accion(models.TextChoices):
        EDICION = "EDICION", "Edición"
        ANULACION = "ANULACION", "Anulación"

    movimiento = models.ForeignKey(MovimientoCaja, on_delete=models.PROTECT, related_name="correcciones")
    accion = models.CharField(max_length=12, choices=Accion.choices)
    motivo = models.TextField()
    monto_anterior = models.DecimalField(max_digits=14, decimal_places=2)
    monto_nuevo = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    categoria_anterior = models.CharField(max_length=80, blank=True)
    categoria_nueva = models.CharField(max_length=80, blank=True)
    observacion_anterior = models.CharField(max_length=255, blank=True)
    observacion_nueva = models.CharField(max_length=255, blank=True)
    rubro_operativo_anterior = models.ForeignKey(
        RubroOperativo,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="correcciones_como_anterior",
    )
    rubro_operativo_nuevo = models.ForeignKey(
        RubroOperativo,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="correcciones_como_nuevo",
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="correcciones_caja_creadas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["movimiento", "creado_en"]),
            models.Index(fields=["accion", "creado_en"]),
        ]

    def clean(self) -> None:
        if not (self.motivo or "").strip():
            raise ValidationError({"motivo": "El motivo de la corrección es obligatorio."})

    def __str__(self) -> str:
        return f"{self.get_accion_display()} movimiento {self.movimiento_id}"


class CajaCorreccion(models.Model):
    class Accion(models.TextChoices):
        EDICION = "EDICION", "Edición"
        ANULACION = "ANULACION", "Anulación"

    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, related_name="correcciones")
    accion = models.CharField(max_length=12, choices=Accion.choices)
    motivo = models.TextField()
    estado_anterior = models.CharField(max_length=10, choices=Caja.Estado.choices)
    estado_nuevo = models.CharField(max_length=10, choices=Caja.Estado.choices)
    usuario_anterior = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="correcciones_caja_usuario_anterior",
    )
    usuario_nuevo = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="correcciones_caja_usuario_nuevo",
    )
    sucursal_anterior = models.ForeignKey(
        Sucursal,
        on_delete=models.PROTECT,
        related_name="correcciones_caja_sucursal_anterior",
    )
    sucursal_nueva = models.ForeignKey(
        Sucursal,
        on_delete=models.PROTECT,
        related_name="correcciones_caja_sucursal_nueva",
    )
    turno_anterior = models.ForeignKey(
        Turno,
        on_delete=models.PROTECT,
        related_name="correcciones_caja_turno_anterior",
    )
    turno_nuevo = models.ForeignKey(
        Turno,
        on_delete=models.PROTECT,
        related_name="correcciones_caja_turno_nuevo",
    )
    fecha_operativa_anterior = models.DateField()
    fecha_operativa_nueva = models.DateField()
    monto_inicial_anterior = models.DecimalField(max_digits=14, decimal_places=2)
    monto_inicial_nuevo = models.DecimalField(max_digits=14, decimal_places=2)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="correcciones_caja_completa_creadas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["caja", "creado_en"]),
            models.Index(fields=["accion", "creado_en"]),
        ]

    def clean(self) -> None:
        if not (self.motivo or "").strip():
            raise ValidationError({"motivo": "El motivo es obligatorio."})

    def __str__(self) -> str:
        return f"{self.get_accion_display()} caja {self.caja_id}"


class CierreCaja(models.Model):
    class Estado(models.TextChoices):
        AUTO = "AUTO", "Auto"
        JUSTIFICADO = "JUSTIFICADO", "Justificado"

    caja = models.OneToOneField(Caja, on_delete=models.PROTECT, related_name="cierre")
    saldo_esperado = models.DecimalField(max_digits=14, decimal_places=2)
    saldo_fisico = models.DecimalField(max_digits=14, decimal_places=2)
    diferencia = models.DecimalField(max_digits=14, decimal_places=2)
    estado = models.CharField(max_length=15, choices=Estado.choices)
    ajuste_movimiento = models.ForeignKey(
        MovimientoCaja,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cierres_ajustados",
    )
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cierres_realizados",
    )
    cerrado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cerrado_en", "-id"]
        indexes = [
            models.Index(fields=["estado", "cerrado_en"]),
        ]

    def __str__(self) -> str:
        return f"Cierre caja {self.caja_id} - {self.estado}"


class Justificacion(models.Model):
    cierre = models.OneToOneField(CierreCaja, on_delete=models.CASCADE, related_name="justificacion")
    motivo = models.TextField()
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="justificaciones_creadas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en", "-id"]

    def __str__(self) -> str:
        return f"Justificacion cierre {self.cierre_id}"


class CajaValidacion(models.Model):
    """EP-13: bitacora auditada de validaciones y rechazos de efectivo por caja."""

    class Accion(models.TextChoices):
        VALIDACION = "VALIDACION", "Validación"
        RECHAZO = "RECHAZO", "Rechazo"
        # La reversion deshace una validacion hecha por error: la validacion
        # original NO se borra, queda este evento nuevo al lado en la bitacora.
        REVERSION = "REVERSION", "Reversión de validación"
        # Correccion del efectivo declarado en el cierre (error de conteo):
        # el valor anterior y el nuevo quedan en el motivo del evento.
        CORRECCION = "CORRECCION", "Corrección del efectivo declarado"

    caja = models.ForeignKey(Caja, on_delete=models.CASCADE, related_name="validaciones")
    accion = models.CharField(max_length=15, choices=Accion.choices)
    motivo = models.TextField(blank=True)
    efectivo_esperado = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="validaciones_de_caja",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["caja", "accion"]),
        ]

    def clean(self) -> None:
        super().clean()
        if self.accion == self.Accion.RECHAZO and not (self.motivo or "").strip():
            raise ValidationError({"motivo": "El motivo es obligatorio para rechazar una validación."})

    def __str__(self) -> str:
        return f"{self.get_accion_display()} caja {self.caja_id}"


class AlertaOperativa(models.Model):
    class Tipo(models.TextChoices):
        DIFERENCIA_GRAVE = "DIFERENCIA_GRAVE", "Diferencia grave"
        RUBRO_EXCEDIDO = "RUBRO_EXCEDIDO", "Rubro excedido"

    tipo = models.CharField(max_length=30, choices=Tipo.choices, default=Tipo.DIFERENCIA_GRAVE)
    cierre = models.ForeignKey(
        CierreCaja,
        on_delete=models.CASCADE,
        related_name="alertas",
        null=True,
        blank=True,
    )
    caja = models.ForeignKey(
        Caja,
        on_delete=models.PROTECT,
        related_name="alertas",
        null=True,
        blank=True,
    )
    turno = models.ForeignKey(
        Turno,
        on_delete=models.PROTECT,
        related_name="alertas",
        null=True,
        blank=True,
    )
    sucursal = models.ForeignKey(
        Sucursal,
        on_delete=models.PROTECT,
        related_name="alertas",
        null=True,
        blank=True,
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="alertas_operativas",
    )
    rubro_operativo = models.ForeignKey(
        RubroOperativo,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="alertas",
    )
    periodo_fecha = models.DateField(null=True, blank=True)
    dedupe_key = models.CharField(max_length=160, null=True, blank=True, unique=True)
    mensaje = models.CharField(max_length=255)
    resuelta = models.BooleanField(default=False)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada_en", "-id"]
        indexes = [
            models.Index(fields=["tipo", "resuelta"]),
            models.Index(fields=["sucursal", "creada_en"]),
            models.Index(fields=["periodo_fecha", "tipo"]),
        ]

    @property
    def alcance_tipo(self) -> str:
        if self.caja_id:
            return "Caja"
        if self.sucursal_id:
            return "Sucursal"
        return "Global"

    @property
    def alcance_detalle(self) -> str:
        if self.caja_id:
            return f"Caja #{self.caja_id}"
        if self.sucursal_id and self.sucursal is not None:
            return self.sucursal.nombre
        return "Global"

    @property
    def turno_resumen(self) -> str:
        if not self.turno_id or self.turno is None:
            return "-"
        return self.turno.get_tipo_display()

    @property
    def usuario_resumen(self) -> str:
        if not self.usuario_id or self.usuario is None:
            return "-"
        return self.usuario.get_username()

    def __str__(self) -> str:
        return self.mensaje
