from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, TemplateView, UpdateView

from apps.cuentas.models import Usuario
from apps.cuentas.permisos import RequiereRolMixin
from apps.panel.navegacion import contexto_panel

from .forms import MermaForm, MovimientoFinancieroForm
from .models import MovimientoFinanciero
from .servicios import (
    evolucion_mensual,
    listar_egresos,
    listar_ingresos,
    listar_mermas,
    registrar_merma,
    rentabilidad_pedidos,
    resumen_finanzas,
)


def _panel_finanzas(titulo, introduccion):
    panel = dict(contexto_panel("gestion"))
    panel["titulo"] = titulo
    panel["introduccion"] = introduccion
    return panel


def _filtros(request):
    from apps.panel.demostracion import origen_finanzas_desde_request

    return {
        "periodo": request.GET.get("periodo", "mes"),
        "origen": origen_finanzas_desde_request(request, defecto="reales"),
        "desde": request.GET.get("desde", ""),
        "hasta": request.GET.get("hasta", ""),
    }


def _kwargs_periodo(filtros):
    return {
        "periodo": filtros["periodo"],
        "origen": filtros["origen"],
        "desde": filtros["desde"] or None,
        "hasta": filtros["hasta"] or None,
    }


class _FinanzasMixin(RequiereRolMixin):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        filtros = _filtros(self.request)
        contexto["panel"] = _panel_finanzas(
            getattr(self, "titulo_panel", "Finanzas"),
            getattr(self, "intro_panel", "Revisa ingresos, egresos y el saldo del taller."),
        )
        contexto["cuenta"] = self.request.user
        contexto["filtros"] = filtros
        contexto["periodos"] = (
            ("dia", "Hoy"),
            ("semana", "Semana"),
            ("mes", "Mes"),
            ("anio", "Año"),
            ("30", "30 días"),
            ("90", "90 días"),
        )
        contexto["origenes"] = (
            ("reales", "Operación habitual"),
            ("presentacion", "Incluir histórico"),
            ("demo", "Solo histórico"),
        )
        from django.conf import settings
        from apps.panel.demostracion import ESCENARIO_HISTORICO, escenario_actual

        contexto["MODO_PRESENTACION"] = bool(getattr(settings, "MODO_PRESENTACION", False))
        if contexto["MODO_PRESENTACION"] and filtros["origen"] == "reales":
            filtros["origen"] = "presentacion"
            contexto["filtros"] = filtros
        contexto["es_presentacion"] = (
            contexto["MODO_PRESENTACION"]
            or escenario_actual(self.request) == ESCENARIO_HISTORICO
            or filtros["origen"] in {"presentacion", "demo"}
        )
        return contexto


class FinanzasResumenView(_FinanzasMixin, TemplateView):
    template_name = "finanzas/resumen.html"
    titulo_panel = "Finanzas"
    intro_panel = "Resumen de ingresos, egresos, costos y resultado operativo."

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        kwargs_p = _kwargs_periodo(contexto["filtros"])
        contexto["resumen"] = resumen_finanzas(**kwargs_p)
        contexto["ingresos"] = listar_ingresos(**kwargs_p)
        contexto["egresos"] = listar_egresos(**kwargs_p)
        contexto["evolucion"] = evolucion_mensual(origen=kwargs_p["origen"])
        return contexto


class FinanzasIngresosView(_FinanzasMixin, TemplateView):
    template_name = "finanzas/ingresos.html"
    titulo_panel = "Ingresos"
    intro_panel = "Ventas por pedido e ingresos manuales del período."

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["listado"] = listar_ingresos(**_kwargs_periodo(contexto["filtros"]))
        return contexto


class FinanzasEgresosView(_FinanzasMixin, TemplateView):
    template_name = "finanzas/egresos.html"
    titulo_panel = "Egresos"
    intro_panel = "Compras de insumos y gastos operativos del período."

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["listado"] = listar_egresos(**_kwargs_periodo(contexto["filtros"]))
        return contexto


class FinanzasRentabilidadView(_FinanzasMixin, TemplateView):
    template_name = "finanzas/rentabilidad.html"
    titulo_panel = "Rentabilidad"
    intro_panel = "Margen por pedido según costos de producción valorizados."

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        kwargs_p = _kwargs_periodo(contexto["filtros"])
        contexto["resumen"] = resumen_finanzas(**kwargs_p)
        contexto["listado"] = rentabilidad_pedidos(**kwargs_p)
        return contexto


class FinanzasMermasView(_FinanzasMixin, TemplateView):
    template_name = "finanzas/mermas.html"
    titulo_panel = "Mermas"
    intro_panel = "Pérdidas de insumos, valorización y descuento de inventario."

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["listado"] = listar_mermas(**_kwargs_periodo(contexto["filtros"]))
        return contexto


class FinanzasMermaNuevaView(_FinanzasMixin, View):
    titulo_panel = "Registrar merma"
    intro_panel = "Descuenta inventario y registra la valorización si el costo es conocido."

    def get(self, request):
        return self._render(request, MermaForm())

    def post(self, request):
        form = MermaForm(request.POST)
        if not form.is_valid():
            return self._render(request, form)
        try:
            registrar_merma(
                insumo=form.cleaned_data["insumo"],
                cantidad=form.cleaned_data["cantidad"],
                motivo=form.cleaned_data["motivo"],
                fecha=form.cleaned_data["fecha"],
                usuario=request.user,
                es_demostracion=False,
            )
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return self._render(request, form)
        messages.success(request, "Merma registrada. El inventario se descontó una sola vez.")
        return redirect("finanzas_mermas")

    def _render(self, request, form):
        contexto = {
            "panel": _panel_finanzas(self.titulo_panel, self.intro_panel),
            "cuenta": request.user,
            "formulario": form,
            "filtros": _filtros(request),
            "periodos": (),
            "origenes": (),
            "es_presentacion": False,
        }
        return render(request, "finanzas/merma_formulario.html", contexto)


class FinanzasEgresoNuevoView(_FinanzasMixin, CreateView):
    template_name = "finanzas/egreso_formulario.html"
    form_class = MovimientoFinancieroForm
    titulo_panel = "Registrar movimiento"
    intro_panel = "Añade un ingreso o egreso manual sin alterar pedidos ni ventas."

    def get_initial(self):
        inicial = super().get_initial()
        inicial["tipo"] = self.request.GET.get("tipo") or MovimientoFinanciero.Tipo.EGRESO
        return inicial

    def form_valid(self, form):
        mov = form.save(commit=False)
        mov.creado_por = self.request.user
        mov.es_demostracion = False
        mov.save()
        messages.success(self.request, "Movimiento registrado.")
        if mov.tipo == MovimientoFinanciero.Tipo.INGRESO:
            return redirect("finanzas_ingresos")
        return redirect("finanzas_egresos")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["modo"] = "nuevo"
        return contexto


class FinanzasEgresoEditarView(_FinanzasMixin, UpdateView):
    template_name = "finanzas/egreso_formulario.html"
    form_class = MovimientoFinancieroForm
    model = MovimientoFinanciero
    titulo_panel = "Editar movimiento"
    intro_panel = "Solo se pueden editar movimientos manuales comerciales."

    def get_queryset(self):
        return MovimientoFinanciero.objects.filter(es_demostracion=False)

    def form_valid(self, form):
        messages.success(self.request, "Movimiento actualizado.")
        return super().form_valid(form)

    def get_success_url(self):
        if self.object.tipo == MovimientoFinanciero.Tipo.INGRESO:
            return reverse("finanzas_ingresos")
        return reverse("finanzas_egresos")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["modo"] = "editar"
        return contexto


class FinanzasEgresoEliminarView(_FinanzasMixin, View):
    def post(self, request, pk):
        mov = get_object_or_404(MovimientoFinanciero, pk=pk, es_demostracion=False)
        tipo = mov.tipo
        mov.delete()
        messages.success(request, "Movimiento eliminado.")
        if tipo == MovimientoFinanciero.Tipo.INGRESO:
            return redirect("finanzas_ingresos")
        return redirect("finanzas_egresos")
