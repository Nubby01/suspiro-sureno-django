"""Retira registros ilustrativos sin borrar operaciones comerciales.

Elimina cotizaciones/pedidos/ventas con marcador DEMO · Presentación,
movimientos/mermas con clave_demo, clientes presentacion.cli*,
ajustes presentacion-stock-* / presentacion-cad-* (revirtiendo deltas).
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.cotizaciones.models import Cotizacion
from apps.cuentas.models import Usuario
from apps.finanzas.models import Merma, MovimientoFinanciero
from apps.inventario.models import Abastecimiento, Insumo, MovimientoInventario, SalidaLote
from apps.pedidos.models import Pedido, VentaPedido

MARCA = "DEMO · Presentación"


class Command(BaseCommand):
    help = "Elimina el escenario histórico ilustrativo conservando datos comerciales."

    def add_arguments(self, parser):
        parser.add_argument("--confirmar", action="store_true")
        parser.add_argument(
            "--permitir-remoto",
            action="store_true",
            help="Obligatorio en PostgreSQL.",
        )

    @transaction.atomic
    def handle(self, *args, **opciones):
        if connection.vendor != "sqlite" and not opciones.get("permitir_remoto"):
            raise SystemExit("PostgreSQL: añade --permitir-remoto tras autorización explícita.")
        if not opciones.get("confirmar"):
            self.stdout.write(self.style.WARNING("Simulación. Usa --confirmar para borrar el escenario ilustrativo."))
            self._resumen()
            return

        # Revertir ajustes de stock de presentación (delta inverso).
        revertidos = 0
        for mov in MovimientoInventario.objects.filter(
            clave__startswith="presentacion-stock-"
        ).select_related("insumo").order_by("-id"):
            insumo = Insumo.objects.select_for_update().filter(pk=mov.insumo_id).first()
            if insumo is None:
                continue
            nueva = insumo.existencia - mov.cantidad
            if nueva < 0:
                nueva = 0
            Insumo.objects.filter(pk=insumo.pk).update(existencia=nueva)
            SalidaLote.objects.filter(movimiento=mov).delete()
            Abastecimiento.objects.filter(movimiento=mov).delete()
            mov.delete()
            revertidos += 1

        for mov in MovimientoInventario.objects.filter(clave__startswith="presentacion-cad-"):
            SalidaLote.objects.filter(movimiento=mov).delete()
            Abastecimiento.objects.filter(movimiento=mov).delete()
            # Restar la entrada de caducidad
            insumo = Insumo.objects.select_for_update().filter(pk=mov.insumo_id).first()
            if insumo is not None:
                nueva = insumo.existencia - mov.cantidad
                Insumo.objects.filter(pk=insumo.pk).update(existencia=max(nueva, 0))
            mov.delete()
            revertidos += 1

        mermas, _ = Merma.objects.filter(clave_demo__startswith="finanzas-demo-").delete()
        movs, _ = MovimientoFinanciero.objects.filter(clave_demo__startswith="finanzas-demo-").delete()

        ventas = VentaPedido.objects.filter(pedido__cotizacion__observaciones__istartswith=MARCA)
        n_ventas = ventas.count()
        ventas.delete()
        pedidos = Pedido.objects.filter(cotizacion__observaciones__istartswith=MARCA)
        n_pedidos = pedidos.count()
        pedidos.delete()
        cotizaciones = Cotizacion.objects.filter(observaciones__istartswith=MARCA)
        n_cots = cotizaciones.count()
        cotizaciones.delete()
        clientes = Usuario.objects.filter(username__startswith="presentacion.cli")
        n_cli = clientes.count()
        clientes.delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Retiro listo: clientes {n_cli}, cotizaciones {n_cots}, pedidos {n_pedidos}, "
                f"ventas {n_ventas}, MF/mermas {movs}+{mermas}, movimientos stock {revertidos}."
            )
        )

    def _resumen(self):
        self.stdout.write(
            f"Pendiente retirar ≈ "
            f"clientes {Usuario.objects.filter(username__startswith='presentacion.cli').count()}, "
            f"cot {Cotizacion.objects.filter(observaciones__istartswith=MARCA).count()}, "
            f"ped {Pedido.objects.filter(cotizacion__observaciones__istartswith=MARCA).count()}, "
            f"ventas {VentaPedido.objects.filter(pedido__cotizacion__observaciones__istartswith=MARCA).count()}, "
            f"MF {MovimientoFinanciero.objects.filter(clave_demo__startswith='finanzas-demo-').count()}, "
            f"mermas {Merma.objects.filter(clave_demo__startswith='finanzas-demo-').count()}."
        )
