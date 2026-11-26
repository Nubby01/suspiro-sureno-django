"""Recetas e insumos estándar locales de operación.

Cantidades de trabajo local para dejar el catálogo operable.
No sustituyen una validación formal del taller.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from apps.catalogo.models import Producto
from apps.catalogo.rollitos import SLUG as SLUG_ROLLITOS
from apps.inventario.models import Insumo
from apps.inventario.servicios import agregar_ingrediente, guardar_insumo

# nombre -> (unidad, stock_minimo, stock_critico)
INSUMOS_ESTANDAR = {
    "Harina": (Insumo.Unidad.GRAMO, "500", "200"),
    "Azúcar": (Insumo.Unidad.GRAMO, "300", "100"),
    "Huevos": (Insumo.Unidad.UNIDAD, "12", "6"),
    "Mantequilla": (Insumo.Unidad.GRAMO, "200", "80"),
    "Leche": (Insumo.Unidad.MILILITRO, "500", "200"),
    "Chocolate": (Insumo.Unidad.GRAMO, "200", "80"),
    "Manjar": (Insumo.Unidad.GRAMO, "200", "80"),
    "Crema": (Insumo.Unidad.MILILITRO, "300", "100"),
    "Limón": (Insumo.Unidad.UNIDAD, "10", "4"),
    "Levadura": (Insumo.Unidad.GRAMO, "50", "20"),
}

# slug -> {variante|None, rendimiento, ingredientes: ((insumo, cantidad), ...)}
# variante=None = receta general del producto (cubre variantes sin receta propia).
RECETAS_ESTANDAR = {
    "pie-de-limon": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "120"),
            ("Mantequilla", "60"),
            ("Huevos", "2"),
            ("Limón", "2"),
            ("Azúcar", "80"),
            ("Crema", "100"),
        ),
    },
    "porcion-pie-de-limon": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "30"),
            ("Mantequilla", "15"),
            ("Huevos", "1"),
            ("Limón", "1"),
            ("Azúcar", "20"),
            ("Crema", "40"),
        ),
    },
    "porcion-pie-de-limon-frambuesa": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "30"),
            ("Mantequilla", "15"),
            ("Huevos", "1"),
            ("Limón", "1"),
            ("Azúcar", "20"),
            ("Crema", "40"),
        ),
    },
    "kuchen-de-frutos-rojos": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "250"),
            ("Azúcar", "150"),
            ("Mantequilla", "120"),
            ("Huevos", "3"),
            ("Crema", "80"),
        ),
    },
    "porcion-kuchen-de-frutos-rojos": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "40"),
            ("Azúcar", "25"),
            ("Mantequilla", "20"),
            ("Huevos", "1"),
            ("Crema", "20"),
        ),
    },
    "cheesecake-de-triton": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Crema", "400"),
            ("Azúcar", "120"),
            ("Huevos", "3"),
            ("Mantequilla", "80"),
            ("Chocolate", "100"),
            ("Leche", "100"),
        ),
    },
    "porcion-cheesecake-triton": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Crema", "60"),
            ("Azúcar", "20"),
            ("Huevos", "1"),
            ("Chocolate", "20"),
            ("Leche", "20"),
        ),
    },
    "porcion-cheesecake-oreo": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Crema", "60"),
            ("Azúcar", "20"),
            ("Huevos", "1"),
            ("Chocolate", "25"),
            ("Leche", "20"),
        ),
    },
    "alfajor-manjar": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "40"),
            ("Azúcar", "15"),
            ("Mantequilla", "20"),
            ("Huevos", "1"),
            ("Manjar", "30"),
        ),
    },
    "alfajor-cheesecake": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "35"),
            ("Azúcar", "15"),
            ("Mantequilla", "20"),
            ("Huevos", "1"),
            ("Crema", "25"),
        ),
    },
    "alfajor-manjar-brownie": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "35"),
            ("Azúcar", "20"),
            ("Mantequilla", "25"),
            ("Huevos", "1"),
            ("Chocolate", "30"),
            ("Manjar", "25"),
        ),
    },
    "alfajor-brownie-con-relleno": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "35"),
            ("Azúcar", "20"),
            ("Mantequilla", "25"),
            ("Huevos", "1"),
            ("Chocolate", "35"),
            ("Manjar", "30"),
        ),
    },
    "porcion-torta-de-galleta": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "30"),
            ("Azúcar", "20"),
            ("Mantequilla", "15"),
            ("Huevos", "1"),
            ("Leche", "30"),
            ("Manjar", "20"),
        ),
    },
    "porcion-torta-de-yogurt": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "30"),
            ("Azúcar", "20"),
            ("Mantequilla", "15"),
            ("Huevos", "1"),
            ("Leche", "40"),
            ("Crema", "20"),
        ),
    },
    "torta-de-galleta": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "400"),
            ("Azúcar", "220"),
            ("Mantequilla", "180"),
            ("Huevos", "4"),
            ("Leche", "150"),
            ("Manjar", "200"),
        ),
    },
    "torta-de-bizcocho": {
        "variante": None,
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "450"),
            ("Azúcar", "250"),
            ("Mantequilla", "200"),
            ("Huevos", "5"),
            ("Leche", "180"),
            ("Crema", "120"),
        ),
    },
    "berlines": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "260"),
            ("Azúcar", "70"),
            ("Mantequilla", "60"),
            ("Huevos", "2"),
            ("Leche", "100"),
            ("Levadura", "8"),
        ),
    },
    "rollo-de-canela": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "90"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "80"),
            ("Levadura", "8"),
        ),
    },
    "rollo-de-manjar": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "80"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "80"),
            ("Manjar", "120"),
            ("Levadura", "8"),
        ),
    },
    "rollo-de-limon": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "90"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "80"),
            ("Limón", "2"),
            ("Levadura", "8"),
        ),
    },
    "rollo-oreo": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "80"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "80"),
            ("Chocolate", "100"),
            ("Levadura", "8"),
        ),
    },
    "rollo-de-canela-y-manzana": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "95"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "80"),
            ("Levadura", "8"),
        ),
    },
    "rollo-de-frambuesa": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "90"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "80"),
            ("Crema", "60"),
            ("Levadura", "8"),
        ),
    },
    "rollo-tiramisu": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "280"),
            ("Azúcar", "85"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "70"),
            ("Crema", "80"),
            ("Chocolate", "40"),
            ("Levadura", "8"),
        ),
    },
    "rollo-de-ajo": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "300"),
            ("Mantequilla", "80"),
            ("Huevos", "2"),
            ("Leche", "100"),
            ("Levadura", "8"),
        ),
    },
    "rollo-pizza": {
        "variante": "Caja de 4",
        "rendimiento": "1",
        "ingredientes": (
            ("Harina", "300"),
            ("Mantequilla", "70"),
            ("Huevos", "2"),
            ("Leche", "100"),
            ("Levadura", "8"),
        ),
    },
}


def asegurar_insumos_estandar():
    """Crea insumos faltantes. No cambia unidad ni existencia de los ya existentes."""
    creados = []
    reutilizados = []
    for nombre, (unidad, minimo, critico) in INSUMOS_ESTANDAR.items():
        existente = Insumo.objects.filter(nombre__iexact=nombre).first()
        if existente is not None:
            if not existente.activo:
                existente.activo = True
                existente.save(update_fields=["activo", "actualizado"])
            reutilizados.append(existente.nombre)
            continue
        insumo = Insumo(nombre=nombre, unidad=unidad, existencia=Decimal("0"))
        guardar_insumo(
            insumo=insumo,
            nombre=nombre,
            unidad=unidad,
            stock_minimo=minimo,
            stock_critico=critico,
            activo=True,
        )
        creados.append(nombre)
    return {"creados": creados, "reutilizados": reutilizados}


def _variante_objetivo(producto, nombre_variante):
    if not nombre_variante:
        return None
    return producto.variantes.filter(nombre=nombre_variante, activa=True).first()


@transaction.atomic
def aplicar_recetas_estandar(*, solo_faltantes=True):
    """Aplica recetas estándar. Por defecto solo completa productos incompletos."""
    from apps.inventario.consultas_recetas import recetas_del_producto

    resumen_insumos = asegurar_insumos_estandar()
    insumos = {i.nombre: i for i in Insumo.objects.filter(activo=True)}
    aplicadas = []
    omitidas = []
    saltadas = []

    for slug, definicion in RECETAS_ESTANDAR.items():
        producto = Producto.objects.filter(slug=slug).first()
        if producto is None:
            omitidas.append({"slug": slug, "motivo": "producto inexistente"})
            continue
        if producto.slug == SLUG_ROLLITOS:
            saltadas.append({"slug": slug, "motivo": "caja compuesta pendiente"})
            continue

        if solo_faltantes:
            estado = recetas_del_producto(producto)
            if estado.get("receta_compuesta_pendiente"):
                saltadas.append({"slug": slug, "motivo": "receta compuesta pendiente"})
                continue
            if estado.get("variantes_receta") and all(
                fila.get("configurada") for fila in estado["variantes_receta"]
            ):
                saltadas.append({"slug": slug, "motivo": "ya configurada"})
                continue

        variante = _variante_objetivo(producto, definicion.get("variante"))
        if definicion.get("variante") and variante is None:
            # Si no existe la variante pedida, deja receta general del producto.
            variante = None

        for nombre_insumo, cantidad in definicion["ingredientes"]:
            insumo = insumos.get(nombre_insumo)
            if insumo is None:
                omitidas.append({"slug": slug, "motivo": f"falta insumo {nombre_insumo}"})
                break
            agregar_ingrediente(
                producto=producto,
                variante=variante,
                insumo=insumo,
                cantidad=cantidad,
                rendimiento=definicion["rendimiento"],
                unidad=insumo.unidad,
            )
        else:
            aplicadas.append(
                {
                    "slug": slug,
                    "variante": variante.nombre if variante else "general",
                    "ingredientes": len(definicion["ingredientes"]),
                }
            )

    return {
        "insumos": resumen_insumos,
        "aplicadas": aplicadas,
        "omitidas": omitidas,
        "saltadas": saltadas,
    }
