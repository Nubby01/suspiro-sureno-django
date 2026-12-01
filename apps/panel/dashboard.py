"""Lecturas del dashboard, sin alterar pedidos ni registrar datos de visitantes."""
from datetime import datetime, time, timedelta
from urllib.parse import urlencode

from django.db.models import Count, Sum, Min, F
from django.utils import timezone

from apps.cotizaciones.models import Cotizacion
from apps.finanzas.servicios import evolucion_mensual, periodo_desde_parametro, resumen_finanzas
from apps.pedidos.models import EventoPedido, LineaPedido, Pedido
from apps.pedidos.models import VentaPedido
from apps.catalogo.consultas import formato_clp
from .demostracion import criterio_demo, incluye_presentacion, origen_finanzas_desde_request

PERIODOS_INICIO = (
    ("dia", "Hoy"),
    ("semana", "Semana"),
    ("mes", "Mes"),
    ("30", "30 días"),
    ("90", "90 días"),
)

ETIQUETAS_PERIODO = {
    "dia": "Hoy",
    "semana": "Últimos 7 días",
    "mes": "Este mes",
    "anio": "Este año",
    "30": "Últimos 30 días",
    "90": "Últimos 90 días",
    "rango": "Fechas seleccionadas",
}


def entregados_en_periodo(pedidos, desde, hasta):
    # El historial aporta la fecha de entrega; una asignación posterior también
    # produce un evento, pero no debe contarse como una nueva venta.
    eventos = EventoPedido.objects.filter(
        estado_nuevo=Pedido.Estado.ENTREGADO,
        creada__gte=desde, creada__lte=hasta,
    ).exclude(estado_anterior=Pedido.Estado.ENTREGADO)
    return pedidos.filter(estado=Pedido.Estado.ENTREGADO, pk__in=eventos.values("pedido_id"))


def _limites_datetime(desde_fecha, hasta_fecha):
    zona = timezone.get_current_timezone()
    inicio = timezone.make_aware(datetime.combine(desde_fecha, time.min), zona)
    fin = timezone.make_aware(datetime.combine(hasta_fecha, time.max), zona)
    return inicio, fin


def _etiqueta_periodo(periodo_clave, desde_fecha=None, hasta_fecha=None):
    return ETIQUETAS_PERIODO.get(periodo_clave, ETIQUETAS_PERIODO["30"])


def _query_periodo(periodo, origen, desde=None, hasta=None):
    datos = {"periodo": periodo or "30", "origen": origen or "reales"}
    if desde:
        datos["desde"] = str(desde)
    if hasta:
        datos["hasta"] = str(hasta)
    return urlencode(datos)


def dashboard_gestion(request=None, *, periodo="30", desde=None, hasta=None):
    desde_fecha, hasta_fecha, periodo_clave = periodo_desde_parametro(
        periodo, desde=desde, hasta=hasta
    )
    desde_dt, hasta_dt = _limites_datetime(desde_fecha, hasta_fecha)
    pedidos = Pedido.objects.all()
    if not incluye_presentacion(request):
        pedidos = pedidos.exclude(criterio_demo("cotizacion__observaciones"))
    primeras_preparaciones = EventoPedido.objects.filter(estado_nuevo=Pedido.Estado.LISTO).exclude(
        estado_anterior=F("estado_nuevo")
    ).order_by().values("pedido_id").annotate(primera=Min("creada")).filter(
        primera__gte=desde_dt, primera__lte=hasta_dt
    )
    preparados = list(LineaPedido.objects.filter(pedido__in=pedidos,
        pedido_id__in=primeras_preparaciones.values("pedido_id"))
        .values("variante_id", "nombre_producto", "nombre_variante")
        .annotate(unidades=Sum("cantidad")).order_by("-unidades", "nombre_producto", "variante_id")[:5])
    ventas = VentaPedido.objects.filter(
        pedido__in=pedidos, fecha__gte=desde_dt, fecha__lte=hasta_dt
    )
    agg_ventas = ventas.aggregate(total=Sum("total"), cantidad=Count("pk"))
    total_ingresos = agg_ventas["total"] or 0
    cantidad_ventas = agg_ventas["cantidad"] or 0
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
    etiqueta = _etiqueta_periodo(periodo_clave, desde_fecha, hasta_fecha)
    es_rango = periodo_clave == "rango"
    return {
        "ventas": cantidad_ventas,
        "preparados": preparados,
        "ingresos": formato_clp(total_ingresos),
        "ticket_promedio": formato_clp(
            (total_ingresos / cantidad_ventas) if cantidad_ventas else 0
        ),
        "cotizaciones": cotizaciones.filter(creada__gte=desde_dt, creada__lte=hasta_dt).count(),
        "productos": productos,
        "desde": desde_dt,
        "hasta": hasta_dt,
        "desde_fecha": desde_fecha,
        "hasta_fecha": hasta_fecha,
        "periodo": periodo_clave,
        "etiqueta_periodo": etiqueta,
        "es_rango": es_rango,
        "query_ventas": (
            f"ventas=1&periodo=30" if periodo_clave == "30" and not es_rango else "ventas=1"
        ),
    }


def estado_financiero_inicio(*, periodo="30", origen=None, request=None, desde=None, hasta=None):
    """Resumen compacto reutilizando servicios de Finanzas (mismos números)."""
    if origen is None:
        origen = origen_finanzas_desde_request(request) if request is not None else "reales"
    resumen = resumen_finanzas(periodo=periodo, origen=origen, desde=desde, hasta=hasta)
    evolucion = evolucion_mensual(origen=origen, meses=6)
    query = _query_periodo(
        resumen["periodo"],
        resumen["origen"],
        desde=resumen["desde"] if resumen["periodo"] == "rango" else None,
        hasta=resumen["hasta"] if resumen["periodo"] == "rango" else None,
    )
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
        "query": query,
        "etiqueta_periodo": _etiqueta_periodo(
            resumen["periodo"], resumen["desde"], resumen["hasta"]
        ),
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
