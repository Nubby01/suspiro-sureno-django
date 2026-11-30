"""Emite o compara la huella del escenario de presentación."""
from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection

from apps.finanzas.huella_presentacion import comparar_huellas, construir_huella


class Command(BaseCommand):
    help = (
        "Genera la huella JSON del escenario de presentación o la compara "
        "con un archivo de referencia (local ↔ Neon)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--salida",
            type=str,
            default="",
            help="Ruta para guardar la huella JSON.",
        )
        parser.add_argument(
            "--contra",
            type=str,
            default="",
            help="Huella de referencia para comparar.",
        )
        parser.add_argument(
            "--origen",
            type=str,
            default="presentacion",
            help="Origen financiero para totales (presentacion|reales|demo).",
        )

    def handle(self, *args, **opciones):
        huella = construir_huella(origen_finanzas=opciones["origen"])
        texto = json.dumps(huella, ensure_ascii=False, indent=2)
        salida = (opciones.get("salida") or "").strip()
        if salida:
            ruta = Path(salida)
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(texto + "\n", encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"Huella guardada en {ruta}"))
        else:
            self.stdout.write(texto)

        self.stdout.write(
            f"Motor={connection.vendor} checksum={huella['checksum']} "
            f"clientes={huella['conteos']['clientes']} cot={huella['conteos']['cotizaciones']} "
            f"ped={huella['conteos']['pedidos']} ventas={huella['conteos']['ventas']} "
            f"alertas={huella['conteos']['alertas_campana']}"
        )

        contra = (opciones.get("contra") or "").strip()
        if not contra:
            return
        referencia = json.loads(Path(contra).read_text(encoding="utf-8"))
        diffs = comparar_huellas(referencia, huella)
        if not diffs:
            self.stdout.write(self.style.SUCCESS("Equivalencia OK: sin diferencias en la huella canónica."))
            return
        self.stdout.write(self.style.ERROR(f"Hay {len(diffs)} diferencias:"))
        for d in diffs[:40]:
            self.stdout.write(f"- {d['campo']}: ref={d['local']} actual={d['remoto']}")
        raise SystemExit(1)
