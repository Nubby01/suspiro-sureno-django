from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalogo.models import Categoria, Producto, VarianteProducto
from apps.cotizaciones.models import Cotizacion, LineaCotizacion
from apps.cuentas.models import Usuario
from apps.inventario.models import Insumo, MovimientoInventario
from apps.inventario.servicios import registrar_movimiento
from apps.pedidos.models import Pedido
from apps.pedidos.servicios import registrar_venta

from .models import Merma, MovimientoFinanciero
from .servicios import listar_mermas, registrar_merma, rentabilidad_pedidos, resumen_finanzas


class FinanzasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username="admin-fin",
            password="clave-segura-123",
            rol=Usuario.Rol.ADMINISTRADORA,
        )
        cls.ayuda = Usuario.objects.create_user(
            username="ayuda-fin",
            password="clave-segura-123",
            rol=Usuario.Rol.AYUDANTE,
        )
        cls.cliente = Usuario.objects.create_user(
            username="cliente-fin",
            password="clave-segura-123",
            email="cliente-fin@example.com",
            rol=Usuario.Rol.CLIENTE,
        )
        categoria = Categoria.objects.create(nombre="Cat fin", slug="cat-fin")
        producto = Producto.objects.create(
            categoria=categoria,
            nombre="Producto fin",
            slug="producto-fin",
        )
        cls.variante = VarianteProducto.objects.create(
            producto=producto,
            nombre="Unidad",
            precio=5000,
        )
        cotizacion = Cotizacion.objects.create(
            nombre="Cliente fin",
            correo="cliente-fin@example.com",
            telefono="+56911111111",
            cliente=cls.cliente,
        )
        LineaCotizacion.objects.create(
            cotizacion=cotizacion,
            variante=cls.variante,
            nombre_producto=producto.nombre,
            cantidad=2,
            precio_acordado=5000,
        )
        cls.pedido = Pedido.objects.create(
            cotizacion=cotizacion,
            cliente=cls.cliente,
            nombre=cotizacion.nombre,
            correo=cotizacion.correo,
            telefono=cotizacion.telefono,
            total=10000,
        )
        registrar_venta(pedido=cls.pedido, usuario=cls.admin)
        cls.insumo = Insumo.objects.create(nombre="Harina fin", unidad="g", existencia=Decimal("0"))
        mov, _ = registrar_movimiento(
            insumo=cls.insumo,
            tipo=MovimientoInventario.Tipo.ENTRADA,
            cantidad=Decimal("1000"),
            motivo="Stock inicial prueba finanzas",
            usuario=cls.admin,
            clave="fin-test-entrada-1",
            abastecimiento={
                "es_compra": True,
                "fecha_compra": timezone.localdate(),
                "precio_compra": Decimal("10000"),
                "proveedor": "Proveedor QA",
                "tipo_referencia": "interna",
                "referencia_compra": "FIN-QA-1",
            },
        )
        cls.insumo.refresh_from_db()
        assert mov.abastecimiento.es_compra
        MovimientoFinanciero.objects.create(
            tipo=MovimientoFinanciero.Tipo.EGRESO,
            categoria=MovimientoFinanciero.Categoria.SERVICIOS,
            concepto="Luz del taller",
            monto=Decimal("3000"),
            fecha=timezone.localdate(),
            es_demostracion=False,
            creado_por=cls.admin,
        )
        MovimientoFinanciero.objects.create(
            tipo=MovimientoFinanciero.Tipo.INGRESO,
            categoria=MovimientoFinanciero.Categoria.DEMOSTRACION,
            concepto="Ingreso histórico demo",
            monto=Decimal("50000"),
            fecha=timezone.localdate() - timedelta(days=3),
            es_demostracion=True,
            clave_demo="finanzas-test-demo-1",
            creado_por=cls.admin,
        )

    def test_solo_administradora_entra(self):
        url = reverse("finanzas_gestion")
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.ayuda)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.admin)
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Finanzas")
        self.assertContains(respuesta, "Operación habitual")

    def test_origen_default_reales_excluye_demo(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse("finanzas_gestion"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["filtros"]["origen"], "reales")
        self.assertNotContains(respuesta, "Entorno de presentación")

    def test_resumen_separa_demostracion(self):
        # Fecha fija: el ingreso demo está en hoy-3; con "mes" el día 1 quedaría fuera.
        hoy = timezone.localdate()
        ancla = hoy.replace(day=15) if hoy.day < 4 else hoy
        reales = resumen_finanzas(origen="reales", hoy=ancla)
        presentacion = resumen_finanzas(origen="presentacion", hoy=ancla)
        demo = resumen_finanzas(origen="demo", hoy=ancla)

        self.assertEqual(reales["ingresos_ventas"], Decimal("10000"))
        self.assertEqual(reales["ingresos_demo"], Decimal("0"))
        self.assertEqual(reales["egresos_operativos"], Decimal("3000"))
        self.assertEqual(presentacion["total_ingresos"], Decimal("60000"))
        self.assertEqual(demo["total_ingresos"], Decimal("50000"))
        self.assertEqual(demo["ingresos_ventas"], Decimal("0"))

    def test_resumen_demo_con_cambio_de_mes(self):
        """En el día 1, el período mes no incluye un ingreso demo de hace 3 días."""
        hoy = date(2026, 3, 1)
        MovimientoFinanciero.objects.create(
            tipo=MovimientoFinanciero.Tipo.INGRESO,
            categoria=MovimientoFinanciero.Categoria.DEMOSTRACION,
            concepto="Ingreso demo borde de mes",
            monto=Decimal("44000"),
            fecha=date(2026, 2, 26),
            es_demostracion=True,
            clave_demo="finanzas-test-demo-borde-mes",
            creado_por=self.admin,
        )
        demo_mes = resumen_finanzas(origen="demo", periodo="mes", hoy=hoy)
        demo_30 = resumen_finanzas(origen="demo", periodo="30", hoy=hoy)
        self.assertEqual(demo_mes["total_ingresos"], Decimal("0"))
        self.assertEqual(demo_30["total_ingresos"], Decimal("44000"))

    def test_resumen_demo_con_cambio_de_anio(self):
        """El 1 de enero, el período año no incluye un ingreso demo de finales del año anterior."""
        hoy = date(2026, 1, 1)
        MovimientoFinanciero.objects.create(
            tipo=MovimientoFinanciero.Tipo.INGRESO,
            categoria=MovimientoFinanciero.Categoria.DEMOSTRACION,
            concepto="Ingreso demo borde de año",
            monto=Decimal("33000"),
            fecha=date(2025, 12, 29),
            es_demostracion=True,
            clave_demo="finanzas-test-demo-borde-anio",
            creado_por=self.admin,
        )
        demo_anio = resumen_finanzas(origen="demo", periodo="anio", hoy=hoy)
        demo_30 = resumen_finanzas(origen="demo", periodo="30", hoy=hoy)
        self.assertEqual(demo_anio["total_ingresos"], Decimal("0"))
        self.assertEqual(demo_30["total_ingresos"], Decimal("33000"))

    def test_periodo_default_es_30_dias(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse("finanzas_gestion"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["filtros"]["periodo"], "30")
        resumen = respuesta.context["resumen"]
        self.assertEqual(resumen["periodo"], "30")
        self.assertEqual((resumen["hasta"] - resumen["desde"]).days, 29)

    def test_formulario_egreso_advierte_insumos_y_abastecimiento(self):
        self.client.force_login(self.admin)
        pagina = self.client.get(reverse("finanzas_nuevo") + "?tipo=egreso")
        self.assertEqual(pagina.status_code, 200)
        self.assertContains(pagina, "aviso-insumos-duplicados")
        self.assertContains(
            pagina,
            "Si esta compra ya fue registrada en Abastecimiento, no es necesario ingresarla nuevamente como egreso.",
        )

    def test_compra_abastecimiento_e_insumos_manual_son_canales_independientes(self):
        """Abastecimiento y egreso INSUMOS se suman: no hay deduplicación automática."""
        hoy = timezone.localdate()
        base = resumen_finanzas(origen="reales", periodo="30", hoy=hoy)
        MovimientoFinanciero.objects.create(
            tipo=MovimientoFinanciero.Tipo.EGRESO,
            categoria=MovimientoFinanciero.Categoria.INSUMOS,
            concepto="Compra manual de insumos (canal independiente)",
            monto=Decimal("2500"),
            fecha=hoy,
            es_demostracion=False,
            creado_por=self.admin,
        )
        despues = resumen_finanzas(origen="reales", periodo="30", hoy=hoy)
        self.assertEqual(despues["egresos_compras"], base["egresos_compras"] + Decimal("2500"))
        self.assertEqual(despues["total_egresos"], base["total_egresos"] + Decimal("2500"))

    def test_filtros_fecha_y_periodo_dia(self):
        hoy = timezone.localdate()
        dia = resumen_finanzas(periodo="dia", origen="reales", hoy=hoy)
        self.assertEqual(dia["desde"], hoy)
        self.assertEqual(dia["hasta"], hoy)
        rango = resumen_finanzas(desde=hoy - timedelta(days=10), hasta=hoy, origen="reales")
        self.assertEqual(rango["periodo"], "rango")

    def test_merma_descuenta_inventario_sin_duplicar_egreso(self):
        existencia_antes = self.insumo.existencia
        egresos_antes = resumen_finanzas(origen="reales")["total_egresos"]
        merma = registrar_merma(
            insumo=self.insumo,
            cantidad=Decimal("100"),
            motivo="Quiebre de bolsa",
            usuario=self.admin,
        )
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.existencia, existencia_antes - Decimal("100"))
        self.assertIsNotNone(merma.movimiento_id)
        self.assertEqual(merma.movimiento.tipo, MovimientoInventario.Tipo.AJUSTE)
        self.assertIsNotNone(merma.monto_valorizado)
        egresos_despues = resumen_finanzas(origen="reales")["total_egresos"]
        self.assertEqual(egresos_antes, egresos_despues)
        self.assertGreater(resumen_finanzas(origen="reales")["mermas_valorizadas"], 0)

    def test_merma_demo_no_toca_inventario(self):
        existencia_antes = self.insumo.existencia
        merma = registrar_merma(
            insumo=self.insumo,
            cantidad=Decimal("50"),
            motivo="Merma demo",
            usuario=self.admin,
            es_demostracion=True,
            clave="finanzas-test-merma-demo",
        )
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.existencia, existencia_antes)
        self.assertIsNone(merma.movimiento_id)
        self.assertTrue(merma.es_demostracion)
        comerciales = listar_mermas(origen="reales")
        self.assertFalse(any(f["pk"] == merma.pk for f in comerciales["filas"]))

    def test_vistas_mermas_y_rentabilidad(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("finanzas_mermas")).status_code, 200)
        self.assertEqual(self.client.get(reverse("finanzas_rentabilidad")).status_code, 200)
        self.assertEqual(self.client.get(reverse("finanzas_merma_nueva")).status_code, 200)
        rent = rentabilidad_pedidos(origen="reales")
        self.assertTrue(any(f["codigo"] == self.pedido.codigo for f in rent["filas"]))

    def test_alta_egreso_manual(self):
        self.client.force_login(self.admin)
        respuesta = self.client.post(
            reverse("finanzas_nuevo"),
            {
                "tipo": "egreso",
                "categoria": "alquiler",
                "concepto": "Arriendo prueba",
                "monto": "12000",
                "fecha": timezone.localdate().isoformat(),
                "nota": "",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(
            MovimientoFinanciero.objects.filter(
                concepto="Arriendo prueba",
                es_demostracion=False,
                monto=12000,
            ).exists()
        )

    def test_nav_gestion_incluye_finanzas(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse("gestion"))
        self.assertContains(respuesta, reverse("finanzas_gestion"))
        self.assertContains(respuesta, "Finanzas")

    def test_urls_directas_finanzas_bloqueadas_a_no_admin(self):
        rutas = (
            "finanzas_gestion",
            "finanzas_ingresos",
            "finanzas_egresos",
            "finanzas_rentabilidad",
            "finanzas_mermas",
            "finanzas_nuevo",
        )
        for nombre in rutas:
            url = reverse(nombre)
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 302)
            self.client.force_login(self.ayuda)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.force_login(self.cliente)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_edicion_movimiento_comercial_y_no_demo(self):
        mov = MovimientoFinanciero.objects.filter(es_demostracion=False, tipo="egreso").first()
        self.client.force_login(self.admin)
        url = reverse("finanzas_editar", args=[mov.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        respuesta = self.client.post(
            url,
            {
                "tipo": "egreso",
                "categoria": "servicios",
                "concepto": "Luz del taller actualizada",
                "monto": "3500",
                "fecha": timezone.localdate().isoformat(),
                "nota": "",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        mov.refresh_from_db()
        self.assertEqual(mov.concepto, "Luz del taller actualizada")
        self.assertEqual(mov.monto, Decimal("3500"))
        self.assertFalse(mov.es_demostracion)

        demo = MovimientoFinanciero.objects.get(clave_demo="finanzas-test-demo-1")
        self.assertEqual(self.client.get(reverse("finanzas_editar", args=[demo.pk])).status_code, 404)

    def test_rentabilidad_marca_costo_pendiente(self):
        rent = rentabilidad_pedidos(origen="reales")
        fila = next(f for f in rent["filas"] if f["codigo"] == self.pedido.codigo)
        self.assertTrue(fila["pendiente"])
        self.assertEqual(fila["costo_texto"], "Pendiente")
        self.assertEqual(fila["margen_texto"], "Pendiente de valorización")

    def test_ventas_pedido_demo_no_entran_en_reales(self):
        cotizacion = Cotizacion.objects.create(
            nombre="Cliente presentación",
            correo="pres@example.com",
            telefono="+56922222222",
            observaciones="DEMO · Presentación · test-venta",
            cliente=self.cliente,
        )
        LineaCotizacion.objects.create(
            cotizacion=cotizacion,
            variante=self.variante,
            nombre_producto="Producto fin",
            cantidad=1,
            precio_acordado=7000,
        )
        pedido = Pedido.objects.create(
            cotizacion=cotizacion,
            cliente=self.cliente,
            nombre=cotizacion.nombre,
            correo=cotizacion.correo,
            telefono=cotizacion.telefono,
            total=7000,
        )
        registrar_venta(pedido=pedido, usuario=self.admin)
        reales = resumen_finanzas(origen="reales")
        demo = resumen_finanzas(origen="demo")
        self.assertEqual(reales["ingresos_ventas"], Decimal("10000"))
        self.assertEqual(demo["ingresos_ventas"], Decimal("7000"))
