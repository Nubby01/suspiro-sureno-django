from django import forms
from django.utils import timezone

from apps.inventario.models import Insumo

from .models import Merma, MovimientoFinanciero


class MovimientoFinancieroForm(forms.ModelForm):
    class Meta:
        model = MovimientoFinanciero
        fields = ("tipo", "categoria", "concepto", "monto", "fecha", "nota")
        widgets = {
            "concepto": forms.TextInput(attrs={"class": "entrada", "placeholder": "Ej. Arriendo del local"}),
            "monto": forms.NumberInput(attrs={"class": "entrada", "min": "1", "step": "1"}),
            "fecha": forms.DateInput(attrs={"type": "date", "class": "entrada"}),
            "nota": forms.TextInput(attrs={"class": "entrada", "placeholder": "Opcional"}),
            "tipo": forms.Select(attrs={"class": "entrada"}),
            "categoria": forms.Select(attrs={"class": "entrada"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].widget.attrs["max"] = timezone.localdate().isoformat()
        self.fields["fecha"].widget.attrs["min"] = "2000-01-01"
        self.fields["categoria"].choices = [
            (valor, etiqueta)
            for valor, etiqueta in MovimientoFinanciero.Categoria.choices
            if valor != MovimientoFinanciero.Categoria.DEMOSTRACION
        ]

    def clean_categoria(self):
        categoria = self.cleaned_data["categoria"]
        if categoria == MovimientoFinanciero.Categoria.DEMOSTRACION:
            self.add_error("categoria", "Esa categoría no está disponible para registro manual.")
        return categoria

    def save(self, commit=True):
        mov = super().save(commit=False)
        mov.es_demostracion = False
        mov.clave_demo = ""
        if commit:
            mov.save()
        return mov


class MermaForm(forms.ModelForm):
    class Meta:
        model = Merma
        fields = ("insumo", "cantidad", "fecha", "motivo")
        widgets = {
            "insumo": forms.Select(attrs={"class": "entrada"}),
            "cantidad": forms.NumberInput(attrs={"class": "entrada", "min": "0.001", "step": "0.001"}),
            "fecha": forms.DateInput(attrs={"type": "date", "class": "entrada"}),
            "motivo": forms.TextInput(attrs={"class": "entrada", "placeholder": "Ej. Producto quemado en horno"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["insumo"].queryset = Insumo.objects.filter(activo=True).exclude(
            nombre__startswith="DEMO · "
        ).order_by("nombre")
        self.fields["fecha"].widget.attrs["max"] = timezone.localdate().isoformat()
        self.fields["fecha"].widget.attrs["min"] = "2000-01-01"
        self.fields["cantidad"].help_text = "Se descontará del inventario al confirmar."
