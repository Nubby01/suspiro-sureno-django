from django import forms
from django.utils import timezone

from apps.catalogo.models import Producto, VarianteProducto

from .models import Insumo
from apps.pedidos.models import Pedido
from .servicios import cantidad_exacta


class InsumoSelect(forms.Select):
    """Select de insumos con la unidad en data-unidad para la UI de entrada."""

    def __init__(self, attrs=None, choices=(), unidades=None):
        super().__init__(attrs, choices)
        self.unidades = unidades or {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        clave = str(getattr(value, "value", value) or "")
        if clave in self.unidades:
            option["attrs"]["data-unidad"] = self.unidades[clave]
        return option


class VarianteSelect(forms.Select):
    """Select de variantes con data-producto para filtrar por producto en la UI."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        instancia = getattr(value, "instance", None)
        if instancia is not None and getattr(instancia, "producto_id", None):
            option["attrs"]["data-producto"] = str(instancia.producto_id)
        return option


class _Base(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "entrada")


class InsumoForm(_Base):
    nombre = forms.CharField(label="Nombre del insumo", max_length=120)
    unidad = forms.ChoiceField(label="Unidad de medida", choices=Insumo.Unidad.choices)
    stock_minimo = forms.CharField(
        label="Stock mínimo",
        help_text="Nivel de advertencia para abastecimiento.",
    )
    stock_critico = forms.CharField(
        label="Stock crítico",
        required=False,
        help_text="Nivel que activa las notificaciones.",
    )
    activo = forms.BooleanField(label="Insumo activo", required=False, initial=True)

    def __init__(self, *args, edicion=False, unidad_corta="", **kwargs):
        super().__init__(*args, **kwargs)
        if unidad_corta:
            self.fields["stock_minimo"].label = f"Stock mínimo ({unidad_corta})"
            self.fields["stock_critico"].label = f"Stock crítico ({unidad_corta})"
        if edicion:
            self.fields["unidad"].widget = forms.HiddenInput()

    def clean_stock_critico(self):
        valor = self.cleaned_data.get("stock_critico")
        return None if not valor else cantidad_exacta(valor, minimo=0, permitir_cero=True)

    def clean(self):
        datos = super().clean()
        minimo, critico = datos.get("stock_minimo"), datos.get("stock_critico")
        if minimo is not None and critico is not None and critico > minimo:
            self.add_error("stock_critico", "No puede superar el stock mínimo.")
        return datos

    def clean_nombre(self):
        return (self.cleaned_data.get("nombre") or "").strip()

    def clean_stock_minimo(self):
        return cantidad_exacta(
            self.cleaned_data.get("stock_minimo"),
            minimo=0,
            permitir_cero=True,
        )


class MovimientoForm(_Base):
    insumo = forms.ModelChoiceField(
        label="Insumo",
        queryset=Insumo.objects.filter(activo=True).order_by("nombre"),
        empty_label="Selecciona un insumo",
    )
    cantidad = forms.CharField(label="Cantidad", help_text="Cantidad en la unidad del insumo elegido. Ej.: 5 kg si el insumo usa kilogramos. Hasta 3 decimales.")
    motivo = forms.CharField(label="Motivo", max_length=500, widget=forms.Textarea(attrs={"rows": 3}))
    clave = forms.CharField(widget=forms.HiddenInput)

    def clean_motivo(self):
        return (self.cleaned_data.get("motivo") or "").strip()


class EntradaForm(MovimientoForm):
    es_compra = forms.BooleanField(
        label="Sí, esta entrada corresponde a una compra",
        required=False,
        help_text="Déjalo sin marcar si es donación, devolución, conteo u otro ingreso sin compra.",
    )
    fecha_compra = forms.DateField(label="Fecha de compra", required=False, widget=forms.DateInput(attrs={"type":"date"}, format="%Y-%m-%d"), input_formats=["%Y-%m-%d"])
    precio_compra = forms.DecimalField(
        label="Importe total pagado (CLP)",
        min_value=0,
        max_digits=12,
        decimal_places=2,
        required=False,
        help_text="Total de esta línea de insumo, no el ticket completo si trae varios productos.",
    )
    proveedor = forms.CharField(
        label="Proveedor u origen",
        max_length=160,
        required=False,
        help_text="Nombre del proveedor o del lugar de compra.",
    )
    tipo_referencia = forms.ChoiceField(
        label="Tipo de referencia",
        required=False,
        choices=(
            ("", "Selecciona el tipo"),
            ("documento", "Documento de compra (boleta, factura…)"),
            ("interna", "Referencia interna (sin documento formal)"),
        ),
        help_text="Elige documento si tienes boleta o factura; si no, usa una referencia interna clara.",
    )
    referencia_compra = forms.CharField(
        label="Nº o código de referencia",
        max_length=160,
        required=False,
        help_text="Número del documento o código interno. Un mismo insumo + proveedor + referencia no se puede cargar dos veces. Si el documento trae varios insumos, usa la misma referencia en cada entrada.",
    )
    caducidad = forms.DateField(label="Fecha de caducidad", required=False, widget=forms.DateInput(attrs={"type":"date"}, format="%Y-%m-%d"), input_formats=["%Y-%m-%d"])
    lote = forms.CharField(
        label="Lote o código de envase",
        max_length=100,
        required=False,
        help_text="Si el envase trae un código de lote, anótalo aquí.",
    )
    observaciones = forms.CharField(
        label="Notas del ingreso",
        max_length=1000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Cualquier detalle útil: marca, estado del envase, etc.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        insumos = list(Insumo.objects.filter(activo=True).order_by("nombre"))
        unidades = {str(insumo.pk): insumo.get_unidad_display() for insumo in insumos}
        campo = self.fields["insumo"]
        campo.queryset = Insumo.objects.filter(pk__in=[i.pk for i in insumos]).order_by("nombre")
        campo.widget = InsumoSelect(attrs=campo.widget.attrs, unidades=unidades)
        # Al reemplazar el widget hay que volver a enlazar las opciones del ModelChoiceField.
        campo.widget.choices = campo.choices
        campo.label = "Insumo"
        campo.help_text = ""
        campo.label_from_instance = (
            lambda insumo: f"{insumo.nombre} · {insumo.get_unidad_display()}"
        )
        self.fields["cantidad"].label = "Cantidad"
        self.fields["cantidad"].help_text = "Hasta 3 decimales."
        self.fields["motivo"].label = "Motivo del ingreso"
        self.fields["motivo"].help_text = "Ej.: reposición de stock, donación, devolución."
        self.fields["motivo"].widget.attrs["rows"] = 2
        self.fields["motivo"].widget.attrs["placeholder"] = "Describe por qué entra este stock"
        self.fields["es_compra"].label = "Esta entrada corresponde a una compra"
        self.fields["observaciones"].label = "Observaciones (opcional)"
        self.fields["observaciones"].help_text = ""
        self.fields["observaciones"].widget.attrs["placeholder"] = "Marca, estado del envase u otros detalles..."
        self.fields["observaciones"].widget.attrs["rows"] = 3
        self.fields["fecha_compra"].widget.attrs["max"] = timezone.localdate().isoformat()
        self.fields["fecha_compra"].help_text = "Obligatoria en compras. No puede ser posterior a hoy."
        self.fields["caducidad"].help_text = "Opcional. No puede ser anterior a la fecha de compra."
        for nombre in ("fecha_compra", "caducidad"):
            self.fields[nombre].error_messages["invalid"] = "Introduce una fecha válida."

    def clean(self):
        datos = super().clean()
        compra, caducidad = datos.get("fecha_compra"), datos.get("caducidad")
        if datos.get("es_compra"):
            for campo in ("fecha_compra", "proveedor", "tipo_referencia", "referencia_compra"):
                if not datos.get(campo) and campo not in self.errors:
                    self.add_error(campo, "Obligatorio al registrar una compra.")
            if datos.get("precio_compra") is None and "precio_compra" not in self.errors:
                self.add_error("precio_compra", "Indica el importe total de compra.")
        elif datos.get("tipo_referencia") or datos.get("referencia_compra"):
            self.add_error("es_compra", "Marca compra o deja vacía su referencia.")
        if compra and compra > timezone.localdate():
            self.add_error("fecha_compra", "La fecha de compra no puede ser posterior a hoy.")
        if compra and caducidad and caducidad < compra:
            self.add_error("caducidad", "La caducidad no puede ser anterior a la fecha de compra.")
        if not datos.get("es_compra") and (datos.get("fecha_compra") or datos.get("precio_compra") is not None):
            self.add_error("es_compra", "Marca compra o deja fecha e importe de compra vacíos.")
        return datos

    def clean_cantidad(self):
        return cantidad_exacta(self.cleaned_data.get("cantidad"), minimo=0)


class ConsumosFiltroForm(_Base):
    fecha_inicial = forms.DateField(
        label="Fecha inicial",
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "entrada", "min": "2000-01-01"}),
    )
    fecha_final = forms.DateField(
        label="Fecha final",
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "entrada", "min": "2000-01-01"}),
    )
    insumo = forms.ModelChoiceField(
        label="Insumo",
        queryset=Insumo.objects.order_by("nombre"),
        required=False,
        empty_label="Selecciona un insumo",
    )
    pedido = forms.ModelChoiceField(
        label="Pedido",
        queryset=Pedido.objects.order_by("-creada"),
        required=False,
        empty_label="Selecciona un pedido",
    )
    incluir_demo = forms.BooleanField(label="Incluir presentación", required=False)

    def clean(self):
        datos = super().clean()
        if datos.get("fecha_inicial") and datos.get("fecha_final") and datos["fecha_inicial"] > datos["fecha_final"]:
            self.add_error("fecha_final", "La fecha final no puede ser anterior a la inicial.")
        return datos


class AjusteForm(MovimientoForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cantidad"].help_text = (
            "Número positivo para aumentar y negativo para disminuir. "
            "No deja la existencia bajo cero."
        )

    def clean_cantidad(self):
        return cantidad_exacta(self.cleaned_data.get("cantidad"))


class RecetaForm(_Base):
    producto = forms.ModelChoiceField(
        label="Producto",
        queryset=Producto.objects.order_by("nombre"),
        empty_label="Selecciona un producto",
        widget=forms.Select(),
    )
    variante = forms.ModelChoiceField(
        label="Variante",
        queryset=VarianteProducto.objects.select_related("producto").order_by("producto__nombre", "orden", "id"),
        required=False,
        empty_label="Sin variante (todo el producto)",
        widget=VarianteSelect(),
        help_text="Vacío aplica la receta a todo el producto. Si eliges una variante, solo vale para esa variante.",
    )
    rendimiento = forms.CharField(
        label="Rendimiento",
        help_text="Unidades del producto que produce la receta. Por ejemplo, 1.",
    )
    insumo = forms.ModelChoiceField(
        label="Insumo",
        queryset=Insumo.objects.order_by("nombre"),
        empty_label="Selecciona un insumo",
        widget=forms.Select(),
    )
    unidad = forms.ChoiceField(label="Unidad", choices=Insumo.Unidad.choices)
    cantidad = forms.CharField(
        label="Cantidad requerida",
        help_text="Cantidad del insumo, en su unidad, para el rendimiento indicado.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["variante"].label_from_instance = (
            lambda variante: variante.producto.nombre
            + (f" — {variante.nombre}" if variante.nombre else " — presentación inicial")
        )
        unidades = {
            str(insumo.pk): insumo.get_unidad_display()
            for insumo in self.fields["insumo"].queryset
        }
        campo_insumo = self.fields["insumo"]
        campo_insumo.widget = InsumoSelect(
            attrs={"class": "entrada"},
            unidades=unidades,
        )
        # Al reemplazar el widget hay que volver a enlazar las opciones.
        campo_insumo.widget.choices = campo_insumo.choices
        campo_insumo.label_from_instance = (
            lambda insumo: f"{insumo.nombre} · {insumo.get_unidad_display()}"
        )

    def clean_rendimiento(self):
        return cantidad_exacta(self.cleaned_data.get("rendimiento"), minimo=0)

    def clean_cantidad(self):
        return cantidad_exacta(self.cleaned_data.get("cantidad"), minimo=0)

    def clean(self):
        limpio = super().clean()
        producto = limpio.get("producto")
        variante = limpio.get("variante")
        insumo = limpio.get("insumo")
        if variante is not None and producto is not None and variante.producto_id != producto.pk:
            self.add_error("variante", "La variante no pertenece a ese producto.")
        if insumo is not None and limpio.get("unidad") and limpio.get("unidad") != insumo.unidad:
            self.add_error("unidad", "La unidad debe ser la misma del insumo.")
        return limpio
