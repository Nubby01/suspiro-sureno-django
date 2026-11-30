"""Marca y filtra registros de presentación sin alterar ni borrar datos.

Los marcadores internos (prefijos en observaciones/nombres) no se muestran
como etiquetas repetidas en la interfaz comercial. La administradora elige
el escenario con un selector global (sesión), sin otra URL ni otra base.
"""
from django.db.models import Q

from apps.cuentas.models import Usuario

CUENTAS_DEMO = ("demo-administradora", "demo-ayudante", "demo-clienta")
SESION_ESCENARIO = "escenario_panel"
ESCENARIO_COMERCIAL = "comercial"
ESCENARIO_HISTORICO = "historico"
ESCENARIOS = (ESCENARIO_COMERCIAL, ESCENARIO_HISTORICO)


def criterio_demo(campo):
    """Coincide con marcadores inequívocos de presentación."""
    return (
        Q(**{f"{campo}__istartswith": "DEMO · "})
        | Q(**{f"{campo}__istartswith": "Ejemplo de prueba"})
    )


def es_administradora(usuario):
    return bool(
        usuario
        and getattr(usuario, "is_authenticated", False)
        and (usuario.is_superuser or getattr(usuario, "rol", None) == Usuario.Rol.ADMINISTRADORA)
    )


def escenario_actual(request):
    """Escenario activo: comercial (defecto) o historico (ilustrativo)."""
    if not request or not es_administradora(getattr(request, "user", None)):
        return ESCENARIO_COMERCIAL
    get_valor = (request.GET.get("escenario") or request.GET.get("origen") or "").strip().lower()
    # Compatibilidad: origen=presentacion|demo activa vista histórica en listados.
    if get_valor in {"historico", "presentacion", "demo", "completo"}:
        return ESCENARIO_HISTORICO
    if get_valor in {"comercial", "reales"}:
        return ESCENARIO_COMERCIAL
    if str(request.GET.get("incluir_demo") or "").lower() in {"1", "on", "true", "si", "sí"}:
        return ESCENARIO_HISTORICO
    sesion = getattr(request, "session", None)
    if sesion is not None:
        valor = (sesion.get(SESION_ESCENARIO) or ESCENARIO_COMERCIAL).strip().lower()
        if valor in ESCENARIOS:
            return valor
    return ESCENARIO_COMERCIAL


def guardar_escenario(request, valor):
    valor = (valor or ESCENARIO_COMERCIAL).strip().lower()
    if valor not in ESCENARIOS:
        valor = ESCENARIO_COMERCIAL
    if getattr(request, "session", None) is not None and es_administradora(request.user):
        request.session[SESION_ESCENARIO] = valor
    return valor


def incluye_presentacion(request):
    return escenario_actual(request) == ESCENARIO_HISTORICO


def origen_finanzas_desde_request(request, defecto=None):
    """Origen coherente con el selector global (Finanzas / Inicio)."""
    get_origen = (request.GET.get("origen") or "").strip().lower() if request else ""
    if get_origen in {"reales", "presentacion", "demo"}:
        return get_origen
    if incluye_presentacion(request):
        return "presentacion"
    return defecto or "reales"


def filtro_demo(consulta, request, campo="nombre"):
    """Oculta presentación en escenario comercial; la incluye en histórico."""
    if incluye_presentacion(request):
        return consulta
    if campo == "username":
        return consulta.exclude(username__in=CUENTAS_DEMO)
    return consulta.exclude(criterio_demo(campo))
