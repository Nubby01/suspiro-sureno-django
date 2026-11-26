"""Compatibilidad interna: ya no se filtra ni se etiqueta demostración en la interfaz."""
from django.db.models import Q


def criterio_demo(campo):
    """Conservado por compatibilidad. No marca registros operativos."""
    return Q(pk__in=[])


def filtro_demo(consulta, request, campo="nombre"):
    """Devuelve la consulta completa; la UI ya no oculta ni etiqueta demostración."""
    return consulta
