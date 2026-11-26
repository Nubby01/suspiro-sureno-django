"""Listado interno de productos. Esta consulta no crea ni modifica filas."""

from django.db.models import Prefetch

from apps.catalogo.consultas import formato_clp
from apps.catalogo.imagenes import fotografia_publica
from apps.catalogo.models import Categoria, Producto, VarianteProducto


def listado_interno(*, busqueda="", categoria="", estado="", vista="", request=None):
    texto = " ".join((busqueda or "").split())[:120]
    slug = (categoria or "").strip()[:80]
    estado = (estado or "").strip().lower()
    if estado not in ("activo", "inactivo"):
        estado = ""
    vista = (vista or "").strip().lower()
    if vista not in ("lista", "cuadricula"):
        vista = "lista"
    consulta = (
        Producto.objects.select_related("categoria")
        .prefetch_related(
            Prefetch(
                "variantes",
                queryset=VarianteProducto.objects.order_by("orden", "id"),
            )
        )
        .order_by("categoria__orden", "categoria__nombre", "nombre", "id")
    )
    if request is not None:
        from .demostracion import filtro_demo
        consulta = filtro_demo(consulta, request)
    resumen = {
        "total": consulta.count(),
        "activos": consulta.filter(activo=True).count(),
        "inactivos": consulta.filter(activo=False).count(),
    }
    if texto:
        consulta = consulta.filter(nombre__icontains=texto)
    if slug:
        consulta = consulta.filter(categoria__slug=slug)
    if estado == "activo":
        consulta = consulta.filter(activo=True)
    elif estado == "inactivo":
        consulta = consulta.filter(activo=False)
    filas = [_fila(producto) for producto in consulta]
    return {
        "filas": filas,
        "total": len(filas),
        "busqueda": texto,
        "categoria_activa": slug,
        "estado_activo": estado,
        "vista": vista,
        "resumen_catalogo": resumen,
        "categorias": list(Categoria.objects.order_by("orden", "nombre", "id")),
        "hay_filtro": bool(texto or slug or estado),
    }


def _fila(producto):
    predeterminada = next(
        (variante for variante in producto.variantes.all() if variante.es_predeterminada),
        None,
    )
    if predeterminada is None:
        precio_texto = "Sin variante predeterminada"
        precio_pendiente = False
    elif predeterminada.precio is None:
        precio_texto = "Consultar precio"
        precio_pendiente = True
    else:
        precio_texto = formato_clp(predeterminada.precio)
        precio_pendiente = False
    foto = fotografia_publica(producto.referencia_imagen, producto.nombre)
    return {
        "id": producto.pk,
        "nombre": producto.nombre,
        "slug": producto.slug,
        "categoria": producto.categoria.nombre,
        "activo": producto.activo,
        "estado": "Activo" if producto.activo else "Inactivo",
        "precio_texto": precio_texto,
        "precio_pendiente": precio_pendiente,
        "imagen": foto["imagen"],
        "imagen_alt": foto["imagen_alt"],
        "imagen_ancho": foto["imagen_ancho"],
        "imagen_alto": foto["imagen_alto"],
    }
