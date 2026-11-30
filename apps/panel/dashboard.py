"""Lecturas del dashboard, sin alterar pedidos ni registrar datos de visitantes."""
from datetime import timedelta

from django.db.models import Count, Sum, Min, F
from django.utils import timezone

from apps.cotizaciones.models import Cotizacion
from apps.finanzas.servicios import evolucion_mensual, resumen_finanzas
from apps.pedidos.models import EventoPedido, LineaPedido, Pedido
from apps.pedidos.models import VentaPedido
from apps.catalogo.consultas import formato_clp
from .demostracion import criterio_demo, incluye_presentacion, origen_finanzas_desde_request


def entregados_en_periodo(pedidos, desde, hasta):
    # El historial aporta la fecha de entrega; una asignación posterior también
    # produce un evento, pero no debe contarse como una nueva venta.
    eventos = EventoPedido.objects.filter(
        estado_nuevo=Pedido.Estado.ENTREGADO,
        creada__gte=desde, creada__lte=hasta,
    ).exclude(estado_anterior=Pedido.Estado.ENTREGADO)
    return pedidos.filter(estado=Pedido.Estado.ENTREGADO, pk__in=eventos.values("pedido_id"))


def dashboard_gestion(request=None):
    ahora = timezone.now()
    desde = ahora - timedelta(days=30)
    pedidos = Pedido.objects.all()
    if not incluye_presentacion(request):
        pedidos = pedidos.exclude(criterio_demo("cotizacion__observaciones"))
    primeras_preparaciones = EventoPedido.objects.filter(estado_nuevo=Pedido.Estado.LISTO).exclude(
        estado_anterior=F("estado_nuevo")
    ).order_by().values("pedido_id").annotate(primera=Min("creada")).filter(primera__gte=desde, primera__lte=ahora)
    preparados = list(LineaPedido.objects.filter(pedido__in=pedidos,
        pedido_id__in=primeras_preparaciones.values("pedido_id"))
        .values("variante_id", "nombre_producto", "nombre_variante")
        .annotate(unidades=Sum("cantidad")).order_by("-unidades", "nombre_producto", "variante_id")[:5])
    ventas = VentaPedido.objects.filter(pedido__in=pedidos, fecha__gte=desde, fecha__lte=ahora)
    total_ingresos = ventas.aggregate(total=Sum("total"))["total"] or 0
    cantidad_ventas = ventas.count()
    productos = list(
        LineaPedido.objects.filter(pedido_id__in=ventas.values("pedido_id"))
        .values("nombre_producto").annotate(unidades=Sum("cantidad"))
        .order_by("-unidades", "nombre_producto")[:5]
    )
    maximo = max((p["unidades"] for p in productos), default=0)
    for producto in productos:
        producto["porcentaje"] = round(producto["unidades"] * 100 / maximo) if maximo else 0
    cotizaciones = Cotizacion.objects.all()
    if not incluye_presentacion(request):
        cotizaciones = cotizaciones.exclude(criterio_demo("observaciones"))
    return {
        "ventas": cantidad_ventas,
        "preparados": preparados,
        "ingresos": formato_clp(total_ingresos),
        "ticket_promedio": formato_clp(
            (total_ingresos / cantidad_ventas) if cantidad_ventas else 0
        ),
        "cotizaciones": cotizaciones.filter(creada__gte=desde, creada__lte=ahora).count(),
        "productos": productos,
        "desde": desde, "hasta": ahora,
        "periodo": "30",
    }


def estado_financiero_inicio(*, periodo="30", origen=None, request=None):
    """Resumen compacto reutilizando servicios de Finanzas (mismos números)."""
    if origen is None:
        origen = origen_finanzas_desde_request(request) if request is not None else "reales"
    resumen = resumen_finanzas(periodo=periodo, origen=origen)
    evolucion = evolucion_mensual(origen=origen, meses=6)
    return {
        "periodo": resumen["periodo"],
        "origen": resumen["origen"],
        "desde": resumen["desde"],
        "hasta": resumen["hasta"],
        "ingresos": resumen["total_ingresos"],
        "egresos": resumen["total_egresos"],
        "flujo_neto": resumen["flujo_neto"],
        "mermas": resumen["mermas_valorizadas"],
        "mermas_count": resumen["mermas_count"],
        "ventas": resumen["ventas"],
        "ingresos_texto": resumen["ingresos_texto"],
        "egresos_texto": resumen["egresos_texto"],
        "flujo_texto": resumen["flujo_texto"],
        "mermas_texto": resumen["mermas_valorizadas_texto"],
        "evolucion": evolucion,
        "query": f"periodo={resumen['periodo']}&origen={resumen['origen']}",
    }


def dashboard_trabajo(usuario):
    # Se filtra SIEMPRE por responsable, incluso si entra una administradora.
    pedidos = Pedido.objects.filter(responsable=usuario).exclude(
        criterio_demo("cotizacion__observaciones")
    )
    estados = {
        fila["estado"]: fila["cantidad"]
        for fila in pedidos.values("estado").annotate(cantidad=Count("pk"))
    }
    activos = pedidos.filter(estado__in=(Pedido.Estado.RECIBIDO, Pedido.Estado.EN_PREPARACION, Pedido.Estado.LISTO))
    ahora = timezone.now()
    return {
        "asignados": activos.count(),
        "recibidos": estados.get(Pedido.Estado.RECIBIDO, 0),
        "preparacion": estados.get(Pedido.Estado.EN_PREPARACION, 0),
        "listos": estados.get(Pedido.Estado.LISTO, 0),
        "entregados": entregados_en_periodo(pedidos, ahora - timedelta(days=30), ahora).count(),
        "pedidos": list(activos.prefetch_related("lineas").order_by("creada", "id")[:5]),
    }
