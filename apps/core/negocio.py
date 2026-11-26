"""Datos públicos confirmados de Suspiro Sureño.

No incluye dirección, horarios, medios de pago ni información tributaria.
"""

import os
from urllib.parse import quote

NOMBRE = "Suspiro Sureño"
DESCRIPCION = "Repostería artesanal hecha con dedicación."


def _dato(nombre, defecto=""):
    valor = os.environ.get(nombre)
    if valor is None or not str(valor).strip():
        return defecto
    return str(valor).strip()


WHATSAPP_VISIBLE = _dato("NEGOCIO_WHATSAPP_VISIBLE", "+56 9 7757 8486")
WHATSAPP_NUMERO = _dato("NEGOCIO_WHATSAPP_NUMERO", "56977578486")
TELEFONO = _dato("NEGOCIO_TELEFONO", "+56977578486")
CORREO = _dato("NEGOCIO_CORREO", "")
INSTAGRAM = _dato("NEGOCIO_INSTAGRAM", "https://www.instagram.com/suspiro_sureno/")
FACEBOOK = _dato(
    "NEGOCIO_FACEBOOK",
    "https://www.facebook.com/profile.php?id=61561896855649",
)


def mensaje_whatsapp(codigo=None, lineas=None):
    """Texto para que la persona lo envíe ella misma desde WhatsApp."""
    if codigo:
        texto = f"Hola, Suspiro Sureño. Quisiera consultar por mi cotización {codigo}."
    else:
        texto = "Hola, Suspiro Sureño. Quisiera consultar por una cotización."
    for linea in list(lineas or [])[:6]:
        if isinstance(linea, dict):
            nombre = linea.get("nombre") or linea.get("nombre_producto") or ""
            cantidad = linea.get("cantidad") or ""
        else:
            nombre = getattr(linea, "nombre_producto", "") or getattr(linea, "nombre", "")
            cantidad = getattr(linea, "cantidad", "")
        nombre = str(nombre).strip()
        if nombre and cantidad:
            texto += f"\n- {nombre} x {cantidad}"
    return texto


def url_whatsapp(codigo=None, lineas=None):
    if not WHATSAPP_NUMERO:
        return ""
    return f"https://wa.me/{WHATSAPP_NUMERO}?text={quote(mensaje_whatsapp(codigo, lineas))}"


def datos_publicos():
    return {
        "nombre": NOMBRE,
        "descripcion": DESCRIPCION,
        "whatsapp_visible": WHATSAPP_VISIBLE,
        "whatsapp": f"https://wa.me/{WHATSAPP_NUMERO}" if WHATSAPP_NUMERO else "",
        "whatsapp_consulta": url_whatsapp(),
        "telefono": TELEFONO,
        "telefono_url": f"tel:{TELEFONO}" if TELEFONO else "",
        "correo": CORREO,
        "correo_url": f"mailto:{CORREO}" if CORREO else "",
        "instagram": INSTAGRAM,
        "facebook": FACEBOOK,
    }
