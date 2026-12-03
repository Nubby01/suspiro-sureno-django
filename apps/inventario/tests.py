from decimal import Decimal
from unittest.mock import patch

from django.contrib import admin
from django.db import OperationalError
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse

from apps.catalogo.models import Categoria, Producto, VarianteProducto
from apps.catalogo.servicios import crear_producto_con_variante_inicial
from apps.cotizaciones.models import Cotizacion
from apps.cuentas.models import Usuario
from apps.inventario.admin import InsumoAdmin
from apps.inventario.models import ConsumoPedido, Insumo, MovimientoInventario
from apps.inventario.servicios import (
    agregar_ingrediente,
    diagnosticar_lineas_preparacion,
    guardar_insumo,
    registrar_movimiento,
    revisar_disponibilidad_preparacion,
)
from apps.pedidos.models import LineaPedido, Pedido
from apps.pedidos.servicios import cambiar_estado

CLAVE = "una-clave-segura-19"


class InventarioProduccionTests(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Tortas", slug="tortas", orden=1)
        self.producto = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Torta de bizcocho",
            slug="torta-de-bizcocho",
            precio=None,
        )
        self.variante = self.producto.variantes.get()
        self.administradora = Usuario.objects.create_user(
            "administra",
            "administra@example.com",
            CLAVE,
            rol=Usuario.Rol.ADMINISTRADORA,
        )
        self.ayudante = Usuario.objects.create_user(
            "ayuda",
            "ayuda@example.com",
            CLAVE,
            rol=Usuario.Rol.AYUDANTE,
        )
        self.clienta = Usuario.objects.create_user(
            "ana",
            "ana@example.com",
            CLAVE,
            rol=Usuario.Rol.CLIENTE,
        )
        self.duena = Usuario.objects.create_superuser("duena", "duena@example.com", CLAVE)

    def _insumo(self, nombre="Harina", minimo="0"):
        return guardar_insumo(
            insumo=Insumo(),
            nombre=nombre,
            unidad=Insumo.Unidad.GRAMO,
            stock_minimo=Decimal(minimo),
            activo=True,
        )

    def _entrada(self, insumo, cantidad="100", clave="entrada-1"):
        return registrar_movimiento(
            insumo=insumo,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=Decimal(cantidad),
            motivo="Abastecimiento de prueba.",
            usuario=self.administradora,
            clave=clave,
        )

    def _receta(self, cantidad="10", rendimiento="1"):
        return agregar_ingrediente(
            producto=self.producto,
            variante=None,
            insumo=self.insumo if hasattr(self, "insumo") else Insumo.objects.get(),
            cantidad=Decimal(cantidad),
            rendimiento=Decimal(rendimiento),
            unidad=Insumo.Unidad.GRAMO,
        )

    def _pedido(self, cantidad=2, detalle="", producto=None):
        producto = producto or self.producto
        variante = producto.variantes.get()
        cotizacion = Cotizacion.objects.create(
            nombre="Ana Prueba",
            correo="ana@example.com",
            telefono="+56911112222",
            estado=Cotizacion.Estado.CONVERTIDA,
        )
        pedido = Pedido.objects.create(
            cotizacion=cotizacion,
            nombre=cotizacion.nombre,
            correo=cotizacion.correo,
            telefono=cotizacion.telefono,
            total=Decimal("1000"),
        )
        LineaPedido.objects.create(
            pedido=pedido,
            variante=variante,
            nombre_producto=producto.nombre,
            detalle=detalle,
            cantidad=cantidad,
            precio_acordado=Decimal("1000"),
        )
        return pedido

    def test_crea_edita_entrada_ajuste_y_alerta(self):
        self.client.force_login(self.administradora)
        alta = self.client.post(
            reverse("inventario_nuevo"),
            {"nombre": " Azúcar ", "unidad": "g", "stock_minimo": "1,5", "activo": "on", "existencia": "999"},
        )
        self.assertRedirects(alta, reverse("inventario_gestion"))
        insumo = Insumo.objects.get()
        self.assertEqual(insumo.nombre, "Azúcar")
        self.assertEqual(insumo.existencia, Decimal("0"))
        self.assertEqual(insumo.stock_minimo, Decimal("1.5"))
        self.assertTrue(insumo.bajo_minimo)
        lista = self.client.get(reverse("inventario_gestion"), {"aviso": "bajo"})
        self.assertContains(lista, "Bajo el mínimo")
        self.assertContains(lista, "Insumos bajo el mínimo: 1")
        self.client.get(reverse("inventario_entrada"))
        clave = self.client.session["clave_entrada"]
        entrada = self.client.post(
            reverse("inventario_entrada"),
            {"insumo": insumo.pk, "cantidad": "20", "motivo": "Compra simple.", "clave": clave},
        )
        self.assertRedirects(entrada, reverse("inventario_movimientos"))
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("20"))
        repetida, creada = registrar_movimiento(
            insumo=insumo,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=Decimal("20"),
            motivo="Otra vez.",
            usuario=self.administradora,
            clave=clave,
        )
        self.assertFalse(creada)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("20"))
        self.assertEqual(MovimientoInventario.objects.count(), 1)
        edicion = self.client.post(
            reverse("inventario_editar", args=[insumo.pk]),
            {"nombre": "Azúcar flor", "unidad": "kg", "stock_minimo": "1", "activo": "on", "existencia": "1"},
        )
        # La unidad y la existencia no se editan desde este formulario; redirige al guardar el resto.
        self.assertEqual(edicion.status_code, 302)
        insumo.refresh_from_db()
        self.assertEqual(insumo.unidad, "g")
        self.assertEqual(insumo.existencia, Decimal("20"))
        self.client.post(
            reverse("inventario_editar", args=[insumo.pk]),
            {"nombre": "Azúcar flor", "unidad": "g", "stock_minimo": "5", "activo": "on"},
        )
        insumo.refresh_from_db()
        self.assertEqual(insumo.nombre, "Azúcar flor")
        self.assertEqual(insumo.existencia, Decimal("20"))
        self.client.get(reverse("inventario_ajuste"))
        ajuste = self.client.post(
            reverse("inventario_ajuste"),
            {
                "insumo": insumo.pk,
                "cantidad": "-30",
                "motivo": "Demasiado.",
                "clave": self.client.session["clave_ajuste"],
            },
        )
        self.assertEqual(ajuste.status_code, 200)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("20"))
        self.client.get(reverse("inventario_ajuste"))
        self.client.post(
            reverse("inventario_ajuste"),
            {
                "insumo": insumo.pk,
                "cantidad": "-5",
                "motivo": "Merma registrada.",
                "clave": self.client.session["clave_ajuste"],
            },
        )
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("15"))
        self.assertEqual(self.client.post(reverse("inventario_gestion")).status_code, 405)

    def test_receta_unidad_stock_consumo_unico_y_cancelacion(self):
        insumo = self._insumo(minimo="30")
        self._entrada(insumo, "50", "entrada-base")
        self.client.force_login(self.administradora)
        unidad = self.client.post(
            reverse("inventario_receta_nueva"),
            {
                "producto": self.producto.pk,
                "rendimiento": "1",
                "insumo": insumo.pk,
                "unidad": "kg",
                "cantidad": "10",
            },
        )
        self.assertEqual(unidad.status_code, 200)
        self.assertFalse(self.producto.recetas.exists())
        self.client.post(
            reverse("inventario_receta_nueva"),
            {
                "producto": self.producto.pk,
                "rendimiento": "1",
                "insumo": insumo.pk,
                "unidad": "g",
                "cantidad": "10",
            },
        )
        self.assertEqual(Producto.objects.count(), 1)
        self.assertIsNone(self.variante.precio)
        pedido = self._pedido(cantidad=2)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("50"))
        self.assertEqual(pedido.estado, Pedido.Estado.RECIBIDO)
        sin_receta = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Pie sin receta",
            slug="pie-sin-receta",
            precio=None,
        )
        pedido_sin = self._pedido(cantidad=1, producto=sin_receta)
        with self.assertRaisesMessage(ValidationError, "Falta la receta"):
            cambiar_estado(pedido=pedido_sin, estado="en_preparacion", usuario=self.administradora)
        pedido_sin.refresh_from_db()
        insumo.refresh_from_db()
        self.assertEqual(pedido_sin.estado, Pedido.Estado.RECIBIDO)
        self.assertEqual(insumo.existencia, Decimal("50"))
        self.assertEqual(MovimientoInventario.objects.filter(tipo="consumo").count(), 0)
        cambiar_estado(pedido=pedido, estado="en_preparacion", usuario=self.administradora)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("30"))
        self.assertEqual(ConsumoPedido.objects.filter(pedido=pedido).count(), 1)
        self.assertEqual(MovimientoInventario.objects.filter(pedido=pedido).count(), 1)
        with self.assertRaises(ValidationError):
            cambiar_estado(pedido=pedido, estado="en_preparacion", usuario=self.administradora)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("30"))
        cambiar_estado(pedido=pedido, estado="cancelado", usuario=self.administradora, nota="Se suspende.")
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("30"))
        registrar_movimiento(
            insumo=insumo,
            tipo=MovimientoInventario.Tipo.AJUSTE,
            cantidad=Decimal("20"),
            motivo="Devolución manual autorizada.",
            usuario=self.administradora,
            clave="ajuste-manual",
        )
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("50"))
        self.assertIsNone(VarianteProducto.objects.get(pk=self.variante.pk).precio)

    def test_sin_stock_sin_receta_y_caja_sin_receta_unica(self):
        insumo = self._insumo()
        self._entrada(insumo, "5", "poca")
        self.insumo = insumo
        self._receta(cantidad="10")
        pedido = self._pedido(cantidad=1)
        with self.assertRaises(ValidationError):
            cambiar_estado(pedido=pedido, estado="en_preparacion", usuario=self.administradora)
        pedido.refresh_from_db()
        insumo.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.RECIBIDO)
        self.assertEqual(insumo.existencia, Decimal("5"))
        self.assertFalse(ConsumoPedido.objects.exists())
        caja = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Rollitos de sabores",
            slug="rollitos-de-sabores",
            precio=None,
        )
        with self.assertRaises(ValidationError):
            agregar_ingrediente(
                producto=caja,
                variante=None,
                insumo=insumo,
                cantidad=Decimal("1"),
                rendimiento=Decimal("1"),
                unidad="g",
            )
        pedido_caja = self._pedido(cantidad=1, detalle="", producto=caja)
        with self.assertRaises(ValidationError):
            cambiar_estado(pedido=pedido_caja, estado="en_preparacion", usuario=self.ayudante)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("5"))
        self.assertEqual(pedido_caja.estado, Pedido.Estado.RECIBIDO)
        self.assertEqual(Producto.objects.filter(slug="rollitos-de-sabores").count(), 1)

    def _sabor(self, nombre, slug):
        return crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre=nombre,
            slug=slug,
            precio=None,
        )

    def test_rollitos_un_sabor_descuenta_cuatro(self):
        harina = self._insumo(nombre="Harina caja")
        self._entrada(harina, "100", "entrada-caja-1")
        canela = self._sabor("Rollo de canela", "rollo-de-canela")
        agregar_ingrediente(
            producto=canela,
            variante=None,
            insumo=harina,
            cantidad=Decimal("10"),
            rendimiento=Decimal("1"),
            unidad="g",
        )
        caja = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Rollitos de sabores",
            slug="rollitos-de-sabores",
            precio=None,
        )
        pedido = self._pedido(cantidad=1, detalle="Rollo de canela", producto=caja)
        diag = diagnosticar_lineas_preparacion(pedido=pedido)
        self.assertTrue(diag[0]["ok"])
        self.assertEqual(diag[0]["codigo"], "ok")
        cambiar_estado(pedido=pedido, estado="en_preparacion", usuario=self.administradora)
        harina.refresh_from_db()
        self.assertEqual(harina.existencia, Decimal("60"))
        self.assertEqual(ConsumoPedido.objects.filter(pedido=pedido).count(), 1)

    def test_rollitos_dos_sabores_descuenta_dos_y_dos(self):
        harina = self._insumo(nombre="Harina mix")
        azucar = self._insumo(nombre="Azúcar mix")
        self._entrada(harina, "100", "entrada-mix-h")
        self._entrada(azucar, "100", "entrada-mix-a")
        canela = self._sabor("Rollo de canela", "rollo-de-canela")
        oreo = self._sabor("Rollo Oreo", "rollo-oreo")
        agregar_ingrediente(
            producto=canela,
            variante=None,
            insumo=harina,
            cantidad=Decimal("10"),
            rendimiento=Decimal("1"),
            unidad="g",
        )
        agregar_ingrediente(
            producto=oreo,
            variante=None,
            insumo=azucar,
            cantidad=Decimal("5"),
            rendimiento=Decimal("1"),
            unidad="g",
        )
        caja = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Rollitos de sabores",
            slug="rollitos-de-sabores",
            precio=None,
        )
        pedido = self._pedido(
            cantidad=1,
            detalle="Rollo de canela y Rollo Oreo",
            producto=caja,
        )
        cambiar_estado(pedido=pedido, estado="en_preparacion", usuario=self.ayudante)
        harina.refresh_from_db()
        azucar.refresh_from_db()
        self.assertEqual(harina.existencia, Decimal("80"))
        self.assertEqual(azucar.existencia, Decimal("90"))
        self.assertEqual(ConsumoPedido.objects.filter(pedido=pedido).count(), 1)

    def test_rollitos_sin_receta_de_sabor_bloquea(self):
        canela = self._sabor("Rollo de canela", "rollo-de-canela")
        caja = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Rollitos de sabores",
            slug="rollitos-de-sabores",
            precio=None,
        )
        pedido = self._pedido(cantidad=1, detalle="Rollo de canela", producto=caja)
        with self.assertRaisesMessage(ValidationError, "Falta la receta"):
            cambiar_estado(pedido=pedido, estado="en_preparacion", usuario=self.administradora)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.RECIBIDO)
        self.assertFalse(ConsumoPedido.objects.exists())
        diag = diagnosticar_lineas_preparacion(pedido=pedido)
        self.assertFalse(diag[0]["ok"])
        self.assertEqual(diag[0]["codigo"], "sin_receta")
        self.assertEqual(canela.slug, "rollo-de-canela")

    def test_permisos_csrf_y_admin(self):
        self.client.force_login(self.ayudante)
        self.assertEqual(self.client.get(reverse("inventario_gestion")).status_code, 403)
        self.assertEqual(self.client.get(reverse("inventario_recetas")).status_code, 403)
        self.assertEqual(self.client.post(reverse("inventario_entrada"), {"cantidad": "1"}).status_code, 403)
        produccion = self.client.get(reverse("produccion_trabajo"))
        self.assertEqual(produccion.status_code, 200)
        self.assertNotContains(produccion, "Cotizaciones")
        self.assertNotContains(produccion, "Inventario")
        self.client.force_login(self.clienta)
        self.assertEqual(self.client.get(reverse("produccion_gestion")).status_code, 403)
        self.assertEqual(self.client.get(reverse("produccion_trabajo")).status_code, 403)
        self.client.logout()
        anonimo = self.client.get(reverse("inventario_gestion"))
        self.assertEqual(anonimo.status_code, 302)
        self.assertIn("/cuenta/ingresar/", anonimo["Location"])
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.administradora)
        rechazo = protegido.post(
            reverse("inventario_nuevo"),
            {"nombre": "Intruso", "unidad": "g", "stock_minimo": "0", "activo": "on"},
        )
        self.assertEqual(rechazo.status_code, 403)
        self.assertFalse(Insumo.objects.filter(nombre="Intruso").exists())
        self.client.force_login(self.duena)
        self.assertEqual(self.client.get("/admin/inventario/insumo/add/").status_code, 200)
        self.client.post(
            "/admin/inventario/insumo/add/",
            {"nombre": "Cacao", "unidad": "g", "stock_minimo": "0", "activo": "on"},
        )
        cacao = Insumo.objects.get(nombre="Cacao")
        self.assertEqual(cacao.existencia, Decimal("0"))
        ajuste = self.client.post(
            "/admin/inventario/movimientoinventario/add/",
            {
                "insumo": cacao.pk,
                "tipo": "ajuste",
                "cantidad": "-5",
                "motivo": "No debería quedar negativo.",
                "clave_solicitud": "admin-negativo",
            },
        )
        self.assertEqual(ajuste.status_code, 200)
        cacao.refresh_from_db()
        self.assertEqual(cacao.existencia, Decimal("0"))
        self._entrada(cacao, "4", "entrada-cacao")
        self.assertFalse(InsumoAdmin(Insumo, admin.site).has_delete_permission(None, cacao))
        with self.assertRaises(ProtectedError):
            cacao.delete()
        self.client.force_login(self.clienta)
        self.assertEqual(self.client.get("/admin/inventario/insumo/add/").status_code, 403)

    def test_ayudante_registra_avance_y_no_cambia_precios(self):
        insumo = self._insumo()
        self._entrada(insumo, "100", "entrada-ayuda")
        self.insumo = insumo
        self._receta()
        pedido = self._pedido(cantidad=1)
        pedido.responsable = self.ayudante
        pedido.save(update_fields=["responsable"])
        self.client.force_login(self.ayudante)
        detenido = self.client.post(
            reverse("produccion_trabajo_detalle", args=[pedido.codigo]),
            {"estado": "cancelado", "nota": "No me corresponde.", "precio": "8500"},
        )
        self.assertEqual(detenido.status_code, 302)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.RECIBIDO)
        self.assertEqual(pedido.lineas.get().precio_acordado, Decimal("1000"))
        self.client.post(
            reverse("produccion_trabajo_detalle", args=[pedido.codigo]),
            {"estado": "en_preparacion", "nota": "Empieza en el taller.", "precio": "10500"},
        )
        pedido.refresh_from_db()
        insumo.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.EN_PREPARACION)
        self.assertEqual(insumo.existencia, Decimal("90"))
        self.assertEqual(pedido.lineas.get().precio_acordado, Decimal("1000"))
        self.assertIsNone(self.variante.precio)
        repetido = self.client.post(
            reverse("produccion_trabajo_detalle", args=[pedido.codigo]),
            {"estado": "en_preparacion"},
        )
        self.assertEqual(repetido.status_code, 302)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("90"))
        self.client.force_login(self.clienta)
        self.assertEqual(
            self.client.get(reverse("produccion_trabajo_detalle", args=[pedido.codigo])).status_code,
            403,
        )

    def test_cantidad_demasiado_grande_no_crea_movimiento(self):
        self.client.force_login(self.administradora)
        insumo = self._insumo()
        self.client.get(reverse("inventario_entrada"))
        respuesta = self.client.post(
            reverse("inventario_entrada"),
            {
                "insumo": insumo.pk,
                "cantidad": "9" * 20,
                "motivo": "Cantidad imposible.",
                "clave": self.client.session["clave_entrada"],
            },
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "hasta 3 decimales")
        self.assertEqual(MovimientoInventario.objects.count(), 0)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("0"))

    def test_bloqueo_de_sqlite_no_aplica_el_movimiento(self):
        insumo = self._insumo()
        with patch(
            "apps.inventario.servicios.Insumo.objects.select_for_update",
            side_effect=OperationalError("database is locked"),
        ):
            with self.assertRaisesMessage(ValidationError, "Intenta nuevamente"):
                registrar_movimiento(
                    insumo=insumo,
                    tipo=MovimientoInventario.Tipo.ENTRADA,
                    cantidad="5",
                    motivo="Compra interrumpida.",
                    usuario=self.administradora,
                    clave="entrada-bloqueada",
                )
        self.assertEqual(MovimientoInventario.objects.count(), 0)
        insumo.refresh_from_db()
        self.assertEqual(insumo.existencia, Decimal("0"))

    def test_diagnostico_por_linea_en_produccion_y_gestion(self):
        insumo = self._insumo()
        self._entrada(insumo, "100", "entrada-diag")
        self.insumo = insumo
        self._receta()
        ok = self._pedido(cantidad=1)
        sin = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Pie sin receta",
            slug="pie-sin-receta-diag",
            precio=None,
        )
        bloqueado = crear_producto_con_variante_inicial(
            categoria=self.categoria,
            nombre="Alfajor brownie con relleno",
            slug="alfajor-brownie-con-relleno",
            precio=None,
        )
        mixto = self._pedido(cantidad=1, producto=sin)
        LineaPedido.objects.create(
            pedido=mixto,
            variante=bloqueado.variantes.get(),
            nombre_producto=bloqueado.nombre,
            nombre_variante="",
            detalle="",
            cantidad=1,
            precio_acordado=Decimal("1000"),
        )
        diag_ok = diagnosticar_lineas_preparacion(pedido=ok)
        self.assertEqual(len(diag_ok), 1)
        self.assertTrue(diag_ok[0]["ok"])
        self.assertEqual(diag_ok[0]["codigo"], "ok")
        vista = revisar_disponibilidad_preparacion(pedido=mixto)
        self.assertFalse(vista["ok"])
        self.assertEqual(len(vista["lineas"]), 2)
        codigos = {fila["codigo"] for fila in vista["lineas"]}
        self.assertIn("sin_receta", codigos)
        self.assertIn("composicion_pendiente", codigos)
        self.client.force_login(self.administradora)
        produccion = self.client.get(reverse("produccion_gestion_detalle", args=[mixto.codigo]))
        self.assertEqual(produccion.status_code, 200)
        self.assertContains(produccion, "Falta la receta")
        self.assertContains(produccion, "composición necesita definirse")
        self.assertContains(produccion, "No se puede iniciar la preparación")
        gestion = self.client.get(reverse("pedido_gestion", args=[mixto.codigo]))
        self.assertEqual(gestion.status_code, 200)
        self.assertContains(gestion, "Preparación e insumos")
        self.assertContains(gestion, "Falta la receta")
        cotizacion_avance = Cotizacion.objects.create(
            nombre="Avance sin consumo",
            correo="avance@example.com",
            telefono="+56911112222",
            estado=Cotizacion.Estado.CONVERTIDA,
        )
        avance = Pedido.objects.create(
            cotizacion=cotizacion_avance,
            nombre=cotizacion_avance.nombre,
            correo=cotizacion_avance.correo,
            telefono=cotizacion_avance.telefono,
            estado=Pedido.Estado.EN_PREPARACION,
            total=Decimal("1000"),
        )
        LineaPedido.objects.create(
            pedido=avance,
            variante=self.variante,
            nombre_producto=self.producto.nombre,
            nombre_variante="",
            detalle="",
            cantidad=1,
            precio_acordado=Decimal("1000"),
        )
        aviso = self.client.get(reverse("produccion_gestion_detalle", args=[avance.codigo]))
        self.assertContains(aviso, "Sin descuento de insumos")
