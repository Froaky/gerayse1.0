from datetime import date

from django.db import models


class ConfiguracionSistema(models.Model):
    """Configuracion global del sistema que edita el superusuario desde /admin/.

    Es un singleton (siempre ``pk=1``): hay una sola fila y ``cargar()`` la crea
    con los valores por defecto la primera vez que alguien la necesita.
    """

    mes_pagado = models.DateField(
        "Último mes pagado",
        null=True,
        blank=True,
        help_text=(
            "Desde el día siguiente al vencimiento, si el mes no figura pagado, la "
            "administración y tesorería ven en rojo que el servicio de alojamiento está "
            "vencido, todos los días. Al cobrar, elija el mes pagado y el aviso se quita. "
            "Si se registra antes del vencimiento, tampoco aparece el aviso de ese mes."
        ),
    )
    aviso_vencimiento_activo = models.BooleanField(
        "Mostrar aviso de vencimiento del servicio",
        default=True,
        help_text=(
            "Si se destilda, no se muestran ni el aviso mensual de vencimiento ni el de "
            "servicio vencido por el mes impago. Volver a tildarlo los reactiva. No apaga "
            "el tilde \"Servicio vencido\"."
        ),
    )
    servicio_vencido = models.BooleanField(
        "Servicio vencido",
        default=False,
        help_text=(
            "Si se tilda, todos los días se muestra en rojo a la administración y a tesorería "
            "que el servicio de alojamiento está vencido, hasta que se destilde, aunque el mes "
            "figure pagado. No bloquea ninguna operación."
        ),
    )

    class Meta:
        verbose_name = "configuración del sistema"
        verbose_name_plural = "configuración del sistema"

    def __str__(self):
        return "Configuración del sistema"

    def save(self, *args, **kwargs):
        self.pk = 1
        if self.mes_pagado:
            self.mes_pagado = self.mes_pagado.replace(day=1)  # cuenta el mes, no el dia
        kwargs["force_insert"] = False  # una segunda creacion actualiza la fila unica
        super().save(*args, **kwargs)

    @classmethod
    def cargar(cls) -> "ConfiguracionSistema":
        configuracion, _ = cls.objects.get_or_create(pk=1)
        return configuracion

    @classmethod
    def aviso_vencimiento_habilitado(cls) -> bool:
        """Lectura sin escribir: una sola consulta, y sin fila vale el default (activo)."""
        return cls.estado_de_avisos()[0]

    @classmethod
    def estado_de_avisos(cls) -> tuple[bool, bool, date | None]:
        """``(aviso mensual activo, servicio vencido, mes pagado)`` en una consulta, sin crear la fila.

        Sin fila valen los defaults: aviso mensual activo, sin el tilde de vencido y
        ningun mes registrado como pagado.
        """
        fila = (
            cls.objects.filter(pk=1)
            .values_list("aviso_vencimiento_activo", "servicio_vencido", "mes_pagado")
            .first()
        )
        return (True, False, None) if fila is None else fila
