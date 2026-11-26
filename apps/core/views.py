from django.views.generic import TemplateView

from .presentacion import boton_si_existe


class InicioView(TemplateView):
    template_name = "core/inicio.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        from apps.catalogo.consultas import catalogo_publico
        grupos = catalogo_publico()["grupos"]
        contexto["categorias"] = [
            {
                "clave": grupo["slug"],
                "titulo": grupo["nombre"],
                "descripcion": grupo["descripcion"],
                "destino": grupo["id"],
                "imagen": next(
                    (producto["imagen"] for producto in grupo["productos"] if producto.get("imagen")),
                    "",
                ),
            }
            for grupo in grupos
        ]
        contexto["boton_catalogo"] = boton_si_existe("catalogo", "Explorar catálogo")
        contexto["boton_cotizar"] = boton_si_existe("cotizaciones", "Cotizar mi pedido")
        return contexto
