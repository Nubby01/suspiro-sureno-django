"""Oculta marcadores internos de escenario en la interfaz operativa."""
from django import template

register = template.Library()


def texto_operativo(valor):
    """Devuelve texto visible sin prefijos internos de escenario."""
    if valor is None:
        return ""
    texto = str(valor).strip()
    if not texto:
        return ""

    lower = texto.lower()
    if lower.startswith("ejemplo de prueba"):
        return ""

    if texto.startswith("Presentación ·"):
        resto = texto.replace("Presentación ·", "", 1).strip()
        traducciones = {
            "ajuste de stock (agotado)": "Ajuste de inventario por agotamiento",
            "ajuste de stock (critico)": "Ajuste de inventario por stock crítico",
            "ajuste de stock (bajo)": "Ajuste de inventario por stock bajo",
            "ajuste de stock (normal)": "Ajuste de inventario operativo",
            "lote próximo a vencer": "Ingreso de lote con fecha próxima de uso",
        }
        return traducciones.get(resto.lower(), resto)

    if texto.startswith("DEMO ·"):
        # Formato: DEMO · Presentación · clave [| nota]
        partes = [p.strip() for p in texto.split("·")]
        if len(partes) >= 3:
            resto = " · ".join(partes[2:]).strip()
        else:
            resto = ""
        if "|" in resto:
            clave, nota = resto.split("|", 1)
            clave, nota = clave.strip(), nota.strip()
        else:
            clave, nota = resto, ""
        if clave.lower().startswith("presentacion-") or clave.lower() in {"caducidad", ""}:
            return nota
        return nota or resto

    if lower.startswith(("demo ", "mock ", "test ", "prototipo")):
        return ""

    return texto


@register.filter(name="sin_marcador")
def sin_marcador(valor):
    return texto_operativo(valor)


@register.filter(name="tiene_texto_operativo")
def tiene_texto_operativo(valor):
    return bool(texto_operativo(valor))
