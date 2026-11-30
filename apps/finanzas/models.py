from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.catalogo.consultas import formato_clp


class MovimientoFinanciero(models.Model):
    """Movimiento de caja manual o de demostración.

    Los ingresos comerciales reales siguen en VentaPedido.
    Las compras de insumos reales siguen en Abastecimiento.
    Las mermas no se duplican aquí: viven en Merma.
    """

    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        EGRESO = "egreso", "Egreso"

    class Categoria(models.TextChoices):
        ALQUILER = "alquiler", "Alquiler"
        SERVICIOS = "servicios", "Servicios"
        INSUMOS = "insumos", "Insumos y materiales"
        TRANSPORTE = "transporte", "Transporte"
        MARKETING = "marketing", "Marketing"
        EQUIPAMIENTO = "equipamiento", "Equipamiento"
        OTROS = "otros", "Otros"
        DEMOSTRACION = "demostracion", "Demostración histórica"

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    categoria = models.CharField(max_length=20, choices=Categoria.choices, default=Categoria.OTROS)
    concepto = models.CharField(max_length=160)
    monto = models.DecimalField("monto (CLP)", max_digits=12, decimal_places=0)
    fecha = models.DateField(default=timezone.localdate)
    nota = models.CharField(max_length=500, blank=True)
    es_demostracion = models.BooleanField(
        "registro de demostración",
        default=False,
        help_text="No forma parte de la contabilidad comercial real.",
    )
    clave_demo = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="Identificador estable para cargas idempotentes de demostración.",
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_financieros",
    )
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "movimiento financiero"
        verbose_name_plural = "movimientos financieros"
        ordering = ["-fecha", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(monto__gt=0),
                name="finanzas_monto_positivo",
            ),
            models.UniqueConstraint(
                fields=["clave_demo"],
                condition=~models.Q(clave_demo=""),
                name="finanzas_clave_demo_unica",
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.concepto}"

    def clean(self):
        super().clean()
        if self.monto is not None and self.monto <= 0:
            raise ValidationError({"monto": "El monto debe ser mayor que cero."})
        # Los registros de presentación pueden usar categorías comerciales normales
        # (insumos, arriendo, etc.); el aislamiento va por es_demostracion.
        if not self.es_demostracion and self.categoria == self.Categoria.DEMOSTRACION:
            raise ValidationError(
                {"categoria": "Esa categoría no está disponible para operaciones comerciales."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def monto_texto(self):
        return formato_clp(self.monto)


class Merma(models.Model):
    """Pérdida de insumo con descuento de inventario y valorización opcional.

    No crea un egreso de caja: el dinero ya se contabilizó en la compra.
    Si no hay precio conocido, queda pendiente de valorización.
    """

    insumo = models.ForeignKey(
        "inventario.Insumo",
        on_delete=models.PROTECT,
        related_name="mermas",
    )
    cantidad = models.DecimalField(max_digits=12, decimal_places=3)
    fecha = models.DateField(default=timezone.localdate)
    motivo = models.CharField(max_length=500)
    monto_valorizado = models.DecimalField(
        "valorización (CLP)",
        max_digits=12,
        decimal_places=0,
        null=True,
        blank=True,
        help_text="Vacío si el costo unitario aún no se conoce.",
    )
    movimiento = models.OneToOneField(
        "inventario.MovimientoInventario",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="merma",
        help_text="Ajuste de inventario asociado. Vacío en registros solo de demostración.",
    )
    es_demostracion = models.BooleanField(default=False)
    clave_demo = models.CharField(max_length=64, blank=True, default="")
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mermas_registradas",
    )
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "merma"
        verbose_name_plural = "mermas"
        ordering = ["-fecha", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(cantidad__gt=0), name="finanzas_merma_cantidad_positiva"),
            models.CheckConstraint(
                condition=models.Q(monto_valorizado__isnull=True) | models.Q(monto_valorizado__gte=0),
                name="finanzas_merma_monto_valido",
            ),
            models.UniqueConstraint(
                fields=["clave_demo"],
                condition=~models.Q(clave_demo=""),
                name="finanzas_merma_clave_demo_unica",
            ),
        ]

    def __str__(self):
        return f"Merma {self.insumo} · {self.cantidad}"

    @property
    def pendiente_valorizacion(self):
        return self.monto_valorizado is None

    def monto_texto(self):
        if self.monto_valorizado is None:
            return "Pendiente de valorización"
        return formato_clp(self.monto_valorizado)

    def clean(self):
        super().clean()
        if self.cantidad is not None and self.cantidad <= 0:
            raise ValidationError({"cantidad": "La cantidad debe ser mayor que cero."})
        if self.es_demostracion and self.movimiento_id:
            raise ValidationError("Una merma de demostración no debe descontar inventario comercial.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
