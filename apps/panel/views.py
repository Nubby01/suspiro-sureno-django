from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.catalogo.consultas import formato_clp
from apps.cuentas.models import Usuario
from apps.cuentas.permisos import RequiereRolMixin
from .demostracion import (
    ESCENARIO_COMERCIAL,
    filtro_demo,
    guardar_escenario,
    origen_finanzas_desde_request,
)
from .forms import AyudanteForm
from .listado import listado_interno
from .navegacion import contexto_panel
from .resumen import resumen_gestion
from .dashboard import (
    PERIODOS_INICIO,
    dashboard_gestion,
    dashboard_trabajo,
    estado_financiero_inicio,
)


def _iniciales_cliente(cliente):
    nombre = (cliente.first_name or "").strip()
    apellido = (cliente.last_name or "").strip()
    if nombre and apellido:
        return f"{nombre[0]}{apellido[0]}".upper()
    completo = (cliente.get_full_name() or cliente.email or cliente.username or "?").strip()
    partes = [p for p in completo.replace("@", " ").split() if p]
    if len(partes) >= 2:
        return f"{partes[0][0]}{partes[1][0]}".upper()
    return (completo[:2] or "?").upper()


class _PanelView(RequiereRolMixin, TemplateView):
    panel = ""

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["panel"] = contexto_panel(self.panel)
        contexto["cuenta"] = self.request.user
        return contexto


class GestionView(_PanelView):
    template_name = "panel/dashboard_gestion.html"
    panel = "gestion"
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        periodo = self.request.GET.get("periodo", "30")
        desde = self.request.GET.get("desde", "") or None
        hasta = self.request.GET.get("hasta", "") or None
        origen = origen_finanzas_desde_request(self.request)
        contexto["resumen"] = resumen_gestion(request=self.request)
        contexto["comercial"] = dashboard_gestion(
            request=self.request, periodo=periodo, desde=desde, hasta=hasta
        )
        contexto["finanzas"] = estado_financiero_inicio(
            periodo=periodo,
            origen=origen,
            request=self.request,
            desde=desde,
            hasta=hasta,
        )
        contexto["periodos_inicio"] = PERIODOS_INICIO
        contexto["filtros_inicio"] = {
            "periodo": contexto["comercial"]["periodo"],
            "desde": desde or "",
            "hasta": hasta or "",
            "es_rango": contexto["comercial"]["es_rango"],
        }
        return contexto


class EscenarioPanelView(RequiereRolMixin, View):
    """Selector global comercial / histórico (sesión). Solo administradora."""

    roles = (Usuario.Rol.ADMINISTRADORA,)

    def post(self, request, *args, **kwargs):
        valor = request.POST.get("escenario") or request.GET.get("escenario") or ESCENARIO_COMERCIAL
        guardar_escenario(request, valor)
        siguiente = request.POST.get("siguiente") or request.META.get("HTTP_REFERER") or reverse_lazy("gestion")
        return HttpResponseRedirect(siguiente)


class TrabajoView(_PanelView):
    template_name = "panel/dashboard_trabajo.html"
    panel = "trabajo"
    roles = (Usuario.Rol.AYUDANTE, Usuario.Rol.ADMINISTRADORA)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["jornada"] = dashboard_trabajo(self.request.user)
        return contexto


class CatalogoInternoView(RequiereRolMixin, TemplateView):
    template_name = "panel/catalogo.html"
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        panel = dict(contexto_panel("gestion"))
        panel["titulo"] = "Catálogo de productos"
        panel["introduccion"] = "Administra los productos disponibles en tu repostería."
        contexto["panel"] = panel
        contexto["cuenta"] = self.request.user
        contexto.update(
            listado_interno(
                request=self.request,
                busqueda=self.request.GET.get("q", ""),
                categoria=self.request.GET.get("categoria", ""),
                estado=self.request.GET.get("estado", ""),
                vista=self.request.GET.get("vista", ""),
            )
        )
        return contexto


class PersonalView(RequiereRolMixin, FormView):
    template_name = "panel/personal.html"
    form_class = AyudanteForm
    roles = (Usuario.Rol.ADMINISTRADORA,)
    success_url = reverse_lazy("personal")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        panel = dict(contexto_panel("gestion"))
        panel["titulo"] = "Personal"
        panel["introduccion"] = "Gestiona el equipo de trabajo y sus accesos al sistema."
        personal = filtro_demo(
            Usuario.objects.filter(
                Q(rol__in=(Usuario.Rol.ADMINISTRADORA, Usuario.Rol.AYUDANTE)) | Q(is_superuser=True)
            ).order_by("first_name", "last_name", "username"),
            self.request,
            "username",
        )
        filas = []
        for persona in personal:
            if persona.rol == Usuario.Rol.ADMINISTRADORA:
                rol_etiqueta = "Administradora"
                rol_tono = "admin"
            elif persona.rol == Usuario.Rol.AYUDANTE:
                rol_etiqueta = "Ayudante"
                rol_tono = "ayudante"
            else:
                rol_etiqueta = "Por verificar"
                rol_tono = "verificar"
            filas.append({
                "persona": persona,
                "nombre": persona.get_full_name() or persona.username,
                "iniciales": _iniciales_cliente(persona),
                "rol_etiqueta": rol_etiqueta,
                "rol_tono": rol_tono,
            })
        contexto["panel"] = panel
        contexto["cuenta"] = self.request.user
        contexto["personal"] = filas
        contexto["conteos"] = {
            "total": len(filas),
            "administracion": sum(1 for f in filas if f["rol_tono"] == "admin"),
            "ayudantes": sum(1 for f in filas if f["rol_tono"] == "ayudante"),
        }
        form = contexto.get("form")
        contexto["abrir_alta"] = bool(form is not None and form.is_bound and form.errors)
        return contexto

    def form_valid(self, form):
        try:
            usuario = form.save()
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.form_invalid(form)
        messages.success(
            self.request,
            f"La cuenta de ayudante de {usuario.get_full_name()} quedó creada.",
        )
        return super().form_valid(form)


class ClientesView(RequiereRolMixin, TemplateView):
    template_name = "panel/clientes.html"
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        panel = dict(contexto_panel("gestion"))
        panel["titulo"] = "Clientes"
        panel["introduccion"] = "Consulta las cuentas registradas."
        texto = (self.request.GET.get("q") or "").strip()
        estado = (self.request.GET.get("estado") or "").strip().lower()
        base = filtro_demo(
            Usuario.objects.filter(rol=Usuario.Rol.CLIENTE, is_superuser=False),
            self.request,
            "username",
        )
        total = base.count()
        activas = base.filter(is_active=True).count()
        inactivas = base.filter(is_active=False).count()

        clientes = base
        if texto:
            clientes = clientes.filter(
                Q(first_name__icontains=texto)
                | Q(last_name__icontains=texto)
                | Q(email__icontains=texto)
                | Q(telefono__icontains=texto)
            )
        if estado == "activa":
            clientes = clientes.filter(is_active=True)
        elif estado == "inactiva":
            clientes = clientes.filter(is_active=False)

        filas = []
        for cliente in clientes.order_by("-date_joined", "id"):
            filas.append({
                "cliente": cliente,
                "iniciales": _iniciales_cliente(cliente),
                "nombre": cliente.get_full_name() or "Sin nombre",
            })

        directorio = []
        for fila in (
            base.filter(pedidos__isnull=False)
            .annotate(
                pedidos_count=Count("pedidos", distinct=True),
                total_comprado=Sum("pedidos__total"),
                ultima_compra=Max("pedidos__creada"),
            )
            .filter(pedidos_count__gt=0)
            .order_by("-total_comprado", "-ultima_compra")[:8]
        ):
            directorio.append({
                "cliente": fila,
                "nombre": fila.get_full_name() or fila.email,
                "pedidos": fila.pedidos_count,
                "total_texto": formato_clp(fila.total_comprado or 0),
                "ultima": fila.ultima_compra,
            })

        contexto["panel"] = panel
        contexto["cuenta"] = self.request.user
        contexto["clientes"] = filas
        contexto["busqueda"] = texto
        contexto["estado"] = estado
        contexto["conteos"] = {
            "total": total,
            "activas": activas,
            "inactivas": inactivas,
            "encontrados": len(filas),
        }
        contexto["directorio"] = directorio
        return contexto


class ClienteDetalleView(RequiereRolMixin, TemplateView):
    template_name = "panel/cliente_detalle.html"
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        cliente = get_object_or_404(
            Usuario,
            pk=self.kwargs["usuario_id"],
            rol=Usuario.Rol.CLIENTE,
            is_superuser=False,
        )
        panel = dict(contexto_panel("gestion"))
        panel["titulo"] = cliente.get_full_name() or cliente.username
        panel["introduccion"] = "Cotizaciones y pedidos de esta clienta."
        pedidos = list(cliente.pedidos.order_by("-creada"))
        total_comprado = sum((p.total for p in pedidos), start=0)
        contexto["panel"] = panel
        contexto["cuenta"] = self.request.user
        contexto["cliente"] = cliente
        contexto["iniciales"] = _iniciales_cliente(cliente)
        contexto["cotizaciones"] = cliente.cotizaciones.order_by("-creada")
        contexto["pedidos"] = pedidos
        contexto["resumen_cliente"] = {
            "pedidos": len(pedidos),
            "total_texto": formato_clp(total_comprado),
            "ultima": pedidos[0].creada if pedidos else None,
        }
        return contexto


class AlertasInventarioView(RequiereRolMixin, TemplateView):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request, *args, **kwargs):
        from django.http import JsonResponse
        from django.template.loader import render_to_string
        from .alertas import insumos_con_alerta
        alertas = insumos_con_alerta()
        response = JsonResponse({
            "cantidad": len(alertas),
            "html": render_to_string("panel/_alertas_stock.html", {"alertas_inventario": alertas}),
        })
        response["Cache-Control"] = "no-store, private"
        return response
