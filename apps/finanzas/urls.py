from django.urls import path

from .views import (
    FinanzasEgresoEditarView,
    FinanzasEgresoEliminarView,
    FinanzasEgresoNuevoView,
    FinanzasEgresosView,
    FinanzasIngresosView,
    FinanzasMermaNuevaView,
    FinanzasMermasView,
    FinanzasRentabilidadView,
    FinanzasResumenView,
)

urlpatterns = [
    path("cuenta/gestion/finanzas/", FinanzasResumenView.as_view(), name="finanzas_gestion"),
    path("cuenta/gestion/finanzas/ingresos/", FinanzasIngresosView.as_view(), name="finanzas_ingresos"),
    path("cuenta/gestion/finanzas/egresos/", FinanzasEgresosView.as_view(), name="finanzas_egresos"),
    path("cuenta/gestion/finanzas/rentabilidad/", FinanzasRentabilidadView.as_view(), name="finanzas_rentabilidad"),
    path("cuenta/gestion/finanzas/mermas/", FinanzasMermasView.as_view(), name="finanzas_mermas"),
    path("cuenta/gestion/finanzas/mermas/nueva/", FinanzasMermaNuevaView.as_view(), name="finanzas_merma_nueva"),
    path("cuenta/gestion/finanzas/nuevo/", FinanzasEgresoNuevoView.as_view(), name="finanzas_nuevo"),
    path("cuenta/gestion/finanzas/<int:pk>/editar/", FinanzasEgresoEditarView.as_view(), name="finanzas_editar"),
    path("cuenta/gestion/finanzas/<int:pk>/eliminar/", FinanzasEgresoEliminarView.as_view(), name="finanzas_eliminar"),
]
