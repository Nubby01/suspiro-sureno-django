from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("inventario", "0003_abastecimiento_huella_compra_and_more"),
        ("finanzas", "0001_movimiento_financiero"),
    ]

    operations = [
        migrations.CreateModel(
            name="Merma",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cantidad", models.DecimalField(decimal_places=3, max_digits=12)),
                ("fecha", models.DateField(default=django.utils.timezone.localdate)),
                ("motivo", models.CharField(max_length=500)),
                (
                    "monto_valorizado",
                    models.DecimalField(
                        blank=True,
                        decimal_places=0,
                        help_text="Vacío si el costo unitario aún no se conoce.",
                        max_digits=12,
                        null=True,
                        verbose_name="valorización (CLP)",
                    ),
                ),
                ("es_demostracion", models.BooleanField(default=False)),
                ("clave_demo", models.CharField(blank=True, default="", max_length=64)),
                ("creada", models.DateTimeField(auto_now_add=True)),
                (
                    "creado_por",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="mermas_registradas",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "insumo",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="mermas",
                        to="inventario.insumo",
                    ),
                ),
                (
                    "movimiento",
                    models.OneToOneField(
                        blank=True,
                        help_text="Ajuste de inventario asociado. Vacío en registros solo de demostración.",
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="merma",
                        to="inventario.movimientoinventario",
                    ),
                ),
            ],
            options={
                "verbose_name": "merma",
                "verbose_name_plural": "mermas",
                "ordering": ["-fecha", "-id"],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("cantidad__gt", 0)), name="finanzas_merma_cantidad_positiva"),
                    models.CheckConstraint(
                        condition=models.Q(("monto_valorizado__isnull", True), ("monto_valorizado__gte", 0), _connector="OR"),
                        name="finanzas_merma_monto_valido",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("clave_demo", ""), _negated=True),
                        fields=("clave_demo",),
                        name="finanzas_merma_clave_demo_unica",
                    ),
                ],
            },
        ),
    ]
