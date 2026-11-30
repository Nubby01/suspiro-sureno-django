"""Huella reproducible del escenario de presentación.

Compara local (SQLite) y Neon de presentación (PostgreSQL) sin depender de
códigos públicos aleatorios (PED-… / COT-…).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import hashlib
import json

from django.conf import settings
from django.db import connection
from django.db.models import Count, Sum
from django.utils import timezone

from apps.cotizaciones.models import Cotizacion
from apps.cuentas.models import Usuario
from apps.finanzas.models import Merma, MovimientoFinanciero
from apps.finanzas.servicios import resumen_finanzas
from apps.inventario.models import Abastecimiento, Insumo, MovimientoInventario
from apps.panel.alertas import insumos_con_alerta
from apps.pedidos.models import Pedido, VentaPedido

MARCA = "DEMO · Presentación"
SEMILLA_CANONICA = 20251130
VERSION_ESCENARIO = "presentacion-2025-2026-v1"


def _dec(valor):
    if valor is None:
        return "0"
    return str(Decimal(valor).quantize(Decimal("1")))


def _stock_por_nombre():
    filas = []
    for insumo in (
        Insumo.objects.filter(activo=True)
        .exclude(nombre__startswith="DEMO · ")
        .order_by("nombre")
    ):
        filas.append(
            {
                "nombre": insumo.nombre,
                "existencia": str(insumo.existencia),
                "nivel": insumo.nivel_stock,
                "minimo": str(insumo.stock_minimo),
                "critico": str(insumo.stock_critico) if insumo.stock_critico is not None else None,
            }
        )
    return filas


def construir_huella(*, origen_finanzas="presentacion"):
    """Snapshot comparable entre motores de base de datos."""
    cotizaciones = Cotizacion.objects.filter(observaciones__istartswith=MARCA)
    pedidos = Pedido.objects.filter(cotizacion__observaciones__istartswith=MARCA)
    ventas = VentaPedido.objects.filter(pedido__cotizacion__observaciones__istartswith=MARCA)
    clientes = Usuario.objects.filter(username__startswith="presentacion.cli")
    compras = MovimientoFinanciero.objects.filter(clave_demo__startswith="finanzas-demo-com-")
    gastos = MovimientoFinanciero.objects.filter(clave_demo__startswith="finanzas-demo-gas-")
    mermas = Merma.objects.filter(clave_demo__startswith="finanzas-demo-mer-")
    ajustes = MovimientoInventario.objects.filter(clave__startswith="presentacion-stock-")
    caducidades = MovimientoInventario.objects.filter(clave__startswith="presentacion-cad-")
    lotes_demo = Abastecimiento.objects.filter(observaciones__istartswith=MARCA)

    r_2025 = resumen_finanzas(desde=date(2025, 1, 1), hasta=date(2025, 12, 31), origen=origen_finanzas)
    r_2026 = resumen_finanzas(desde=date(2026, 1, 1), hasta=date(2026, 11, 30), origen=origen_finanzas)
    r_30 = resumen_finanzas(periodo="30", origen=origen_finanzas)
    r_reales = resumen_finanzas(periodo="mes", origen="reales")

    estados = {
        fila["estado"]: fila["c"]
        for fila in pedidos.values("estado").annotate(c=Count("id")).order_by("estado")
    }
    alertas = [i.nombre for i in insumos_con_alerta()]
    stock = _stock_por_nombre()

    payload = {
        "version_escenario": VERSION_ESCENARIO,
        "semilla": SEMILLA_CANONICA,
        "motor": connection.vendor,
        "modo_presentacion": bool(getattr(settings, "MODO_PRESENTACION", False)),
        "generada": timezone.localtime().isoformat(timespec="seconds"),
        "conteos": {
            "clientes": clientes.count(),
            "cotizaciones": cotizaciones.count(),
            "pedidos": pedidos.count(),
            "ventas": ventas.count(),
            "compras": compras.count(),
            "gastos": gastos.count(),
            "mermas": mermas.count(),
            "ajustes_stock": ajustes.count(),
            "entradas_caducidad": caducidades.count(),
            "lotes_demo": lotes_demo.count(),
            "alertas_campana": len(alertas),
        },
        "estados_pedido": estados,
        "alertas": alertas,
        "stock": stock,
        "finanzas": {
            "2025": {
                "ingresos": _dec(r_2025["total_ingresos"]),
                "egresos": _dec(r_2025["total_egresos"]),
                "flujo": _dec(r_2025["flujo_neto"]),
                "mermas": _dec(r_2025["mermas_valorizadas"]),
                "ventas": r_2025["ventas"],
            },
            "2026": {
                "ingresos": _dec(r_2026["total_ingresos"]),
                "egresos": _dec(r_2026["total_egresos"]),
                "flujo": _dec(r_2026["flujo_neto"]),
                "mermas": _dec(r_2026["mermas_valorizadas"]),
                "ventas": r_2026["ventas"],
            },
            "ultimos_30_presentacion": {
                "ingresos": _dec(r_30["total_ingresos"]),
                "egresos": _dec(r_30["total_egresos"]),
                "flujo": _dec(r_30["flujo_neto"]),
                "ventas": r_30["ventas"],
            },
            "mes_reales": {
                "ingresos": _dec(r_reales["total_ingresos"]),
                "egresos": _dec(r_reales["total_egresos"]),
                "flujo": _dec(r_reales["flujo_neto"]),
                "ventas": r_reales["ventas"],
            },
        },
        "claves": {
            "compras": list(compras.order_by("clave_demo").values_list("clave_demo", flat=True)),
            "gastos": list(gastos.order_by("clave_demo").values_list("clave_demo", flat=True)),
            "mermas": list(mermas.order_by("clave_demo").values_list("clave_demo", flat=True)),
            "obs_pedidos": list(
                cotizaciones.filter(observaciones__contains="presentacion-ped-")
                .order_by("observaciones")
                .values_list("observaciones", flat=True)[:20]
            ),
        },
    }

    canonico = {
        "version_escenario": payload["version_escenario"],
        "semilla": payload["semilla"],
        "conteos": payload["conteos"],
        "estados_pedido": payload["estados_pedido"],
        "alertas": payload["alertas"],
        "stock": payload["stock"],
        "finanzas": {
            "2025": payload["finanzas"]["2025"],
            "2026": payload["finanzas"]["2026"],
        },
        "claves": {
            "compras": payload["claves"]["compras"],
            "gastos": payload["claves"]["gastos"],
            "mermas": payload["claves"]["mermas"],
        },
    }
    texto = json.dumps(canonico, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    payload["checksum"] = hashlib.sha256(texto.encode("utf-8")).hexdigest()
    return payload


def comparar_huellas(local, remoto):
    """Devuelve diferencias relevantes entre dos huellas."""
    diffs = []
    for clave in ("version_escenario", "semilla", "checksum"):
        if local.get(clave) != remoto.get(clave):
            diffs.append({"campo": clave, "local": local.get(clave), "remoto": remoto.get(clave)})
    for seccion in ("conteos", "estados_pedido"):
        a = local.get(seccion) or {}
        b = remoto.get(seccion) or {}
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                diffs.append({"campo": f"{seccion}.{k}", "local": a.get(k), "remoto": b.get(k)})
    if local.get("alertas") != remoto.get("alertas"):
        diffs.append({"campo": "alertas", "local": local.get("alertas"), "remoto": remoto.get("alertas")})
    stock_l = {f["nombre"]: f for f in local.get("stock") or []}
    stock_r = {f["nombre"]: f for f in remoto.get("stock") or []}
    for nombre in sorted(set(stock_l) | set(stock_r)):
        if stock_l.get(nombre) != stock_r.get(nombre):
            diffs.append(
                {
                    "campo": f"stock.{nombre}",
                    "local": stock_l.get(nombre),
                    "remoto": stock_r.get(nombre),
                }
            )
    for anio in ("2025", "2026"):
        a = (local.get("finanzas") or {}).get(anio) or {}
        b = (remoto.get("finanzas") or {}).get(anio) or {}
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                diffs.append({"campo": f"finanzas.{anio}.{k}", "local": a.get(k), "remoto": b.get(k)})
    return diffs
