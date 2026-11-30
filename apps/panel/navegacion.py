"""Estructura visible de cada panel.

El trabajo asignado permite consultar los pedidos a cargo de cada ayudante.
"""

GRUPOS_GESTION = (
    {
        "categoria": "General",
        "modulos": (
            {"etiqueta": "Inicio", "disponible": True, "ruta": "gestion", "icono": "inicio"},
            {"etiqueta": "Catálogo", "disponible": True, "ruta": "catalogo_interno", "icono": "catalogo"},
            {"etiqueta": "Cotizaciones", "disponible": True, "ruta": "cotizaciones_gestion", "icono": "cotizaciones"},
            {"etiqueta": "Pedidos", "disponible": True, "ruta": "pedidos_gestion", "icono": "pedidos"},
        ),
    },
    {
        "categoria": "Operaciones",
        "modulos": (
            {"etiqueta": "Inventario", "disponible": True, "ruta": "inventario_gestion", "icono": "inventario"},
            {"etiqueta": "Producción", "disponible": True, "ruta": "produccion_gestion", "icono": "produccion"},
        ),
    },
    {
        "categoria": "Administración",
        "modulos": (
            {"etiqueta": "Finanzas", "disponible": True, "ruta": "finanzas_gestion", "icono": "finanzas"},
            {"etiqueta": "Clientes", "disponible": True, "ruta": "clientes_gestion", "icono": "clientes"},
            {"etiqueta": "Personal", "disponible": True, "ruta": "personal", "icono": "personal"},
            {"etiqueta": "Mi cuenta", "disponible": True, "ruta": "mi_cuenta", "icono": "cuenta"},
        ),
    },
)

GRUPOS_TRABAJO = (
    {
        "categoria": "General",
        "modulos": (
            {"etiqueta": "Inicio", "disponible": True, "ruta": "trabajo", "icono": "inicio"},
            {"etiqueta": "Trabajo asignado", "disponible": True, "ruta": "trabajo_asignado", "icono": "trabajo"},
        ),
    },
    {
        "categoria": "Operaciones",
        "modulos": (
            {"etiqueta": "Producción", "disponible": True, "ruta": "produccion_trabajo", "icono": "produccion"},
        ),
    },
    {
        "categoria": "Administración",
        "modulos": (
            {"etiqueta": "Mi cuenta", "disponible": True, "ruta": "mi_cuenta", "icono": "cuenta"},
        ),
    },
)


def _modulos_planos(grupos):
    return tuple(modulo for grupo in grupos for modulo in grupo["modulos"])


MODULOS_GESTION = _modulos_planos(GRUPOS_GESTION)
MODULOS_TRABAJO = _modulos_planos(GRUPOS_TRABAJO)

PANELES = {
    "gestion": {
        "ruta": "gestion",
        "kicker": "Gestión",
        "titulo": "Área de administración",
        "introduccion": "Desde aquí administras el catálogo, los pedidos y el taller.",
        "grupos": GRUPOS_GESTION,
        "modulos": MODULOS_GESTION,
    },
    "trabajo": {
        "ruta": "trabajo",
        "kicker": "Trabajo",
        "titulo": "Área de trabajo",
        "introduccion": "Desde aquí revisas la producción disponible.",
        "grupos": GRUPOS_TRABAJO,
        "modulos": MODULOS_TRABAJO,
    },
}


def contexto_panel(clave):
    return PANELES[clave]


def seccion_activa(nombre):
    grupos = {
        "cotizaciones_gestion": ("cotizaciones_gestion", "cotizacion_gestion", "cotizacion_pdf_gestion"),
        "pedidos_gestion": ("pedidos_gestion", "pedido_gestion"),
        "inventario_gestion": ("inventario_gestion", "inventario_ficha", "inventario_nuevo", "inventario_editar", "inventario_entrada", "inventario_ajuste", "inventario_movimientos", "inventario_consumos", "inventario_recetas", "inventario_receta_nueva", "inventario_receta_editar"),
        "produccion_gestion": ("produccion_gestion", "produccion_gestion_detalle"),
        "produccion_trabajo": ("produccion_trabajo", "produccion_trabajo_detalle"),
        "clientes_gestion": ("clientes_gestion", "cliente_detalle"),
        "finanzas_gestion": (
            "finanzas_gestion",
            "finanzas_ingresos",
            "finanzas_egresos",
            "finanzas_nuevo",
            "finanzas_editar",
            "finanzas_eliminar",
        ),
        "catalogo_interno": ("catalogo_interno", "catalogo_nuevo", "catalogo_editar", "catalogo_estado", "catalogo_variantes", "catalogo_galeria", "catalogo_recetas"),
    }
    for seccion, rutas in grupos.items():
        if nombre in rutas:
            return seccion
    return nombre
