"""Piezas de navegación y botones públicos de la portada."""

from django.urls import NoReverseMatch, reverse

# Nombres previstos para cuando esas páginas existan de verdad.
CANDIDATOS_NAV = (
    ("inicio", "Inicio"),
    ("catalogo", "Catálogo"),
    ("cotizaciones", "Cotizaciones"),
)


def enlaces_disponibles():
    enlaces = []
    for nombre, etiqueta in CANDIDATOS_NAV:
        try:
            url = reverse(nombre)
        except NoReverseMatch:
            continue
        enlaces.append({"nombre": nombre, "etiqueta": etiqueta, "url": url})
    return enlaces


def boton_si_existe(nombre, etiqueta):
    try:
        url = reverse(nombre)
    except NoReverseMatch:
        return {"etiqueta": etiqueta, "url": "", "activo": False}
    return {"etiqueta": etiqueta, "url": url, "activo": True}
