import secrets

from django import forms
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import transaction
from django.db.models import F, Sum
from django.core.paginator import Paginator
from datetime import datetime, time, timedelta
from django.utils import timezone
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from apps.catalogo.models import Producto
from apps.cuentas.models import Usuario
from apps.cuentas.permisos import RequiereRolMixin
from apps.panel.navegacion import contexto_panel
from apps.pedidos.models import EventoPedido, Pedido
from apps.pedidos.servicios import cambiar_estado

from apps.panel.demostracion import filtro_demo

from .formularios import AjusteForm, EntradaForm, InsumoForm, RecetaForm, ConsumosFiltroForm
from .models import Abastecimiento, ConsumoPedido, Insumo, MovimientoInventario, Receta, RecetaIngrediente
from .servicios import (
    agregar_ingrediente,
    diagnosticar_lineas_preparacion,
    guardar_insumo,
    quitar_ingrediente,
    registrar_movimiento,
    revisar_disponibilidad_preparacion,
)

TEXTO_PRODUCCION = "Organiza y supervisa el trabajo del taller."

REGLA_PROVISIONAL = (
    "Descuento de insumos: ni la cotización ni la creación del pedido "
    "descuentan existencias. El descuento ocurre una sola vez al pasar a En preparación, "
    "solo si cada producto tiene receta completa y hay existencia suficiente. Rollitos de "
    "sabores descuenta según los sabores del detalle (4 unidades con un sabor; 2 y 2 con "
    "dos). Si falta la receta o los sabores, el pedido sigue pendiente. Cancelar después "
    "de iniciar la preparación no devuelve existencias."
)

AVANCES = {
    Pedido.Estado.RECIBIDO: {Pedido.Estado.EN_PREPARACION},
    Pedido.Estado.EN_PREPARACION: {Pedido.Estado.LISTO},
    Pedido.Estado.LISTO: {Pedido.Estado.ENTREGADO},
}

COLUMNAS_PRODUCCION = (
    (Pedido.Estado.RECIBIDO, "Por preparar", "preparar"),
    (Pedido.Estado.EN_PREPARACION, "En preparación", "preparacion"),
    (Pedido.Estado.LISTO, "Listos", "listos"),
)


def _panel(clave, titulo, introduccion):
    panel = dict(contexto_panel(clave))
    panel["titulo"] = titulo
    panel["introduccion"] = introduccion
    return panel


def _clave(request, nombre):
    clave = request.session.get(nombre)
    if not clave:
        clave = secrets.token_hex(16)
        request.session[nombre] = clave
    return clave


class ListaInsumosView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        from django.db.models import Count, Q

        texto = " ".join((request.GET.get("q") or "").split())[:120]
        aviso = (request.GET.get("aviso") or "").strip()
        if aviso not in ("", "bajo", "agotado", "critico"):
            aviso = ""
        base = filtro_demo(Insumo.objects.all(), request)
        totales = base.aggregate(
            registrados=Count("id"),
            bajos=Count("id", filter=Q(activo=True, existencia__gt=0, existencia__lte=F("stock_minimo"))),
            agotados=Count("id", filter=Q(activo=True, existencia=0)),
            alerta_minimo=Count("id", filter=Q(activo=True, existencia__lte=F("stock_minimo"))),
        )
        consulta = base
        if texto:
            consulta = consulta.filter(nombre__icontains=texto)
        if aviso == "bajo":
            consulta = consulta.filter(activo=True, existencia__lte=F("stock_minimo"))
        elif aviso == "agotado":
            consulta = consulta.filter(activo=True, existencia=0)
        elif aviso == "critico":
            consulta = consulta.filter(activo=True, stock_critico__isnull=False, existencia__lte=F("stock_critico"), existencia__gt=0)
        return render(
            request,
            "inventario/insumos.html",
            {
                "panel": _panel(
                    "gestion",
                    "Inventario",
                    "Controla las existencias y el abastecimiento de insumos.",
                ),
                "cuenta": request.user,
                "insumos": consulta,
                "busqueda": texto,
                "aviso": aviso,
                "bajos": totales["alerta_minimo"] or 0,
                "resumen": {
                    "registrados": totales["registrados"] or 0,
                    "bajos": totales["bajos"] or 0,
                    "agotados": totales["agotados"] or 0,
                },
                "mostrando": consulta.count(),
                "total_registros": totales["registrados"] or 0,
                "hay_filtros": bool(texto or aviso),
                "pestana_inventario": "existencias",
            },
        )


class InsumoNuevoView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        return self._render(request, InsumoForm())

    def post(self, request):
        formulario = InsumoForm(request.POST)
        if not formulario.is_valid():
            return self._render(request, formulario)
        try:
            insumo = guardar_insumo(
                insumo=Insumo(),
                nombre=formulario.cleaned_data["nombre"],
                unidad=formulario.cleaned_data["unidad"],
                stock_minimo=formulario.cleaned_data["stock_minimo"],
                stock_critico=formulario.cleaned_data.get("stock_critico"),
                activo=formulario.cleaned_data["activo"],
            )
        except ValidationError as exc:
            formulario.add_error(None, exc)
            return self._render(request, formulario)
        messages.success(request, f"{insumo.nombre} quedó registrado con existencia 0.")
        return redirect("inventario_gestion")

    def _render(self, request, formulario):
        return render(
            request,
            "inventario/insumo_formulario.html",
            {
                "panel": _panel(
                    "gestion",
                    "Nuevo insumo",
                    "La existencia inicial es cero. El stock entra por un movimiento.",
                ),
                "cuenta": request.user,
                "formulario": formulario,
                "envio": "Crear insumo",
                "modo_edicion": False,
            },
        )


class InsumoEditarView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request, insumo_id):
        insumo = get_object_or_404(Insumo, pk=insumo_id)
        return self._render(
            request,
            insumo,
            InsumoForm(initial=_inicial(insumo), edicion=True, unidad_corta=insumo.unidad_corta),
        )

    def post(self, request, insumo_id):
        insumo = get_object_or_404(Insumo, pk=insumo_id)
        formulario = InsumoForm(
            request.POST,
            initial=_inicial(insumo),
            edicion=True,
            unidad_corta=insumo.unidad_corta,
        )
        if not formulario.is_valid():
            return self._render(request, insumo, formulario)
        try:
            guardar_insumo(
                insumo=insumo,
                nombre=formulario.cleaned_data["nombre"],
                unidad=insumo.unidad,
                stock_minimo=formulario.cleaned_data["stock_minimo"],
                stock_critico=formulario.cleaned_data.get("stock_critico"),
                activo=formulario.cleaned_data["activo"],
            )
        except ValidationError as exc:
            formulario.add_error(None, exc)
            return self._render(request, insumo, formulario)
        messages.success(request, "El insumo quedó actualizado. La existencia no se editó desde aquí.")
        return redirect("inventario_gestion")

    def _render(self, request, insumo, formulario):
        return render(
            request,
            "inventario/insumo_formulario.html",
            {
                "panel": _panel(
                    "gestion",
                    insumo.nombre,
                    "Administra la información y los niveles de stock.",
                ),
                "cuenta": request.user,
                "formulario": formulario,
                "envio": "Guardar cambios",
                "insumo": insumo,
                "modo_edicion": True,
                "disponibilidad": _disponibilidad(insumo),
            },
        )


def _inicial(insumo):
    critico = ""
    if insumo.stock_critico is not None:
        critico = f"{insumo.stock_critico:f}".rstrip("0").rstrip(".") or "0"
    return {
        "nombre": insumo.nombre,
        "unidad": insumo.unidad,
        "stock_minimo": f"{insumo.stock_minimo:f}".rstrip("0").rstrip(".") or "0",
        "stock_critico": critico,
        "activo": insumo.activo,
    }


def _disponibilidad(insumo):
    from decimal import Decimal

    existencia = insumo.existencia
    minimo = insumo.stock_minimo
    critico = insumo.stock_critico
    tope = max(existencia, minimo * Decimal("1.15"), (critico or Decimal("0")) * 2, Decimal("1"))

    def pct(valor):
        return float(min(Decimal("100"), max(Decimal("0"), (valor / tope) * Decimal("100"))))

    pct_critico = pct(critico) if critico is not None else 0
    pct_minimo = pct(minimo)
    pct_existencia = pct(existencia)
    if critico is not None:
        degradado = (
            f"linear-gradient(to right, #fde4e1 0%, #fde4e1 {pct_critico:.2f}%, "
            f"#fff3cd {pct_critico:.2f}%, #fff3cd {pct_minimo:.2f}%, "
            f"#e2f0d9 {pct_minimo:.2f}%, #e2f0d9 100%)"
        )
    else:
        degradado = (
            f"linear-gradient(to right, #fff3cd 0%, #fff3cd {pct_minimo:.2f}%, "
            f"#e2f0d9 {pct_minimo:.2f}%, #e2f0d9 100%)"
        )
    mensajes = {
        "normal": "Existencias suficientes",
        "bajo": "Se recomienda abastecer",
        "critico": "Requiere atención prioritaria",
        "agotado": "Sin existencias disponibles",
        "inactivo": "Este insumo está inactivo",
    }
    return {
        "pct_critico": pct_critico,
        "pct_minimo": pct_minimo,
        "pct_existencia": pct_existencia,
        "tiene_critico": critico is not None,
        "critico_texto": insumo._cantidad_texto(critico) if critico is not None else "Sin definir",
        "degradado": degradado,
        "mensaje": mensajes[insumo.nivel_stock],
    }


class _MovimientoView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)
    formulario_clase = None
    tipo = ""
    sesion = ""
    plantilla_titulo = ""
    plantilla_intro = ""

    def get(self, request):
        formulario = self.formulario_clase(initial={"clave": _clave(request, self.sesion)})
        return self._render(request, formulario)

    def post(self, request):
        formulario = self.formulario_clase(request.POST)
        esperada = request.session.get(self.sesion)
        if not esperada or request.POST.get("clave") != esperada:
            messages.error(request, "La solicitud ya no es válida. Vuelve a enviarla.")
            return redirect(request.resolver_match.url_name)
        if not formulario.is_valid():
            return self._render(request, formulario)
        try:
            movimiento, creado = registrar_movimiento(
                insumo=formulario.cleaned_data["insumo"],
                tipo=self.tipo,
                cantidad=formulario.cleaned_data["cantidad"],
                motivo=formulario.cleaned_data["motivo"],
                usuario=request.user,
                clave=esperada,
                abastecimiento={k: formulario.cleaned_data.get(k) for k in ("es_compra", "fecha_compra", "precio_compra", "proveedor", "caducidad", "lote", "observaciones", "tipo_referencia", "referencia_compra")} if self.tipo == MovimientoInventario.Tipo.ENTRADA else None,
            )
        except ValidationError as exc:
            formulario.add_error(None, exc)
            return self._render(request, formulario)
        request.session.pop(self.sesion, None)
        if creado:
            messages.success(request, f"El movimiento quedó registrado. Existencia: {movimiento.existencia_resultante}.")
        else:
            messages.info(request, "Ese movimiento ya estaba registrado y no se aplicó de nuevo.")
        return redirect("inventario_movimientos")

    def _render(self, request, formulario):
        return render(
            request,
            "inventario/movimiento_formulario.html",
            {
                "panel": _panel("gestion", self.plantilla_titulo, self.plantilla_intro),
                "cuenta": request.user,
                "formulario": formulario,
            },
        )


class EntradaView(_MovimientoView):
    formulario_clase = EntradaForm
    tipo = MovimientoInventario.Tipo.ENTRADA
    sesion = "clave_entrada"
    plantilla_titulo = "Entrada de stock"
    plantilla_intro = "Registra el ingreso de insumos a tu inventario."
    plantilla = "inventario/entrada_formulario.html"

    def _render(self, request, formulario):
        return render(
            request,
            self.plantilla,
            {
                "panel": _panel("gestion", self.plantilla_titulo, self.plantilla_intro),
                "cuenta": request.user,
                "formulario": formulario,
            },
        )



class AjusteView(_MovimientoView):
    formulario_clase = AjusteForm
    tipo = MovimientoInventario.Tipo.AJUSTE
    sesion = "clave_ajuste"
    plantilla_titulo = "Ajuste de existencia"
    plantilla_intro = "El ajuste queda auditado con motivo y responsable. No deja existencia negativa."


def _formato_cantidad_mov(valor):
    from decimal import Decimal

    texto = f"{Decimal(valor):f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto or "0"


def _etiqueta_tipo_mov(tipo):
    if tipo == MovimientoInventario.Tipo.CONSUMO:
        return "Consumo"
    if tipo == MovimientoInventario.Tipo.ENTRADA:
        return "Entrada"
    if tipo == MovimientoInventario.Tipo.AJUSTE:
        return "Ajuste"
    return tipo


def _responsable_mov(usuario):
    if not usuario:
        return "—"
    nombre = (usuario.get_full_name() or "").strip()
    if nombre:
        return nombre
    if getattr(usuario, "rol", "") == Usuario.Rol.ADMINISTRADORA or usuario.is_superuser:
        return "Administradora"
    return usuario.get_username()


def _fila_movimiento(movimiento):
    cantidad = movimiento.cantidad
    anterior = movimiento.existencia_resultante - cantidad
    tipo_corto = _etiqueta_tipo_mov(movimiento.tipo)
    cantidad_texto = _formato_cantidad_mov(cantidad)
    if cantidad > 0 and not cantidad_texto.startswith("+"):
        cantidad_texto = f"+{cantidad_texto}"
    return {
        "id": movimiento.pk,
        "fecha": movimiento.creada,
        "insumo": movimiento.insumo.nombre,
        "unidad": movimiento.insumo.get_unidad_display(),
        "tipo": movimiento.tipo,
        "tipo_corto": tipo_corto,
        "tipo_largo": movimiento.get_tipo_display(),
        "cantidad": cantidad,
        "cantidad_texto": cantidad_texto,
        "es_negativo": cantidad < 0,
        "stock_anterior": _formato_cantidad_mov(anterior),
        "stock_final": _formato_cantidad_mov(movimiento.existencia_resultante),
        "motivo": movimiento.motivo,
        "responsable": _responsable_mov(movimiento.usuario),
        "pedido_codigo": movimiento.pedido.codigo if movimiento.pedido_id else "",
        "pedido_url": (
            reverse("pedido_gestion", args=[movimiento.pedido.codigo])
            if movimiento.pedido_id
            else ""
        ),
    }


class MovimientosView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        busqueda = (request.GET.get("q") or "").strip()
        tipo = (request.GET.get("tipo") or "").strip()
        fecha_desde = (request.GET.get("desde") or "").strip()
        fecha_hasta = (request.GET.get("hasta") or "").strip()

        consulta = MovimientoInventario.objects.select_related("insumo", "usuario", "pedido")
        if busqueda:
            consulta = consulta.filter(insumo__nombre__icontains=busqueda)
        if tipo in {
            MovimientoInventario.Tipo.ENTRADA,
            MovimientoInventario.Tipo.AJUSTE,
            MovimientoInventario.Tipo.CONSUMO,
        }:
            consulta = consulta.filter(tipo=tipo)
        if fecha_desde:
            try:
                inicio = timezone.make_aware(datetime.combine(datetime.strptime(fecha_desde, "%Y-%m-%d").date(), time.min))
                consulta = consulta.filter(creada__gte=inicio)
            except ValueError:
                fecha_desde = ""
        if fecha_hasta:
            try:
                dia = datetime.strptime(fecha_hasta, "%Y-%m-%d").date()
                fin = timezone.make_aware(datetime.combine(dia + timedelta(days=1), time.min))
                consulta = consulta.filter(creada__lt=fin)
            except ValueError:
                fecha_hasta = ""

        conteos = {
            "entradas": consulta.filter(tipo=MovimientoInventario.Tipo.ENTRADA).count(),
            "consumos": consulta.filter(tipo=MovimientoInventario.Tipo.CONSUMO).count(),
            "ajustes": consulta.filter(tipo=MovimientoInventario.Tipo.AJUSTE).count(),
        }
        pagina = Paginator(consulta.order_by("-creada", "-pk"), 20).get_page(request.GET.get("pagina"))
        filas = [_fila_movimiento(mov) for mov in pagina.object_list]

        grupos = []
        for fila in filas:
            clave = timezone.localtime(fila["fecha"]).date()
            if not grupos or grupos[-1]["fecha"] != clave:
                grupos.append({"fecha": clave, "filas": [fila]})
            else:
                grupos[-1]["filas"].append(fila)

        parametros = request.GET.copy()
        parametros.pop("pagina", None)
        return render(
            request,
            "inventario/movimientos.html",
            {
                "panel": _panel(
                    "gestion",
                    "Movimientos",
                    "Consulta el historial de entradas, consumos y ajustes de tus insumos.",
                ),
                "cuenta": request.user,
                "pagina": pagina,
                "filas": filas,
                "grupos": grupos,
                "conteos": conteos,
                "busqueda": busqueda,
                "tipo": tipo,
                "fecha_desde": fecha_desde,
                "fecha_hasta": fecha_hasta,
                "hay_filtros": bool(busqueda or tipo or fecha_desde or fecha_hasta),
                "filtros_url": parametros.urlencode(),
                "pestana_inventario": "movimientos",
            },
        )


class ReporteConsumosView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        from apps.panel.demostracion import criterio_demo

        formulario = ConsumosFiltroForm(request.GET)
        consulta = MovimientoInventario.objects.filter(tipo=MovimientoInventario.Tipo.CONSUMO)
        resumen = []
        if formulario.is_valid():
            datos = formulario.cleaned_data
            if not datos.get("incluir_demo"):
                consulta = consulta.exclude(criterio_demo("pedido__cotizacion__observaciones"))
            if datos["fecha_inicial"]:
                inicio = timezone.make_aware(datetime.combine(datos["fecha_inicial"], time.min))
                consulta = consulta.filter(creada__gte=inicio)
            if datos["fecha_final"]:
                # Límite superior exclusivo: incluye el día final completo.
                if datos["fecha_final"].year < 9999:
                    fin = timezone.make_aware(datetime.combine(datos["fecha_final"] + timedelta(days=1), time.min))
                    consulta = consulta.filter(creada__lt=fin)
                else:
                    consulta = consulta.filter(creada__date__lte=datos["fecha_final"])
            for campo in ("insumo", "pedido"):
                if datos[campo]:
                    consulta = consulta.filter(**{campo: datos[campo]})
            resumen = list(consulta.order_by().values("insumo_id", "insumo__nombre", "insumo__unidad")
                           .annotate(consumido=-Sum("cantidad")).order_by("insumo__nombre", "insumo_id"))
        else:
            consulta = consulta.none()
        pagina = Paginator(consulta.select_related("insumo", "pedido", "usuario").annotate(
            cantidad_utilizada=-F("cantidad")).order_by("-creada", "-pk"), 50).get_page(request.GET.get("pagina"))
        parametros = request.GET.copy()
        parametros.pop("pagina", None)
        return render(request, "inventario/reporte_consumos.html", {
            "panel": _panel("gestion", "Insumos utilizados", "Consumos reales de producción por período, insumo y pedido."),
            "cuenta": request.user, "formulario": formulario, "resumen_consumos": resumen,
            "pagina": pagina, "filtros_url": parametros.urlencode(),
            "pestana_inventario": "consumos",
        })


class RecetasView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        busqueda = (request.GET.get("q") or "").strip()
        vista = (request.GET.get("vista") or "lista").strip()
        if vista not in {"lista", "cuadricula"}:
            vista = "lista"
        productos = Producto.objects.prefetch_related(
            "recetas__ingredientes__insumo", "recetas__variante"
        ).order_by("nombre")
        if busqueda:
            productos = productos.filter(nombre__icontains=busqueda)
        return render(
            request,
            "inventario/recetas.html",
            {
                "panel": _panel(
                    "gestion",
                    "Recetas",
                    "Ninguna receta viene cargada. Un producto sin ingredientes queda pendiente de configuración.",
                ),
                "cuenta": request.user,
                "productos": productos,
                "busqueda": busqueda,
                "vista": vista,
                "slug_rollitos": "rollitos-de-sabores",
                "pestana_inventario": "recetas",
            },
        )

    def post(self, request):
        if request.POST.get("accion") != "quitar":
            messages.error(request, "No se reconoció la acción.")
            return redirect("inventario_recetas")
        vista = (request.POST.get("vista") or "lista").strip()
        if vista not in {"lista", "cuadricula"}:
            vista = "lista"
        try:
            quitar_ingrediente(ingrediente_id=request.POST.get("ingrediente"))
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, "El ingrediente quedó fuera de la receta. El stock no cambió.")
        return redirect(f"{reverse('inventario_recetas')}?vista={vista}")


class RecetaNuevaView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)

    def get(self, request):
        return self._render(request, RecetaForm(initial={
            "producto": request.GET.get("producto"), "variante": request.GET.get("variante"),
        }))

    def post(self, request):
        formulario = RecetaForm(request.POST)
        if not formulario.is_valid():
            return self._render(request, formulario)
        try:
            agregar_ingrediente(
                producto=formulario.cleaned_data["producto"],
                variante=formulario.cleaned_data.get("variante"),
                insumo=formulario.cleaned_data["insumo"],
                cantidad=formulario.cleaned_data["cantidad"],
                rendimiento=formulario.cleaned_data["rendimiento"],
                unidad=formulario.cleaned_data["unidad"],
            )
        except ValidationError as exc:
            formulario.add_error(None, exc)
            return self._render(request, formulario)
        messages.success(request, "El ingrediente quedó en la receta. No se creó un producto nuevo.")
        return redirect("inventario_recetas")

    def _render(self, request, formulario):
        return render(
            request,
            "inventario/receta_formulario.html",
            {
                "panel": _panel("gestion", "Configurar receta", "Indica solo las cantidades confirmadas de cada insumo."),
                "cuenta": request.user,
                "formulario": formulario,
            },
        )


class RecetaEditarView(RecetaNuevaView):
    """Edita ingredientes con el formulario y el servicio existentes, solo administración."""

    def _cargar(self, request, receta_id):
        self.receta = get_object_or_404(
            Receta.objects.exclude(alcance__startswith="ejemplo:").select_related("producto", "variante"),
            pk=receta_id,
        )
        self.ingrediente = None
        identificador = request.GET.get("ingrediente")
        if identificador is not None:
            if not identificador.isdecimal() or len(identificador) > 18:
                raise Http404("No encontramos ese ingrediente.")
            self.ingrediente = get_object_or_404(self.receta.ingredientes, pk=identificador)

    def _formulario(self, datos=None):
        inicial = {"producto": self.receta.producto_id, "variante": self.receta.variante_id,
                   "rendimiento": self.receta.rendimiento}
        if self.ingrediente:
            inicial.update(insumo=self.ingrediente.insumo_id, cantidad=self.ingrediente.cantidad,
                           unidad=self.ingrediente.insumo.unidad)
            if datos is not None:
                datos = datos.copy()
                datos["insumo"] = str(self.ingrediente.insumo_id)
        formulario = RecetaForm(datos, initial=inicial)
        # No aceptar que el POST traslade una receta o ingrediente a otro producto.
        for campo in ("producto", "variante"):
            formulario.fields[campo].disabled = True
        if self.ingrediente:
            # Nombre visible en plantilla; valor fijo en campo oculto.
            formulario.fields["insumo"].widget = forms.HiddenInput()
        return formulario

    def get(self, request, receta_id):
        self._cargar(request, receta_id)
        return self._render(request, self._formulario())

    def post(self, request, receta_id):
        self._cargar(request, receta_id)
        formulario = self._formulario(request.POST)
        if formulario.is_valid():
            try:
                agregar_ingrediente(**{campo: formulario.cleaned_data.get(campo) for campo in
                    ("producto", "variante", "insumo", "cantidad", "rendimiento", "unidad")})
            except ValidationError as exc:
                formulario.add_error(None, exc)
            else:
                messages.success(request, "La receta quedó actualizada. Las existencias y los consumos anteriores no cambiaron.")
                return redirect("inventario_receta_editar", receta_id=self.receta.pk)
        return self._render(request, formulario)

    def _render(self, request, formulario):
        return render(request, "inventario/receta_editar.html", {
            "panel": _panel("gestion", "Editar receta", self.receta.producto.nombre),
            "cuenta": request.user, "receta": self.receta, "formulario": formulario,
            "ingrediente_actual": self.ingrediente,
            "ingredientes": self.receta.ingredientes.select_related("insumo"),
        })


class _ProduccionLista(RequiereRolMixin, View):
    panel_clave = "gestion"
    ruta_detalle = "produccion_gestion_detalle"

    def get(self, request):
        estado = (request.GET.get("estado") or "").strip()
        vista = (request.GET.get("vista") or "tablero").strip()
        if vista not in {"tablero", "listado"}:
            vista = "tablero"
        consulta = Pedido.objects.filter(
            estado__in=(Pedido.Estado.RECIBIDO, Pedido.Estado.EN_PREPARACION, Pedido.Estado.LISTO)
        ).select_related("responsable").prefetch_related("lineas")
        consulta = filtro_demo(consulta, request, "cotizacion__observaciones")
        if request.user.rol == Usuario.Rol.AYUDANTE and not request.user.is_superuser:
            consulta = consulta.filter(responsable=request.user)
        pedidos = list(consulta.order_by("creada", "id"))
        for pedido in pedidos:
            lineas = list(pedido.lineas.all())
            pedido.linea_principal = lineas[0] if lineas else None
            pedido.unidades = sum((linea.cantidad for linea in lineas), 0)
            pedido.productos_extra = max(0, len(lineas) - 1)
        columnas = []
        for valor, etiqueta, tono in COLUMNAS_PRODUCCION:
            items = [pedido for pedido in pedidos if pedido.estado == valor]
            columnas.append({
                "valor": valor,
                "etiqueta": etiqueta,
                "tono": tono,
                "pedidos": items,
                "count": len(items),
            })
        filtrados = pedidos
        if estado in {Pedido.Estado.RECIBIDO, Pedido.Estado.EN_PREPARACION, Pedido.Estado.LISTO}:
            filtrados = [pedido for pedido in pedidos if pedido.estado == estado]
        return render(
            request,
            "inventario/produccion_lista.html",
            {
                "panel": _panel(
                    self.panel_clave,
                    "Trabajo asignado" if request.resolver_match.url_name == "trabajo_asignado" else "Producción",
                    TEXTO_PRODUCCION,
                ),
                "regla": REGLA_PROVISIONAL,
                "cuenta": request.user,
                "pedidos": filtrados,
                "columnas": columnas,
                "conteos": {col["valor"]: col["count"] for col in columnas},
                "estado": estado,
                "vista": vista,
                "estados": [
                    (Pedido.Estado.RECIBIDO, "Por preparar"),
                    (Pedido.Estado.EN_PREPARACION, "En preparación"),
                    (Pedido.Estado.LISTO, "Listos"),
                ],
                "ruta_detalle": self.ruta_detalle,
            },
        )


class _ProduccionDetalle(RequiereRolMixin, View):
    panel_clave = "gestion"
    ruta_lista = "produccion_gestion"
    ruta_detalle = "produccion_gestion_detalle"

    def _pedido(self, codigo):
        pedido = (
            Pedido.objects.filter(codigo=codigo)
            .select_related("cotizacion")
            .prefetch_related("lineas", "eventos", "eventos__usuario")
            .first()
        )
        if pedido is not None and self.request.user.rol == Usuario.Rol.AYUDANTE and not self.request.user.is_superuser and pedido.responsable_id != self.request.user.pk:
            raise Http404("No encontramos ese pedido.")
        if pedido is None:
            raise Http404("No encontramos ese pedido.")
        return pedido

    def get(self, request, codigo):
        return self._render(request, self._pedido(codigo))

    @transaction.atomic
    def post(self, request, codigo):
        Pedido.objects.select_for_update().filter(codigo=codigo).first()
        pedido = self._pedido(codigo)
        if request.POST.get("accion") == "asignar":
            if not (request.user.is_superuser or request.user.rol == Usuario.Rol.ADMINISTRADORA):
                from django.core.exceptions import PermissionDenied
                raise PermissionDenied
            responsable = request.POST.get("responsable", "").strip()
            ayudante = Usuario.objects.filter(pk=responsable, rol=Usuario.Rol.AYUDANTE, is_active=True).first() if responsable.isdecimal() else None
            if responsable and ayudante is None:
                messages.error(request, "Selecciona una ayudante activa válida.")
            elif pedido.estado in (Pedido.Estado.ENTREGADO, Pedido.Estado.CANCELADO):
                messages.error(request, "No se puede reasignar un pedido cerrado.")
            else:
                pedido.responsable = ayudante
                pedido.save(update_fields=["responsable"])
                EventoPedido.objects.create(pedido=pedido, estado_anterior=pedido.estado,
                    estado_nuevo=pedido.estado, usuario=request.user,
                    nota=f"Asignación: {ayudante.get_username() if ayudante else 'Sin asignar'}.")
                messages.success(request, "La asignación quedó guardada.")
            return redirect(self.ruta_detalle, codigo=pedido.codigo)
        estado = (request.POST.get("estado") or "").strip()
        if estado not in AVANCES.get(pedido.estado, set()):
            messages.error(request, "Ese avance no está permitido en producción.")
            return redirect(self.ruta_detalle, codigo=pedido.codigo)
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
            messages.success(request, "El avance quedó registrado.")
        return redirect(self.ruta_detalle, codigo=pedido.codigo)

    def _render(self, request, pedido):
        opciones = [
            (valor, etiqueta)
            for valor, etiqueta in Pedido.Estado.choices
            if valor in AVANCES.get(pedido.estado, set())
        ]
        siguiente = None
        if pedido.estado == Pedido.Estado.RECIBIDO:
            siguiente = {
                "valor": Pedido.Estado.EN_PREPARACION,
                "etiqueta": "En preparación",
                "accion": "Iniciar preparación",
                "titulo": "Pedido recibido",
                "detalle": "Pendiente de iniciar su elaboración.",
            }
        elif pedido.estado == Pedido.Estado.EN_PREPARACION:
            siguiente = {
                "valor": Pedido.Estado.LISTO,
                "etiqueta": "En preparación",
                "accion": "Marcar como listo",
                "titulo": "Pedido en elaboración",
                "detalle": "La elaboración del pedido está en curso.",
            }
        elif pedido.estado == Pedido.Estado.LISTO:
            siguiente = {
                "valor": None,
                "etiqueta": "Listo",
                "accion": "Ver pedido",
                "titulo": "Preparación finalizada",
                "detalle": "Pedido listo para entregar.",
            }
        orden = {
            Pedido.Estado.RECIBIDO: 1,
            Pedido.Estado.EN_PREPARACION: 2,
            Pedido.Estado.LISTO: 3,
            Pedido.Estado.ENTREGADO: 3,
        }
        actual = orden.get(pedido.estado, 0)
        pasos = []
        for numero, (clave, etiqueta) in enumerate(
            (
                (Pedido.Estado.RECIBIDO, "Recibido"),
                (Pedido.Estado.EN_PREPARACION, "En preparación"),
                (Pedido.Estado.LISTO, "Listo"),
            ),
            start=1,
        ):
            pasos.append({
                "clave": clave,
                "etiqueta": etiqueta,
                "numero": numero,
                "hecho": numero < actual or (pedido.estado == Pedido.Estado.ENTREGADO and numero <= 3),
                "activo": numero == actual and pedido.estado != Pedido.Estado.ENTREGADO,
            })

        consumo = ConsumoPedido.objects.filter(pedido=pedido).first()
        disponibilidad = None
        if pedido.estado == Pedido.Estado.RECIBIDO and not consumo:
            disponibilidad = revisar_disponibilidad_preparacion(pedido=pedido)
            lineas_preparacion = disponibilidad.get("lineas") or []
        else:
            lineas_preparacion = diagnosticar_lineas_preparacion(pedido=pedido)
        sin_consumo_avance = (
            pedido.estado != Pedido.Estado.RECIBIDO and consumo is None
        )

        return render(
            request,
            "inventario/produccion_detalle.html",
            {
                "panel": _panel(self.panel_clave, pedido.codigo, TEXTO_PRODUCCION),
                "regla": REGLA_PROVISIONAL,
                "cuenta": request.user,
                "pedido": pedido,
                "opciones": opciones,
                "siguiente": siguiente,
                "pasos": pasos,
                "disponibilidad": disponibilidad,
                "lineas_preparacion": lineas_preparacion,
                "sin_consumo_avance": sin_consumo_avance,
                "ayudantes": Usuario.objects.filter(rol=Usuario.Rol.AYUDANTE, is_active=True).order_by("first_name", "username"),
                "consumo": consumo,
                "insumos_descontados": [
                    {
                        "movimiento": movimiento,
                        "cantidad_texto": movimiento.insumo._cantidad_texto(abs(movimiento.cantidad)),
                    }
                    for movimiento in pedido.movimientos_inventario.filter(
                        tipo=MovimientoInventario.Tipo.CONSUMO,
                    ).select_related("insumo").order_by("creada", "pk")
                ],
                "ruta_lista": self.ruta_lista,
                "es_administradora": request.user.rol == Usuario.Rol.ADMINISTRADORA or request.user.is_superuser,
            },
        )


class ProduccionGestionView(_ProduccionLista):
    roles = (Usuario.Rol.ADMINISTRADORA,)
    panel_clave = "gestion"
    ruta_detalle = "produccion_gestion_detalle"


class ProduccionGestionDetalleView(_ProduccionDetalle):
    roles = (Usuario.Rol.ADMINISTRADORA,)
    panel_clave = "gestion"
    ruta_lista = "produccion_gestion"
    ruta_detalle = "produccion_gestion_detalle"


class ProduccionTrabajoView(_ProduccionLista):
    roles = (Usuario.Rol.AYUDANTE, Usuario.Rol.ADMINISTRADORA)
    panel_clave = "trabajo"
    ruta_detalle = "produccion_trabajo_detalle"


class ProduccionTrabajoDetalleView(_ProduccionDetalle):
    roles = (Usuario.Rol.AYUDANTE, Usuario.Rol.ADMINISTRADORA)
    panel_clave = "trabajo"
    ruta_lista = "produccion_trabajo"
    ruta_detalle = "produccion_trabajo_detalle"


class FichaInsumoView(RequiereRolMixin, View):
    roles = (Usuario.Rol.ADMINISTRADORA,)
    dias_proximo_vencer = 30

    def get(self, request, insumo_id):
        from decimal import Decimal

        insumo = get_object_or_404(Insumo, pk=insumo_id)
        hoy = timezone.localdate()
        lotes_qs = (
            Abastecimiento.objects.filter(movimiento__insumo=insumo)
            .select_related("movimiento", "movimiento__usuario")
        )
        saldo = lotes_qs.aggregate(total=Sum("saldo"))["total"] or Decimal("0")
        sin_lote = max(Decimal("0"), insumo.existencia - saldo)
        existencia = insumo.existencia or Decimal("0")
        pct_con_lote = float((saldo * 100 / existencia).quantize(Decimal("0.1"))) if existencia else 0
        pct_sin_lote = max(0.0, 100.0 - pct_con_lote) if existencia else 0
        proximo = lotes_qs.filter(saldo__gt=0, caducidad__isnull=False).order_by("caducidad").first()
        critico = insumo.stock_critico
        ultima_compra = lotes_qs.filter(es_compra=True).first()
        limite_proximo = hoy + timedelta(days=self.dias_proximo_vencer)

        lotes_info = []
        for lote in lotes_qs:
            inicial = lote.cantidad_inicial or Decimal("0")
            restante = lote.saldo or Decimal("0")
            diferencia = max(Decimal("0"), inicial - restante)
            pct_saldo = int(round(float(restante * 100 / inicial))) if inicial else 0
            if restante <= 0:
                estado, etiqueta = "sin_saldo", "Sin saldo"
            elif lote.caducidad is None:
                estado, etiqueta = "sin_fecha", "Sin fecha registrada"
            elif lote.caducidad < hoy:
                estado, etiqueta = "vencido", "Vencido"
            elif lote.caducidad <= limite_proximo:
                estado, etiqueta = "proximo", "Próximo a vencer"
            else:
                estado, etiqueta = "vigente", "Vigente"
            lotes_info.append({
                "lote": lote,
                "codigo": lote.lote or "Sin referencia",
                "proveedor": lote.proveedor or "Sin proveedor",
                "inicial_texto": insumo._cantidad_texto(inicial),
                "saldo_texto": insumo._cantidad_texto(restante),
                "diferencia_texto": insumo._cantidad_texto(diferencia),
                "pct_saldo": pct_saldo,
                "estado": estado,
                "etiqueta": etiqueta,
                "ingreso": lote.movimiento.creada,
                "es_compra": lote.es_compra,
                "precio": lote.precio_compra,
                "motivo": lote.movimiento.motivo,
                "observaciones": lote.observaciones,
                "referencia": (
                    f"{lote.get_tipo_referencia_display()} · {lote.referencia_compra}"
                    if lote.referencia_compra else None
                ),
                "responsable": (
                    (lote.movimiento.usuario.get_full_name() or lote.movimiento.usuario.username)
                    if lote.movimiento.usuario_id else "No registrado"
                ),
            })

        existencia_texto = insumo.existencia_texto
        existencia_cifra = existencia_texto.rsplit(" ", 1)[0]
        return render(request, "inventario/ficha.html", {
            "panel": _panel("gestion", insumo.nombre, "Existencias y abastecimientos."),
            "cuenta": request.user,
            "insumo": insumo,
            "existencia_cifra": existencia_cifra,
            "ultima_compra": ultima_compra,
            "ultima_compra_texto": (
                insumo._cantidad_texto(ultima_compra.cantidad_inicial) if ultima_compra else None
            ),
            "proximo": proximo,
            "proximo_saldo_texto": (
                insumo._cantidad_texto(proximo.saldo) if proximo else None
            ),
            "con_lote": saldo,
            "con_lote_texto": insumo._cantidad_texto(saldo),
            "sin_lote": sin_lote,
            "sin_lote_texto": insumo._cantidad_texto(sin_lote),
            "critico_texto": insumo._cantidad_texto(critico) if critico is not None else "Sin definir",
            "pct_con_lote": pct_con_lote,
            "pct_sin_lote": pct_sin_lote,
            "hoy": hoy,
            "lotes_info": lotes_info,
            "lotes_count": len(lotes_info),
        })
