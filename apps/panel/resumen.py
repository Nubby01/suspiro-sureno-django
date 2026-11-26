"""Indicadores del panel de gestión."""

from django.db.models import F, Sum

from apps.cotizaciones.models import Cotizacion, LineaCotizacion
from apps.inventario.models import Insumo
from apps.pedidos.models import Pedido


def resumen_gestion():
    cotizaciones = Cotizacion.objects.all()
    pedidos = Pedido.objects.all()
    return {
        "cotizaciones_abiertas": cotizaciones.filter(estado__in=Cotizacion.ABIERTAS).count(),
        "pedidos": {
            "recibido": pedidos.filter(estado=Pedido.Estado.RECIBIDO).count(),
            "en_preparacion": pedidos.filter(estado=Pedido.Estado.EN_PREPARACION).count(),
            "listo": pedidos.filter(estado=Pedido.Estado.LISTO).count(),
            "entregado": pedidos.filter(estado=Pedido.Estado.ENTREGADO).count(),
        },
        "alertas_stock": list(
            Insumo.objects.filter(activo=True, existencia__lte=F("stock_minimo")).order_by("existencia", "nombre")
        ),
        "bajos": Insumo.objects.filter(activo=True, existencia__lte=F("stock_minimo")).count(),
        "recientes": list(pedidos.select_related("cotizacion").order_by("-creada")[:5]),
        "solicitados": list(
            LineaCotizacion.objects.values("nombre_producto")
            .annotate(total=Sum("cantidad"))
            .order_by("-total", "nombre_producto")[:5]
        ),
    }
