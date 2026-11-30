"""Cálculos financieros sin duplicar ventas, compras, consumos ni mermas."""
from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch, Sum
from django.utils import timezone

from apps.catalogo.consultas import formato_clp
from apps.inventario.models import Abastecimiento, Insumo, MovimientoInventario, SalidaLote
from apps.inventario.servicios import registrar_movimiento
from apps.panel.demostracion import criterio_demo
from apps.pedidos.models import VentaPedido

from .models import Merma, MovimientoFinanciero

CERO = Decimal("0")


def periodo_desde_parametro(valor, hoy=None, desde=None, hasta=None):
    """Resuelve período rápido o rango personalizado (desde/hasta)."""
    hoy = hoy or timezone.localdate()
    if desde or hasta:
        d = _parse_fecha(desde) or (hoy - timedelta(days=29))
        h = _parse_fecha(hasta) or hoy
        if d > h:
            d, h = h, d
        return d, h, "rango"
    valor = (valor or "mes").strip().lower()
    if valor == "dia":
        return hoy, hoy, "dia"
    if valor in {"7", "semana"}:
        return hoy - timedelta(days=6), hoy, "semana"
    if valor == "90":
        return hoy - timedelta(days=89), hoy, "90"
    if valor == "30":
        return hoy - timedelta(days=29), hoy, "30"
    if valor == "anio":
        return hoy.replace(month=1, day=1), hoy, "anio"
    # mes (default rápido)
    return hoy.replace(day=1), hoy, "mes"


def _parse_fecha(valor):
    if isinstance(valor, date):
        return valor
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        partes = [int(p) for p in texto.split("-")]
        return date(partes[0], partes[1], partes[2])
    except (TypeError, ValueError, IndexError):
        return None


def origen_desde_parametro(valor):
    valor = (valor or "reales").strip().lower()
    if valor in {"reales", "demo", "presentacion"}:
        return valor
    return "reales"


def _filtra_demo_movimientos(qs, origen):
    if origen == "reales":
        return qs.filter(es_demostracion=False)
    if origen == "demo":
        return qs.filter(es_demostracion=True)
    return qs


def _filtra_demo_mermas(qs, origen):
    if origen == "reales":
        return qs.filter(es_demostracion=False)
    if origen == "demo":
        return qs.filter(es_demostracion=True)
    return qs


def _ventas_periodo(desde, hasta, origen):
    qs = VentaPedido.objects.filter(fecha__date__gte=desde, fecha__date__lte=hasta)
    marcador = criterio_demo("pedido__cotizacion__observaciones")
    if origen == "reales":
        return qs.exclude(marcador)
    if origen == "demo":
        return qs.filter(marcador)
    return qs


def _compras_periodo(desde, hasta, origen):
    # Las compras de presentación no generan Abastecimiento comercial.
    if origen == "demo":
        return Abastecimiento.objects.none()
    return Abastecimiento.objects.filter(
        es_compra=True,
        precio_compra__isnull=False,
        fecha_compra__gte=desde,
        fecha_compra__lte=hasta,
    )


def _movimientos_periodo(desde, hasta, origen, tipo=None):
    qs = MovimientoFinanciero.objects.filter(fecha__gte=desde, fecha__lte=hasta)
    qs = _filtra_demo_movimientos(qs, origen)
    if tipo:
        qs = qs.filter(tipo=tipo)
    return qs


def _mermas_periodo(desde, hasta, origen):
    qs = Merma.objects.filter(fecha__gte=desde, fecha__lte=hasta)
    return _filtra_demo_mermas(qs, origen)


def costo_unitario_insumo(insumo_id):
    """Promedio ponderado CLP/unidad desde compras con precio. None si desconocido."""
    lotes = Abastecimiento.objects.filter(
        movimiento__insumo_id=insumo_id,
        es_compra=True,
        precio_compra__isnull=False,
        cantidad_inicial__gt=0,
    )
    total_monto = CERO
    total_cantidad = CERO
    for lote in lotes:
        total_monto += Decimal(lote.precio_compra)
        total_cantidad += Decimal(lote.cantidad_inicial)
    if total_cantidad <= 0:
        return None
    return (total_monto / total_cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def valorizar_cantidad(insumo_id, cantidad):
    unitario = costo_unitario_insumo(insumo_id)
    if unitario is None:
        return None
    return (unitario * Decimal(cantidad)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def valorizar_movimiento_salida(movimiento):
    """Valoriza un descuento (consumo/ajuste) vía FEFO o promedio. None si pendiente."""
    salidas = list(movimiento.salidas_lote.select_related("abastecimiento"))
    if salidas:
        total = CERO
        completo = True
        for salida in salidas:
            lote = salida.abastecimiento
            if not lote.precio_compra or lote.cantidad_inicial <= 0:
                completo = False
                continue
            unitario = Decimal(lote.precio_compra) / Decimal(lote.cantidad_inicial)
            total += (unitario * Decimal(salida.cantidad)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if completo and total > 0:
            return total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        if total > 0 and not completo:
            # Parcial: aún reportamos pendiente para no inventar el resto.
            return None
    cantidad = abs(Decimal(movimiento.cantidad))
    return valorizar_cantidad(movimiento.insumo_id, cantidad)


def costos_produccion_periodo(desde, hasta, origen):
    """Suma valorizada de consumos de preparación. Comercial: sin insumos DEMO ·."""
    consumos = MovimientoInventario.objects.filter(
        tipo=MovimientoInventario.Tipo.CONSUMO,
        creada__date__gte=desde,
        creada__date__lte=hasta,
    )
    if origen == "reales":
        consumos = consumos.exclude(criterio_demo("pedido__cotizacion__observaciones")).exclude(
            insumo__nombre__startswith="DEMO · "
        )
    elif origen == "demo":
        consumos = consumos.filter(criterio_demo("pedido__cotizacion__observaciones"))
    else:
        # presentacion: todos, sin mezclar insumos DEMO · en costos comerciales de pedidos reales
        pass
    consumos = consumos.prefetch_related(
        Prefetch(
            "salidas_lote",
            queryset=SalidaLote.objects.select_related("abastecimiento"),
        )
    )
    costo = CERO
    pendientes = 0
    por_pedido = {}
    for mov in consumos:
        valor = valorizar_movimiento_salida(mov)
        clave = mov.pedido_id or 0
        bucket = por_pedido.setdefault(clave, {"costo": CERO, "pendiente": False})
        if valor is None:
            pendientes += 1
            bucket["pendiente"] = True
        else:
            costo += valor
            bucket["costo"] += valor
    return {
        "costo": costo,
        "pendiente": pendientes,
        "cantidad_consumos": consumos.count(),
        "cantidad_pendientes": pendientes,
        "por_pedido": por_pedido,
    }


@transaction.atomic
def registrar_merma(*, insumo, cantidad, motivo, usuario, fecha=None, clave=None, es_demostracion=False):
    """Registra merma. Comercial: descuenta inventario. Demo: solo registro financiero/aislado."""
    fecha = fecha or timezone.localdate()
    cantidad = Decimal(cantidad)
    if cantidad <= 0:
        raise ValidationError("La cantidad de merma debe ser mayor que cero.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError("Indica el motivo de la merma.")
    if not isinstance(insumo, Insumo):
        insumo = Insumo.objects.get(pk=insumo)

    movimiento = None
    if not es_demostracion:
        if insumo.nombre.startswith("DEMO · "):
            raise ValidationError("Ese insumo no está disponible para mermas comerciales.")
        clave_mov = (clave or f"merma-{uuid4().hex}")[:64]
        movimiento, _ = registrar_movimiento(
            insumo=insumo,
            tipo=MovimientoInventario.Tipo.AJUSTE,
            cantidad=-cantidad,
            motivo=f"Merma: {motivo}"[:500],
            usuario=usuario,
            clave=clave_mov,
        )
        monto = valorizar_movimiento_salida(movimiento)
    else:
        monto = valorizar_cantidad(insumo.pk, cantidad)

    merma = Merma(
        insumo=insumo,
        cantidad=cantidad,
        fecha=fecha,
        motivo=motivo[:500],
        monto_valorizado=monto,
        movimiento=movimiento,
        es_demostracion=es_demostracion,
        clave_demo=(clave or "") if es_demostracion else "",
        creado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
    )
    merma.save()
    return merma


def resumen_finanzas(*, periodo="mes", origen="reales", hoy=None, desde=None, hasta=None):
    desde, hasta, periodo_clave = periodo_desde_parametro(periodo, hoy=hoy, desde=desde, hasta=hasta)
    origen = origen_desde_parametro(origen)

    ventas = _ventas_periodo(desde, hasta, origen)
    ingresos_ventas = ventas.aggregate(total=Sum("total"))["total"] or CERO
    cantidad_ventas = ventas.count()

    movimientos_ingreso = _movimientos_periodo(desde, hasta, origen, MovimientoFinanciero.Tipo.INGRESO)
    ingresos_manuales = movimientos_ingreso.aggregate(total=Sum("monto"))["total"] or CERO
    ingresos_demo = movimientos_ingreso.filter(es_demostracion=True).aggregate(total=Sum("monto"))["total"] or CERO

    compras = _compras_periodo(desde, hasta, origen)
    egresos_compras = Decimal(compras.aggregate(total=Sum("precio_compra"))["total"] or 0).quantize(Decimal("1"))

    movimientos_egreso = _movimientos_periodo(desde, hasta, origen, MovimientoFinanciero.Tipo.EGRESO)
    # Compras registradas solo en finanzas (p. ej. presentación) + gastos operativos.
    egresos_compras_manuales = (
        movimientos_egreso.filter(categoria=MovimientoFinanciero.Categoria.INSUMOS).aggregate(total=Sum("monto"))[
            "total"
        ]
        or CERO
    )
    egresos_compras += Decimal(egresos_compras_manuales)
    egresos_operativos = (
        movimientos_egreso.exclude(categoria=MovimientoFinanciero.Categoria.INSUMOS).aggregate(total=Sum("monto"))[
            "total"
        ]
        or CERO
    )
    egresos_demo = movimientos_egreso.filter(es_demostracion=True).aggregate(total=Sum("monto"))["total"] or CERO

    mermas = _mermas_periodo(desde, hasta, origen)
    mermas_valorizadas = CERO
    mermas_pendientes = 0
    for merma in mermas:
        if merma.monto_valorizado is None:
            mermas_pendientes += 1
        else:
            mermas_valorizadas += Decimal(merma.monto_valorizado)

    produccion = costos_produccion_periodo(desde, hasta, origen)
    costos_produccion = produccion["costo"]
    costos_pendientes = produccion["cantidad_pendientes"]

    total_ingresos = Decimal(ingresos_ventas) + Decimal(ingresos_manuales)
    # Flujo de caja: dinero que entra/sale (ventas + manuales − compras − egresos operativos).
    # Mermas y costos de producción no son egresos de caja adicionales.
    total_egresos_caja = Decimal(egresos_compras) + Decimal(egresos_operativos)
    flujo_neto = total_ingresos - total_egresos_caja

    margen_bruto = Decimal(ingresos_ventas) - costos_produccion
    resultado_operativo = margen_bruto - Decimal(egresos_operativos) - mermas_valorizadas
    ticket = (Decimal(ingresos_ventas) / cantidad_ventas) if cantidad_ventas else CERO

    demos_mov = MovimientoFinanciero.objects.filter(es_demostracion=True, fecha__gte=desde, fecha__lte=hasta).count()
    demos_merma = Merma.objects.filter(es_demostracion=True, fecha__gte=desde, fecha__lte=hasta).count()

    return {
        "desde": desde,
        "hasta": hasta,
        "periodo": periodo_clave,
        "origen": origen,
        "ingresos_ventas": ingresos_ventas,
        "ingresos_manuales": ingresos_manuales,
        "ingresos_demo": ingresos_demo,
        "egresos_compras": egresos_compras,
        "egresos_operativos": egresos_operativos,
        "egresos_manuales": egresos_operativos,  # alias compat
        "egresos_demo": egresos_demo,
        "total_ingresos": total_ingresos,
        "total_egresos": total_egresos_caja,
        "saldo": flujo_neto,
        "flujo_neto": flujo_neto,
        "costos_produccion": costos_produccion,
        "costos_pendientes": costos_pendientes,
        "margen_bruto": margen_bruto,
        "mermas_valorizadas": mermas_valorizadas,
        "mermas_pendientes": mermas_pendientes,
        "mermas_count": mermas.count(),
        "resultado_operativo": resultado_operativo,
        "ventas": cantidad_ventas,
        "compras": compras.count(),
        "demos": demos_mov + demos_merma,
        "ticket_promedio": ticket,
        "ingresos_texto": formato_clp(total_ingresos),
        "egresos_texto": formato_clp(total_egresos_caja),
        "saldo_texto": formato_clp(flujo_neto),
        "flujo_texto": formato_clp(flujo_neto),
        "ticket_texto": formato_clp(ticket),
        "ingresos_ventas_texto": formato_clp(ingresos_ventas),
        "ingresos_manuales_texto": formato_clp(ingresos_manuales),
        "egresos_compras_texto": formato_clp(egresos_compras),
        "egresos_operativos_texto": formato_clp(egresos_operativos),
        "egresos_manuales_texto": formato_clp(egresos_operativos),
        "costos_produccion_texto": formato_clp(costos_produccion),
        "margen_bruto_texto": formato_clp(margen_bruto),
        "mermas_valorizadas_texto": formato_clp(mermas_valorizadas),
        "resultado_operativo_texto": formato_clp(resultado_operativo),
    }


def evolucion_mensual(*, origen="reales", hoy=None, meses=6):
    """Serie mensual de ingresos/egresos de caja para gráficos."""
    hoy = hoy or timezone.localdate()
    origen = origen_desde_parametro(origen)
    puntos = []
    anio, mes = hoy.year, hoy.month
    for _ in range(meses):
        inicio = date(anio, mes, 1)
        fin = date(anio, mes, monthrange(anio, mes)[1])
        if fin > hoy:
            fin = hoy
        resumen = resumen_finanzas(desde=inicio, hasta=fin, origen=origen, hoy=hoy)
        puntos.append(
            {
                "clave": f"{anio}-{mes:02d}",
                "etiqueta": inicio.strftime("%b %Y").replace(".", ""),
                "ingresos": resumen["total_ingresos"],
                "egresos": resumen["total_egresos"],
                "flujo": resumen["flujo_neto"],
                "ingresos_texto": resumen["ingresos_texto"],
                "egresos_texto": resumen["egresos_texto"],
            }
        )
        mes -= 1
        if mes == 0:
            mes = 12
            anio -= 1
    puntos.reverse()
    maximo = max((max(p["ingresos"], p["egresos"]) for p in puntos), default=CERO) or Decimal("1")
    for punto in puntos:
        punto["ingresos_pct"] = int((punto["ingresos"] / maximo) * 100)
        punto["egresos_pct"] = int((punto["egresos"] / maximo) * 100)
    return puntos


def rentabilidad_pedidos(*, periodo="mes", origen="reales", hoy=None, desde=None, hasta=None, limite=50):
    desde, hasta, periodo_clave = periodo_desde_parametro(periodo, hoy=hoy, desde=desde, hasta=hasta)
    origen = origen_desde_parametro(origen)
    produccion = costos_produccion_periodo(desde, hasta, origen)
    filas = []
    for venta in (
        _ventas_periodo(desde, hasta, origen)
        .select_related("pedido")
        .order_by("-fecha", "-pk")[:limite]
    ):
        bucket = produccion["por_pedido"].get(venta.pedido_id, {"costo": CERO, "pendiente": False})
        costo = bucket["costo"]
        pendiente = bucket["pendiente"]
        # Si el pedido no tiene consumos en el período, marcar pendiente de costo.
        if venta.pedido_id not in produccion["por_pedido"]:
            tiene_consumo = MovimientoInventario.objects.filter(
                pedido_id=venta.pedido_id,
                tipo=MovimientoInventario.Tipo.CONSUMO,
            ).exists()
            pendiente = not tiene_consumo or pendiente
        margen = Decimal(venta.total) - costo
        filas.append(
            {
                "fecha": timezone.localtime(venta.fecha).date(),
                "codigo": venta.pedido.codigo,
                "cliente": venta.pedido.nombre,
                "ingreso": venta.total,
                "ingreso_texto": formato_clp(venta.total),
                "costo": costo,
                "costo_texto": formato_clp(costo) if not pendiente or costo > 0 else "Pendiente",
                "pendiente": pendiente,
                "margen": margen,
                "margen_texto": formato_clp(margen) if not pendiente else "Pendiente de valorización",
                "enlace": ("pedido_gestion", [venta.pedido.codigo]),
            }
        )
    return {"desde": desde, "hasta": hasta, "periodo": periodo_clave, "origen": origen, "filas": filas}


def listar_ingresos(*, periodo="mes", origen="reales", hoy=None, desde=None, hasta=None):
    desde, hasta, periodo_clave = periodo_desde_parametro(periodo, hoy=hoy, desde=desde, hasta=hasta)
    origen = origen_desde_parametro(origen)
    filas = []

    for venta in _ventas_periodo(desde, hasta, origen).select_related("pedido").order_by("-fecha", "-pk"):
        filas.append(
            {
                "fecha": timezone.localtime(venta.fecha).date(),
                "concepto": f"Venta {venta.pedido.codigo}",
                "detalle": venta.pedido.nombre,
                "monto": venta.total,
                "monto_texto": formato_clp(venta.total),
                "origen": "venta",
                "es_demostracion": bool(getattr(venta.pedido, "es_demostracion", False)),
                "enlace": ("pedido_gestion", [venta.pedido.codigo]),
            }
        )

    for mov in _movimientos_periodo(desde, hasta, origen, MovimientoFinanciero.Tipo.INGRESO).order_by("-fecha", "-pk"):
        filas.append(
            {
                "fecha": mov.fecha,
                "concepto": mov.concepto,
                "detalle": mov.get_categoria_display() if not mov.nota else mov.nota,
                "monto": mov.monto,
                "monto_texto": formato_clp(mov.monto),
                "origen": "manual",
                "es_demostracion": mov.es_demostracion,
                "enlace": None,
                "pk": mov.pk,
            }
        )

    filas.sort(key=lambda f: (f["fecha"], f.get("pk") or 0), reverse=True)
    return {
        "desde": desde,
        "hasta": hasta,
        "periodo": periodo_clave,
        "origen": origen,
        "filas": filas,
        "total_texto": formato_clp(sum((f["monto"] for f in filas), CERO)),
    }


def listar_egresos(*, periodo="mes", origen="reales", hoy=None, desde=None, hasta=None):
    desde, hasta, periodo_clave = periodo_desde_parametro(periodo, hoy=hoy, desde=desde, hasta=hasta)
    origen = origen_desde_parametro(origen)
    filas = []

    for compra in _compras_periodo(desde, hasta, origen).select_related("movimiento", "movimiento__insumo").order_by(
        "-fecha_compra", "-pk"
    ):
        insumo = compra.movimiento.insumo.nombre if compra.movimiento_id else "Insumo"
        filas.append(
            {
                "fecha": compra.fecha_compra,
                "concepto": f"Compra de {insumo}",
                "detalle": compra.proveedor or "Proveedor no indicado",
                "monto": Decimal(compra.precio_compra).quantize(Decimal("1")),
                "monto_texto": formato_clp(compra.precio_compra),
                "origen": "compra",
                "es_demostracion": False,
                "enlace": ("inventario_ficha", [compra.movimiento.insumo_id]) if compra.movimiento_id else None,
                "pk": None,
            }
        )

    for mov in _movimientos_periodo(desde, hasta, origen, MovimientoFinanciero.Tipo.EGRESO).order_by("-fecha", "-pk"):
        filas.append(
            {
                "fecha": mov.fecha,
                "concepto": mov.concepto,
                "detalle": mov.get_categoria_display() if not mov.nota else mov.nota,
                "monto": mov.monto,
                "monto_texto": formato_clp(mov.monto),
                "origen": "manual",
                "es_demostracion": mov.es_demostracion,
                "enlace": None,
                "pk": mov.pk,
            }
        )

    filas.sort(key=lambda f: (f["fecha"] or date.min, f.get("pk") or 0), reverse=True)
    return {
        "desde": desde,
        "hasta": hasta,
        "periodo": periodo_clave,
        "origen": origen,
        "filas": filas,
        "total_texto": formato_clp(sum((f["monto"] for f in filas), CERO)),
    }


def listar_mermas(*, periodo="mes", origen="reales", hoy=None, desde=None, hasta=None):
    desde, hasta, periodo_clave = periodo_desde_parametro(periodo, hoy=hoy, desde=desde, hasta=hasta)
    origen = origen_desde_parametro(origen)
    filas = []
    for merma in _mermas_periodo(desde, hasta, origen).select_related("insumo", "movimiento").order_by("-fecha", "-pk"):
        filas.append(
            {
                "fecha": merma.fecha,
                "insumo": merma.insumo.nombre,
                "cantidad": merma.cantidad,
                "unidad": merma.insumo.get_unidad_display(),
                "motivo": merma.motivo,
                "monto": merma.monto_valorizado,
                "monto_texto": merma.monto_texto(),
                "pendiente": merma.pendiente_valorizacion,
                "es_demostracion": merma.es_demostracion,
                "descuento_inventario": bool(merma.movimiento_id),
                "pk": merma.pk,
            }
        )
    valorizadas = [f for f in filas if f["monto"] is not None]
    return {
        "desde": desde,
        "hasta": hasta,
        "periodo": periodo_clave,
        "origen": origen,
        "filas": filas,
        "total_texto": formato_clp(sum((f["monto"] for f in valorizadas), CERO)),
        "pendientes": sum(1 for f in filas if f["pendiente"]),
    }
