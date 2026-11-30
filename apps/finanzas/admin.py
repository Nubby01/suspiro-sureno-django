from django.contrib import admin

from .models import Merma, MovimientoFinanciero


@admin.register(MovimientoFinanciero)
class MovimientoFinancieroAdmin(admin.ModelAdmin):
    list_display = ("fecha", "tipo", "categoria", "concepto", "monto", "es_demostracion")
    list_filter = ("tipo", "categoria", "es_demostracion")
    search_fields = ("concepto", "nota", "clave_demo")
    readonly_fields = ("creada", "actualizada", "clave_demo")


@admin.register(Merma)
class MermaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "insumo", "cantidad", "monto_valorizado", "es_demostracion")
    list_filter = ("es_demostracion", "fecha")
    search_fields = ("motivo", "insumo__nombre", "clave_demo")
    readonly_fields = ("creada", "clave_demo", "movimiento")
