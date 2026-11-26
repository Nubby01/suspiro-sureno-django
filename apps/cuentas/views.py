import posixpath
from urllib.parse import unquote, urlparse

from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import FormView, TemplateView

from .forms import CambiarClaveForm, DatosPersonalesForm, IngresoForm, RegistroForm
from .models import Usuario
from .servicios import destino_por_rol


class RegistroView(FormView):
    template_name = "cuentas/registro.html"
    form_class = RegistroForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(destino_por_rol(request.user))
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            usuario = form.save()
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.form_invalid(form)
        login(self.request, usuario, backend="apps.cuentas.autenticacion.CorreoOUsuarioBackend")
        messages.success(self.request, "Tu cuenta quedó creada y la sesión está iniciada.")
        return redirect("mi_cuenta")


def destino_interno_permitido(url):
    """Acepta destinos del sitio y rechaza Django Admin."""
    ruta = unquote(urlparse(url).path or "")
    if not ruta.startswith("/"):
        ruta = "/" + ruta
    normalizada = posixpath.normpath(ruta)
    if not normalizada.startswith("/"):
        normalizada = "/" + normalizada
    return normalizada != "/admin" and not normalizada.startswith("/admin/")


class IngresoView(LoginView):
    template_name = "cuentas/ingresar.html"
    authentication_form = IngresoForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        messages.success(self.request, "Iniciaste sesión correctamente.")
        return respuesta

    def form_invalid(self, form):
        messages.error(self.request, "No pudimos iniciar sesión. Revisa tus datos.")
        return super().form_invalid(form)

    def get_default_redirect_url(self):
        return destino_por_rol(self.request.user)

    def get_redirect_url(self):
        destino = super().get_redirect_url()
        if destino and not destino_interno_permitido(destino):
            return ""
        return destino


class SalirView(LogoutView):
    next_page = reverse_lazy("inicio")

    def post(self, request, *args, **kwargs):
        respuesta = super().post(request, *args, **kwargs)
        messages.success(request, "Cerraste sesión correctamente.")
        return respuesta


class CambiarClaveView(LoginRequiredMixin, PasswordChangeView):
    form_class = CambiarClaveForm
    template_name = "cuentas/cambiar_clave.html"
    success_url = reverse_lazy("mi_cuenta")

    def form_valid(self, form):
        messages.success(self.request, "Tu contraseña quedó actualizada.")
        return super().form_valid(form)


def _iniciales_cuenta(usuario):
    nombre = (usuario.first_name or "").strip()
    apellido = (usuario.last_name or "").strip()
    if nombre and apellido:
        return f"{nombre[0]}{apellido[0]}".upper()
    completo = (usuario.get_full_name() or usuario.email or usuario.username or "?").strip()
    partes = [p for p in completo.replace("@", " ").split() if p]
    if len(partes) >= 2:
        return f"{partes[0][0]}{partes[1][0]}".upper()
    return (completo[:2] or "?").upper()


def _apellidos_cuenta(usuario):
    partes = (usuario.last_name or "").split(None, 1)
    return {
        "paterno": partes[0] if partes else "",
        "materno": partes[1] if len(partes) > 1 else "",
    }


class MiCuentaView(LoginRequiredMixin, TemplateView):
    template_name = "cuentas/mi_cuenta.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        usuario = self.request.user
        form_datos = kwargs.get("form_datos") or DatosPersonalesForm(usuario)
        form_clave = kwargs.get("form_clave") or CambiarClaveForm(usuario)
        seccion_raw = self.request.GET.get("seccion")
        if kwargs.get("seccion"):
            seccion_raw = kwargs["seccion"]
        seccion = (seccion_raw or "datos").strip().lower()
        if seccion not in ("datos", "seguridad"):
            seccion = "datos"
        if kwargs.get("form_clave") is not None and form_clave.is_bound:
            seccion = "seguridad"
            seccion_raw = "seguridad"
        if kwargs.get("form_datos") is not None and form_datos.is_bound:
            seccion = "datos"
            seccion_raw = "datos"
        editar = (
            self.request.GET.get("editar") == "1"
            or (form_datos.is_bound and bool(form_datos.errors))
        )
        mostrar_detalle = seccion_raw is not None or editar or (
            form_clave.is_bound and bool(form_clave.errors)
        )
        es_admin = usuario.is_superuser or usuario.rol == Usuario.Rol.ADMINISTRADORA
        es_ayudante = usuario.rol == Usuario.Rol.AYUDANTE and not usuario.is_superuser
        es_cliente = usuario.rol == Usuario.Rol.CLIENTE and not usuario.is_superuser
        apellidos = _apellidos_cuenta(usuario)
        contexto.update({
            "cuenta": usuario,
            "form_datos": form_datos,
            "form_clave": form_clave,
            "seccion": seccion,
            "editar_datos": editar,
            "mostrar_detalle": mostrar_detalle,
            "iniciales": _iniciales_cuenta(usuario),
            "es_admin": es_admin,
            "es_ayudante": es_ayudante,
            "es_cliente": es_cliente,
            "apellido_paterno": apellidos["paterno"],
            "apellido_materno": apellidos["materno"],
            "rol_etiqueta": (
                "Administradora"
                if es_admin
                else "Ayudante"
                if es_ayudante
                else usuario.get_rol_display()
            ),
            "rol_detalle": (
                "Gestión administrativa y comercial del negocio, según tus permisos."
                if es_admin
                else "Actividades operativas y de producción autorizadas."
                if es_ayudante
                else "Cuenta de clienta para cotizar y seguir pedidos."
            ),
        })
        return contexto

    def post(self, request):
        usuario = request.user
        if request.POST.get("accion") == "clave":
            form_clave = CambiarClaveForm(usuario, request.POST)
            if form_clave.is_valid():
                form_clave.save()
                update_session_auth_hash(request, form_clave.user)
                messages.success(request, "Tu contraseña quedó actualizada.")
                return redirect("mi_cuenta")
            return self.render_to_response(self.get_context_data(form_clave=form_clave, seccion="seguridad"))
        form_datos = DatosPersonalesForm(usuario, request.POST)
        if form_datos.is_valid():
            form_datos.save()
            messages.success(request, "Tus datos quedaron actualizados.")
            return redirect("mi_cuenta")
        return self.render_to_response(self.get_context_data(form_datos=form_datos, seccion="datos"))


def error_403(request, exception):
    return render(request, "cuentas/403.html", status=403)
