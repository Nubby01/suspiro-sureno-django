from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View
from datetime import timedelta
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.cuentas.permisos import RequiereRolMixin
from apps.panel.navegacion import contexto_panel

from .models import Pedido
from .servicios import TRANSICIONES, cambiar_estado


def _panel(titulo, introduccion):
    panel = dict(contexto_panel("gestion"))
    panel["titulo"] = titulo
    panel["introduccion"] = introduccion
    return panel


class MisPedidosView(LoginRequiredMixin, View):
    def get(self, request):
        pedidos = Pedido.objects.filter(cliente=request.user).select_related("cotizacion").prefetch_related("lineas")
        return render(request, "pedidos/mios.html", {"pedidos": pedidos})


class ListaPedidosView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        from django.db.models import Count, Q

        from apps.panel.demostracion import filtro_demo

        texto = " ".join((request.GET.get("q") or "").split())[:120]
        estado = (request.GET.get("estado") or "").strip()
        ventas = (request.GET.get("ventas") or "").strip()
        periodo = (request.GET.get("periodo") or "").strip()
        if ventas not in ("", "0", "1"):
            ventas = ""

        base = filtro_demo(
            Pedido.objects.select_related("cotizacion", "venta").prefetch_related("lineas"),
            request,
            "cotizacion__observaciones",
        )
        totales = base.aggregate(
            recibidos=Count("id", filter=Q(estado=Pedido.Estado.RECIBIDO)),
            en_preparacion=Count("id", filter=Q(estado=Pedido.Estado.EN_PREPARACION)),
            listos=Count("id", filter=Q(estado=Pedido.Estado.LISTO)),
            entregados=Count("id", filter=Q(estado=Pedido.Estado.ENTREGADO)),
            total=Count("id"),
        )

        consulta = base
        if texto:
            consulta = consulta.filter(Q(nombre__icontains=texto) | Q(codigo__icontains=texto))
        if estado in Pedido.Estado.values:
            consulta = consulta.filter(estado=estado)
        if ventas == "1":
            consulta = consulta.filter(venta__isnull=False)
            if periodo == "30":
                ahora = timezone.now()
                consulta = consulta.filter(
                    venta__fecha__gte=ahora - timedelta(days=30),
                    venta__fecha__lte=ahora,
                )
        elif ventas == "0":
            consulta = consulta.filter(venta__isnull=True)

        filtros = [
            ("", "Todos"),
            (Pedido.Estado.RECIBIDO, "Recibido"),
            (Pedido.Estado.EN_PREPARACION, "En preparación"),
            (Pedido.Estado.LISTO, "Listo"),
            (Pedido.Estado.ENTREGADO, "Entregado"),
            (Pedido.Estado.CANCELADO, "Cancelado"),
        ]
        return render(
            request,
            "pedidos/gestion_lista.html",
            {
                "panel": _panel("Pedidos", "Pedidos nacidos de una cotización confirmada."),
                "cuenta": request.user,
                "pedidos": consulta.order_by("-creada", "-id"),
                "busqueda": texto,
                "estado": estado,
                "ventas": ventas,
                "periodo": periodo if periodo == "30" else "",
                "filtros_estado": filtros,
                "resumen_estados": {
                    "recibidos": totales["recibidos"] or 0,
                    "en_preparacion": totales["en_preparacion"] or 0,
                    "listos": totales["listos"] or 0,
                    "entregados": totales["entregados"] or 0,
                },
                "total_registros": totales["total"] or 0,
                "mostrando": consulta.count(),
                "hay_filtros": bool(texto or estado or ventas),
            },
        )


class DetallePedidoView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get_pedido(self, codigo):
        pedido = (
            Pedido.objects.filter(codigo=codigo)
            .select_related("cotizacion", "venta")
            .prefetch_related("lineas", "eventos", "eventos__usuario")
            .first()
        )
        if pedido is None:
            raise Http404("No encontramos ese pedido.")
        return pedido

    def get(self, request, codigo):
        pedido = self.get_pedido(codigo)
        return self._render(request, pedido)

    def post(self, request, codigo):
        pedido = self.get_pedido(codigo)
        estado = (request.POST.get("estado") or "").strip()
        try:
            cambiar_estado(
                pedido=pedido,
                estado=estado,
                usuario=request.user,
                nota=request.POST.get("nota"),
            )
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, "El estado del pedido quedó registrado.")
        return redirect("pedido_gestion", codigo=pedido.codigo)

    def _render(self, request, pedido):
        from apps.inventario.models import ConsumoPedido
        from apps.inventario.servicios import (
            diagnosticar_lineas_preparacion,
            revisar_disponibilidad_preparacion,
        )

        opciones = [
            (valor, etiqueta)
            for valor, etiqueta in Pedido.Estado.choices
            if valor in TRANSICIONES.get(pedido.estado, set())
        ]
        consumo = ConsumoPedido.objects.filter(pedido=pedido).first()
        disponibilidad = None
        if pedido.estado == Pedido.Estado.RECIBIDO and not consumo:
            disponibilidad = revisar_disponibilidad_preparacion(pedido=pedido)
            lineas_preparacion = disponibilidad.get("lineas") or []
        else:
            lineas_preparacion = diagnosticar_lineas_preparacion(pedido=pedido)
        return render(
            request,
            "pedidos/gestion_detalle.html",
            {
                "panel": _panel(pedido.codigo, "El historial conserva quién cambió el estado y cuándo."),
                "cuenta": request.user,
                "pedido": pedido,
                "opciones": opciones,
                "consumo": consumo,
                "disponibilidad": disponibilidad,
                "lineas_preparacion": lineas_preparacion,
            },
        )
