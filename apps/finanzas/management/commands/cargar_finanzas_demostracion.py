"""Escenario de presentación coherente (01/01/2025 – 30/11/2026).

Genera clientes, cotizaciones, pedidos, ventas, egresos, mermas y estados
de inventario para demostración local. Marcadores internos:
«DEMO · Presentación · …», es_demostracion=True y clave_demo.

No altera Neon comercial. Idempotente por clave/observaciones.
Requiere --confirmar para escribir.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.catalogo.models import VarianteProducto
from apps.cotizaciones.models import Cotizacion, LineaCotizacion
from apps.cotizaciones.servicios import confirmar
from apps.cuentas.models import Usuario
from apps.finanzas.models import Merma, MovimientoFinanciero
from apps.inventario.models import Abastecimiento, Insumo, MovimientoInventario
from apps.inventario.servicios import registrar_movimiento
from django.conf import settings
from django.db import connection

from apps.finanzas.huella_presentacion import SEMILLA_CANONICA, VERSION_ESCENARIO, construir_huella
from apps.pedidos.models import LineaPedido, Pedido, VentaPedido
from apps.pedidos.servicios import convertir, registrar_venta

INICIO = date(2025, 1, 1)
FIN = date(2026, 11, 30)
HOY = date(2026, 11, 30)

NOMBRES = (
    "Camila", "Fernanda", "Matías", "Sofía", "Valentina", "Diego", "Javiera",
    "Benjamín", "Antonia", "Tomás", "Constanza", "Ignacio", "Francisca",
    "Martín", "Isidora", "Nicolás", "Catalina", "Sebastián", "Amanda",
    "Vicente", "Florencia", "Joaquín", "Trinidad", "Agustín", "Paula",
    "Cristóbal", "Daniela", "Felipe", "Macarena", "Andrés", "Pilar",
    "Renata", "Gabriel", "Emilia", "Lucas", "Martina", "Pedro", "Josefina",
)
APELLIDOS = (
    "Rojas", "Lagos", "Contreras", "Muñoz", "Pérez", "Herrera", "Soto",
    "Díaz", "Vega", "Fuentes", "Silva", "Castro", "Morales", "Reyes",
    "Navarro", "Campos", "Vargas", "Figueroa", "Espinoza", "Miranda",
    "Araya", "Sepúlveda", "Pizarro", "Cárdenas", "Tapia", "Bravo",
    "Aguilera", "Riquelme", "Saavedra", "Henríquez", "Alarcón", "Gutiérrez",
)

GASTOS = (
    (MovimientoFinanciero.Categoria.ALQUILER, "Arriendo del local", 95000),
    (MovimientoFinanciero.Categoria.SERVICIOS, "Servicios básicos (luz y agua)", 28000),
    (MovimientoFinanciero.Categoria.MARKETING, "Publicidad en redes sociales", 15000),
    (MovimientoFinanciero.Categoria.TRANSPORTE, "Despachos a domicilio", 11000),
    (MovimientoFinanciero.Categoria.EQUIPAMIENTO, "Mantención de horno y batidora", 12000),
    (MovimientoFinanciero.Categoria.OTROS, "Útiles de aseo y empaque", 8000),
)

COMPRAS_CONCEPTOS = (
    "Harina, azúcar y mantequilla",
    "Huevos, leche y crema",
    "Chocolate y cacao",
    "Frutos secos y decoración",
    "Cajas y packaging",
    "Frutas de temporada",
    "Levadura y mejoradores",
    "Manjar y confites",
)

MERMAS_MOTIVOS = (
    "Quebra al desmoldar",
    "Sobrecocción en hornada",
    "Producto no conforme al control de calidad",
    "Merma de masa sobrante",
    "Daño en traslado interno",
    "Caducidad próxima no utilizada",
)

# Peso relativo por mes (temporadas Magallanes / fechas especiales).
PESO_MES = {
    1: 1.3, 2: 0.9, 3: 0.95, 4: 1.0, 5: 1.35, 6: 1.1,
    7: 1.05, 8: 1.0, 9: 1.4, 10: 1.05, 11: 1.15, 12: 1.5,
}

META = {
    "clientes": 110,
    "cotizaciones": 420,
    "pedidos": 330,
    "ventas": 310,
    "compras": 103,
    "gastos": 80,
    "mermas": 52,
}


def _aware(dia, hora=11, minuto=30):
    return timezone.make_aware(datetime.combine(dia, time(hora % 24, minuto % 60)))


def _meses_periodo(inicio, fin):
    anio, mes = inicio.year, inicio.month
    while (anio, mes) <= (fin.year, fin.month):
        yield anio, mes
        mes += 1
        if mes == 13:
            mes = 1
            anio += 1


def _dias_mes(anio, mes, inicio, fin):
    primero = date(anio, mes, 1)
    ultimo = date(anio, mes, monthrange(anio, mes)[1])
    a = max(primero, inicio)
    b = min(ultimo, fin)
    if a > b:
        return []
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def _repartir_fechas(inicio, fin, cantidad, rng):
    """Distribuye fechas con peso estacional; sin fechas futuras respecto a FIN."""
    if cantidad <= 0:
        return []
    buckets = []
    for anio, mes in _meses_periodo(inicio, fin):
        dias = _dias_mes(anio, mes, inicio, fin)
        if not dias:
            continue
        buckets.append((dias, PESO_MES.get(mes, 1.0)))
    if not buckets:
        return []
    total_peso = sum(p for _, p in buckets)
    cuotas = []
    asignados = 0
    for i, (dias, peso) in enumerate(buckets):
        if i == len(buckets) - 1:
            n = cantidad - asignados
        else:
            n = max(0, int(round(cantidad * (peso / total_peso))))
            n = min(n, cantidad - asignados)
        asignados += n
        cuotas.append((dias, n))
    # Ajuste residual
    while asignados < cantidad:
        dias, n = cuotas[asignados % len(cuotas)]
        cuotas[asignados % len(cuotas)] = (dias, n + 1)
        asignados += 1
    fechas = []
    for dias, n in cuotas:
        if n <= 0 or not dias:
            continue
        for _ in range(n):
            fechas.append(rng.choice(dias))
    fechas.sort()
    return fechas[:cantidad]


def _slug_persona(texto):
    mapa = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    limpio = "".join(ch for ch in texto.translate(mapa).lower() if ch.isalnum() or ch in " ._")
    return ".".join(part for part in limpio.replace(" ", ".").split(".") if part)


def _clientes_lista(n):
    filas = []
    for i in range(n):
        nombre = f"{NOMBRES[i % len(NOMBRES)]} {APELLIDOS[(i * 3) % len(APELLIDOS)]}"
        if i >= len(NOMBRES) * len(APELLIDOS) // 4:
            nombre = f"{NOMBRES[(i * 5) % len(NOMBRES)]} {APELLIDOS[(i * 7) % len(APELLIDOS)]}"
        slug = _slug_persona(nombre) or f"cliente.{i + 1:03d}"
        correo = f"{slug}.{i + 1:03d}@correo.cl"
        telefono = f"+5698{(i * 37 + 1000000) % 10000000:07d}"
        filas.append((nombre, correo, telefono))
    vistos = {}
    unicos = []
    for nombre, correo, telefono in filas:
        if nombre in vistos:
            vistos[nombre] += 1
        else:
            vistos[nombre] = 1
        unicos.append((nombre, correo, telefono))
    return unicos


def _ticket(precio, cantidad, i):
    total = Decimal(max(int(precio or 0), 4500) * cantidad)
    if total < 12000:
        total = Decimal(12000 + (i * 730) % 18000)
    if total > 72000:
        total = Decimal(24000 + (i * 910) % 38000)
    return total


class Command(BaseCommand):
    help = (
        "Crea o actualiza el escenario de presentación (ene 2025–nov 2026) "
        "con clientes, cotizaciones, pedidos, ventas, egresos, mermas y stock."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirmar",
            action="store_true",
            help="Confirma la escritura de registros de presentación.",
        )
        parser.add_argument(
            "--semilla",
            type=int,
            default=SEMILLA_CANONICA,
            help=f"Semilla determinista (por defecto {SEMILLA_CANONICA}).",
        )
        parser.add_argument(
            "--permitir-remoto",
            action="store_true",
            help="Obligatorio si la base es PostgreSQL (Neon de la plataforma publicada).",
        )
        parser.add_argument(
            "--en-base-compartida",
            action="store_true",
            help="Confirma carga en la única base Neon (comercial + históricos marcados).",
        )
        parser.add_argument(
            "--emitir-huella",
            action="store_true",
            help="Al terminar, imprime la huella JSON del escenario.",
        )

    def _guardar_remoto(self, opciones):
        if connection.vendor == "sqlite":
            return
        if not opciones.get("permitir_remoto"):
            raise SystemExit(
                "Esta base es PostgreSQL. Para cargar en Neon usa "
                "--permitir-remoto --en-base-compartida (única plataforma). "
                "No ejecutar sin autorización explícita."
            )
        if not opciones.get("en_base_compartida") and not getattr(settings, "MODO_PRESENTACION", False):
            raise SystemExit(
                "PostgreSQL requiere --en-base-compartida (misma Neon que producción, "
                "registros marcados) o MODO_PRESENTACION=1. Abortado."
            )

    def handle(self, *args, **opciones):
        # En PostgreSQL/Neon se evita una sola transacción gigante (latencia/pooler).
        # En SQLite se mantiene atomicidad local.
        if connection.vendor == "sqlite":
            with transaction.atomic():
                return self._ejecutar_carga(opciones)
        return self._ejecutar_carga(opciones)

    def _ejecutar_carga(self, opciones):
        semilla = int(opciones.get("semilla") or SEMILLA_CANONICA)
        if not opciones["confirmar"]:
            self.stdout.write(self.style.WARNING("Simulación. Usa --confirmar para guardar."))
            self.stdout.write(
                f"Escenario {VERSION_ESCENARIO} · semilla {semilla} · motor {connection.vendor}."
            )
            self.stdout.write(
                f"Meta orientativa: {META['clientes']} clientes, {META['cotizaciones']} cotizaciones, "
                f"{META['pedidos']} pedidos, {META['ventas']} ventas, {META['compras']} compras, "
                f"{META['gastos']} gastos, {META['mermas']} mermas · {INICIO} → {FIN}."
            )
            return

        self._guardar_remoto(opciones)
        rng = random.Random(semilla)
        admin = (
            Usuario.objects.filter(rol=Usuario.Rol.ADMINISTRADORA, is_active=True)
            .order_by("username", "id")
            .first()
            or Usuario.objects.filter(is_superuser=True).order_by("username", "id").first()
        )
        if admin is None:
            self.stdout.write(self.style.ERROR("Necesitas una administradora activa."))
            return

        variantes = list(
            VarianteProducto.objects.filter(activa=True, precio__isnull=False, producto__activo=True)
            .select_related("producto")
            .order_by("producto__nombre", "orden", "nombre", "id")
        )
        if not variantes:
            self.stdout.write(self.style.ERROR("No hay productos con precio en el catálogo."))
            return

        creados = actualizados = 0
        clientes = _clientes_lista(META["clientes"])

        # Clientes ficticios (cuentas cliente) — no toca cuentas comerciales existentes.
        for i, (nombre, correo, telefono) in enumerate(clientes, start=1):
            username = f"presentacion.cli{i:03d}"
            partes = nombre.split(" ", 1)
            defaults = {
                "email": correo,
                "first_name": partes[0][:30],
                "last_name": (partes[1] if len(partes) > 1 else "")[:30],
                "telefono": telefono[:20],
                "rol": Usuario.Rol.CLIENTE,
                "is_active": True,
            }
            user, created = Usuario.objects.get_or_create(username=username, defaults=defaults)
            if created:
                user.set_unusable_password()
                user.save()
                creados += 1
            else:
                for campo, valor in defaults.items():
                    setattr(user, campo, valor)
                user.save(update_fields=list(defaults.keys()))
                actualizados += 1

        # Retira ingresos manuales antiguos de presentación.
        borrados, _ = MovimientoFinanciero.objects.filter(
            es_demostracion=True, clave_demo__startswith="finanzas-demo-ing-"
        ).delete()
        if borrados:
            self.stdout.write(f"Ingresos manuales previos retirados: {borrados}.")

        fechas_cot = _repartir_fechas(INICIO, FIN, META["cotizaciones"], rng)
        indices_venta = set(range(1, META["ventas"] + 1))

        # --- Cotizaciones (+ pedidos/ventas para el subconjunto) ---
        for i, fecha in enumerate(fechas_cot, start=1):
            if i == 1 or i % 25 == 0 or i == len(fechas_cot):
                self.stdout.write(f"Progreso cotizaciones/pedidos: {i}/{len(fechas_cot)}")
            es_pedido = i <= META["pedidos"]
            clave = f"presentacion-ped-{i:03d}" if es_pedido else f"presentacion-cot-{i:03d}"
            cliente = clientes[(i - 1) % len(clientes)]
            notas_naturales = (
                "Pedido para once familiar.",
                "Encargo de fin de semana.",
                "Pastelería para celebración.",
                "Retiro en local.",
                "Pedido recurrente del mes.",
                "",
            )
            nota = notas_naturales[(i - 1) % len(notas_naturales)]
            obs = f"DEMO · Presentación · {clave}" + (f" | {nota}" if nota else "")
            variante = variantes[(i - 1) % len(variantes)]
            cantidad = 1 + (i % 4)
            precio = max(int(variante.precio or 0), 4500)
            codigo_cot = f"COT-{fecha.year}{fecha.month:02d}-{i:04d}"
            codigo_ped = f"PED-{fecha.year}{fecha.month:02d}-{i:04d}"

            cotizacion = Cotizacion.objects.filter(observaciones__startswith=f"DEMO · Presentación · {clave}").first()
            if cotizacion is None and es_pedido:
                # Compatibilidad con cargas anteriores (presentacion-cot-NNN).
                cotizacion = Cotizacion.objects.filter(
                    observaciones__startswith=f"DEMO · Presentación · presentacion-cot-{i:03d}"
                ).first()
                if cotizacion is not None:
                    Cotizacion.objects.filter(pk=cotizacion.pk).update(observaciones=obs)
                    cotizacion.observaciones = obs
            if cotizacion is None:
                cotizacion = Cotizacion.objects.create(
                    nombre=cliente[0],
                    correo=cliente[1],
                    telefono=cliente[2],
                    observaciones=obs,
                    estado=Cotizacion.Estado.SOLICITADA,
                )
                LineaCotizacion.objects.create(
                    cotizacion=cotizacion,
                    variante=variante,
                    nombre_producto=variante.producto.nombre,
                    nombre_variante=variante.nombre,
                    cantidad=cantidad,
                    precio_acordado=precio,
                )
                creados += 1
            else:
                Cotizacion.objects.filter(pk=cotizacion.pk).update(
                    observaciones=obs,
                    nombre=cliente[0],
                    correo=cliente[1],
                    telefono=cliente[2],
                )
                actualizados += 1

            Cotizacion.objects.filter(pk=cotizacion.pk).update(
                creada=_aware(fecha, 8 + (i % 6)),
                codigo=codigo_cot,
            )

            if not es_pedido:
                # Cotizaciones solo abiertas / no convertidas.
                continue

            clave_ped = clave

            if cotizacion.estado in Cotizacion.ABIERTAS:
                try:
                    confirmar(cotizacion=cotizacion)
                except Exception:
                    pass
            cotizacion.refresh_from_db()

            pedido = Pedido.objects.filter(cotizacion=cotizacion).first()
            if pedido is None:
                try:
                    pedido = convertir(cotizacion=cotizacion, usuario=admin)
                    creados += 1
                except Exception as exc:
                    self.stdout.write(self.style.WARNING(f"Pedido {clave_ped} omitido: {exc}"))
                    continue
            else:
                actualizados += 1

            total_pedido = _ticket(precio, cantidad, i)
            Pedido.objects.filter(pk=pedido.pk).update(
                total=total_pedido,
                creada=_aware(fecha, 9),
                codigo=codigo_ped,
                nombre=cliente[0],
                correo=cliente[1],
                telefono=cliente[2],
            )
            pedido.refresh_from_db()
            linea = pedido.lineas.first()
            if linea:
                LineaPedido.objects.filter(pk=linea.pk).update(
                    cantidad=cantidad,
                    precio_acordado=int(total_pedido / max(cantidad, 1)),
                )

            # Estados variados (sin forzar consumo de stock comercial).
            if i % 17 == 0:
                destino = Pedido.Estado.EN_PREPARACION
            elif i % 13 == 0:
                destino = Pedido.Estado.LISTO
            elif i % 19 == 0:
                destino = Pedido.Estado.RECIBIDO
            elif i % 23 == 0:
                destino = Pedido.Estado.CANCELADO
            else:
                destino = Pedido.Estado.ENTREGADO
            if destino != Pedido.Estado.RECIBIDO:
                Pedido.objects.filter(pk=pedido.pk).update(estado=destino)

            if i in indices_venta and destino != Pedido.Estado.CANCELADO:
                venta = registrar_venta(pedido=pedido, usuario=admin)
                if venta:
                    VentaPedido.objects.filter(pk=venta.pk).update(
                        fecha=_aware(fecha, 10 + (i % 8)),
                        total=total_pedido,
                    )

        # --- Compras (caja, sin Abastecimiento comercial) ---
        for i, fecha in enumerate(_repartir_fechas(INICIO, FIN, META["compras"], rng), start=1):
            clave = f"finanzas-demo-com-{i:03d}"
            concepto = f"Compra de insumos · {COMPRAS_CONCEPTOS[(i - 1) % len(COMPRAS_CONCEPTOS)]}"
            monto = 14000 + (i * 1650) % 42000
            _, created = MovimientoFinanciero.objects.update_or_create(
                clave_demo=clave,
                defaults={
                    "tipo": MovimientoFinanciero.Tipo.EGRESO,
                    "categoria": MovimientoFinanciero.Categoria.INSUMOS,
                    "concepto": concepto,
                    "monto": Decimal(monto),
                    "fecha": fecha,
                    "nota": "",
                    "es_demostracion": True,
                },
            )
            creados += int(created)
            actualizados += int(not created)

        # --- Gastos operativos ---
        for i, fecha in enumerate(_repartir_fechas(INICIO, FIN, META["gastos"], rng), start=1):
            categoria, concepto_base, base = GASTOS[(i - 1) % len(GASTOS)]
            clave = f"finanzas-demo-gas-{i:03d}"
            _, created = MovimientoFinanciero.objects.update_or_create(
                clave_demo=clave,
                defaults={
                    "tipo": MovimientoFinanciero.Tipo.EGRESO,
                    "categoria": categoria,
                    "concepto": f"{concepto_base} · {fecha.strftime('%b %Y')}",
                    "monto": Decimal(base + (i * 900) % 18000),
                    "fecha": fecha,
                    "nota": "",
                    "es_demostracion": True,
                },
            )
            creados += int(created)
            actualizados += int(not created)

        # --- Mermas (valorización; sin descontar inventario aquí) ---
        insumos = list(
            Insumo.objects.filter(activo=True).exclude(nombre__startswith="DEMO · ").order_by("nombre", "id")
        )
        mermas_ok = 0
        if insumos:
            for i, fecha in enumerate(_repartir_fechas(INICIO, FIN, META["mermas"], rng), start=1):
                clave = f"finanzas-demo-mer-{i:03d}"
                insumo = insumos[(i - 1) % len(insumos)]
                cantidad = Decimal("0.150") + Decimal(i) * Decimal("0.03")
                monto = Decimal(1800 + i * 220) if i % 4 else None
                _, created = Merma.objects.update_or_create(
                    clave_demo=clave,
                    defaults={
                        "insumo": insumo,
                        "cantidad": cantidad,
                        "fecha": fecha,
                        "motivo": MERMAS_MOTIVOS[(i - 1) % len(MERMAS_MOTIVOS)],
                        "monto_valorizado": monto,
                        "movimiento": None,
                        "es_demostracion": True,
                    },
                )
                mermas_ok += 1
                creados += int(created)
                actualizados += int(not created)

        # --- Estados de inventario para demostración (ajustes idempotentes) ---
        stock_resumen = self._preparar_stock(admin, insumos)

        # Lotes próximos a vencer (entradas marcadas, sobre insumos con stock normal).
        caducidades = self._lotes_caducidad(admin, insumos)

        ventas_n = VentaPedido.objects.filter(
            pedido__cotizacion__observaciones__istartswith="DEMO · Presentación"
        ).count()
        cot_n = Cotizacion.objects.filter(observaciones__istartswith="DEMO · Presentación").count()
        ped_n = Pedido.objects.filter(cotizacion__observaciones__istartswith="DEMO · Presentación").count()
        cli_n = Usuario.objects.filter(username__startswith="presentacion.cli").count()

        self.stdout.write(
            self.style.SUCCESS(
                f"Presentación lista ({VERSION_ESCENARIO}, semilla {semilla}, {connection.vendor}): "
                f"{creados} creados, {actualizados} actualizados. "
                f"Clientes {cli_n}, cotizaciones {cot_n}, pedidos {ped_n}, ventas {ventas_n}. "
                f"Compras {META['compras']}, gastos {META['gastos']}, mermas {mermas_ok}. "
                f"Stock: {stock_resumen}. Caducidades demo: {caducidades}."
            )
        )
        if opciones.get("emitir_huella"):
            import json

            huella = construir_huella()
            self.stdout.write(json.dumps({"checksum": huella["checksum"], "conteos": huella["conteos"]}, ensure_ascii=False))

    def _preparar_stock(self, admin, insumos):
        """Deja estados fijos por nombre (reproducible entre SQLite y Neon)."""
        if not insumos:
            return "insumos insuficientes"
        por_nombre = {i.nombre: i for i in insumos}
        # Objetivos canónicos por nombre comercial conocido.
        plan = (
            ("Harina", "agotado"),
            ("Azúcar", "agotado"),
            ("Huevos", "critico"),
            ("Mantequilla", "critico"),
            ("Leche", "critico"),
            ("Chocolate", "bajo"),
            ("Manjar", "bajo"),
            ("Crema", "bajo"),
            ("Limón", "normal"),
            ("Levadura", "normal"),
        )
        # Completa con el resto de insumos activos ordenados por nombre.
        usados = {n for n, _ in plan}
        extras = [(i.nombre, "normal") for i in insumos if i.nombre not in usados]

        hechos = []
        for idx, (nombre, etiqueta) in enumerate(list(plan) + extras, start=1):
            insumo = por_nombre.get(nombre)
            if insumo is None:
                continue
            if insumo.stock_critico is None and insumo.stock_minimo > 0:
                critico = (insumo.stock_minimo / Decimal("2")).quantize(Decimal("0.001"))
                Insumo.objects.filter(pk=insumo.pk).update(stock_critico=critico)
                insumo.stock_critico = critico
            insumo.refresh_from_db()
            if etiqueta == "agotado":
                destino = Decimal("0")
            elif etiqueta == "critico":
                crit = insumo.stock_critico or Decimal("1")
                if crit <= 0:
                    Insumo.objects.filter(pk=insumo.pk).update(
                        stock_critico=Decimal("1"),
                        stock_minimo=max(insumo.stock_minimo, Decimal("2")),
                    )
                    insumo.refresh_from_db()
                    crit = Decimal("1")
                destino = crit
            elif etiqueta == "bajo":
                minimo = insumo.stock_minimo or Decimal("10")
                crit = insumo.stock_critico or Decimal("0")
                if minimo <= crit:
                    minimo = crit + Decimal("5")
                    Insumo.objects.filter(pk=insumo.pk).update(stock_minimo=minimo)
                    insumo.stock_minimo = minimo
                destino = crit + Decimal("1") if crit + Decimal("1") < minimo else max(minimo - Decimal("1"), Decimal("1"))
            else:
                minimo = insumo.stock_minimo or Decimal("10")
                destino = minimo * Decimal("3") + Decimal("50")

            motivos_stock = {
                "agotado": "Ajuste de inventario por agotamiento",
                "critico": "Ajuste de inventario por stock crítico",
                "bajo": "Ajuste de inventario por stock bajo",
                "normal": "Ajuste de inventario operativo",
            }
            motivo = motivos_stock.get(etiqueta, "Ajuste de inventario operativo")
            clave = f"presentacion-stock-{idx:02d}-{etiqueta}"[:64]
            existente = MovimientoInventario.objects.filter(clave=clave).first()
            delta = destino - insumo.existencia
            if existente is not None:
                if delta != 0:
                    Insumo.objects.filter(pk=insumo.pk).update(existencia=destino)
                if existente.motivo != motivo:
                    MovimientoInventario.objects.filter(pk=existente.pk).update(motivo=motivo)
                hechos.append(f"{insumo.nombre}={etiqueta}*")
                continue
            if delta == 0:
                hechos.append(f"{insumo.nombre}={etiqueta}")
                continue
            try:
                registrar_movimiento(
                    insumo=insumo,
                    tipo=MovimientoInventario.Tipo.AJUSTE,
                    cantidad=delta,
                    motivo=motivo,
                    usuario=admin,
                    clave=clave,
                )
                hechos.append(f"{insumo.nombre}={etiqueta}")
            except Exception as exc:
                hechos.append(f"{insumo.nombre}=error:{exc}")
        # Normaliza motivos antiguos visibles sin tocar claves internas.
        for viejo, nuevo in {
            "Presentación · ajuste de stock (agotado)": "Ajuste de inventario por agotamiento",
            "Presentación · ajuste de stock (critico)": "Ajuste de inventario por stock crítico",
            "Presentación · ajuste de stock (bajo)": "Ajuste de inventario por stock bajo",
            "Presentación · ajuste de stock (normal)": "Ajuste de inventario operativo",
            "Presentación · lote próximo a vencer": "Ingreso de lote con fecha próxima de uso",
        }.items():
            MovimientoInventario.objects.filter(motivo=viejo).update(motivo=nuevo)
        return ", ".join(hechos)

    def _lotes_caducidad(self, admin, insumos):
        """Entradas con caducidad cercana sobre insumos normales fijos."""
        por_nombre = {i.nombre: i for i in insumos}
        normales = []
        for nombre in ("Limón", "Levadura"):
            insumo = por_nombre.get(nombre)
            if insumo is not None:
                normales.append(insumo)
        if len(normales) < 2:
            for insumo in Insumo.objects.filter(pk__in=[i.pk for i in insumos]).order_by("nombre"):
                if insumo.nivel_stock == "normal" and insumo not in normales:
                    normales.append(insumo)
                if len(normales) >= 2:
                    break
        hechos = 0
        for idx, insumo in enumerate(normales[:2], start=1):
            clave = f"presentacion-cad-{idx:02d}"
            hoy_local = timezone.localdate()
            caducidad = hoy_local + timedelta(days=5 + idx * 3)
            motivo = "Ingreso de lote con fecha próxima de uso"
            proveedor = ("Distribuidora Austral", "Abarrotes Magallanes")[idx % 2]
            referencia = f"FC-{hoy_local.strftime('%y%m')}-{idx:02d}"
            lote = f"L{hoy_local.strftime('%y%m')}{idx:02d}"
            existente = MovimientoInventario.objects.filter(clave=clave).first()
            if existente is not None:
                MovimientoInventario.objects.filter(pk=existente.pk).update(motivo=motivo)
                Abastecimiento.objects.filter(movimiento=existente).update(
                    proveedor=proveedor,
                    referencia_compra=referencia,
                    lote=lote,
                    observaciones="DEMO · Presentación · caducidad | Lote con fecha próxima de uso.",
                )
                hechos += 1
                continue
            try:
                registrar_movimiento(
                    insumo=insumo,
                    tipo=MovimientoInventario.Tipo.ENTRADA,
                    cantidad=Decimal("2.000"),
                    motivo=motivo,
                    usuario=admin,
                    clave=clave,
                    abastecimiento={
                        "es_compra": True,
                        "fecha_compra": hoy_local - timedelta(days=20),
                        "precio_compra": 8500 + idx * 500,
                        "proveedor": proveedor,
                        "tipo_referencia": "interna",
                        "referencia_compra": referencia,
                        "caducidad": caducidad,
                        "lote": lote,
                        "observaciones": "DEMO · Presentación · caducidad | Lote con fecha próxima de uso.",
                    },
                )
                hechos += 1
            except Exception:
                continue
        return hechos
