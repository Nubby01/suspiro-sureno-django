from .negocio import datos_publicos
from .presentacion import enlaces_disponibles


def navegacion(request):
    nombre = getattr(getattr(request, "resolver_match", None), "url_name", "") or ""
    from apps.panel.navegacion import seccion_activa
    from apps.cotizaciones.carrito import leer
    from apps.catalogo.models import VarianteProducto
    lineas = leer(request) if hasattr(request, "session") else []
    validas = set(VarianteProducto.objects.filter(pk__in=[x["variante_id"] for x in lineas], activa=True, producto__activo=True, producto__categoria__activa=True).values_list("pk", flat=True)) if lineas else set()
    seleccionadas = [x for x in lineas if x["variante_id"] in validas]
    contador = sum(x["cantidad"] for x in seleccionadas)
    from apps.cuentas.models import Usuario
    usuario = getattr(request, "user", None)
    alertas_inventario = None
    escenario_panel = "comercial"
    es_admin_panel = False
    version_escenario = ""
    if usuario and usuario.is_authenticated and (usuario.is_superuser or usuario.rol == Usuario.Rol.ADMINISTRADORA):
        from apps.panel.alertas import insumos_con_alerta
        from apps.panel.demostracion import escenario_actual
        from apps.finanzas.huella_presentacion import VERSION_ESCENARIO
        alertas_inventario = insumos_con_alerta()
        escenario_panel = escenario_actual(request)
        es_admin_panel = True
        version_escenario = VERSION_ESCENARIO
    return {
        "alertas_inventario": alertas_inventario,
        "enlaces_nav": enlaces_disponibles(),
        "negocio": datos_publicos(),
        "seccion_panel": seccion_activa(nombre),
        "contador_cotizacion": contador,
        "lineas_cotizacion": len(seleccionadas),
        "escenario_panel": escenario_panel,
        "escenario_historico": escenario_panel == "historico" if es_admin_panel else False,
        "es_admin_panel": es_admin_panel,
        "version_escenario_panel": version_escenario,
    }
