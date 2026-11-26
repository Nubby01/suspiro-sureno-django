"""Aplica insumos y recetas estándar locales a productos incompletos."""

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings

from apps.inventario.recetas_estandar import aplicar_recetas_estandar


class Command(BaseCommand):
    help = (
        "Crea insumos estándar faltantes y aplica recetas locales a productos "
        "sin receta configurada. Solo en DEBUG + SQLite."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--forzar",
            action="store_true",
            help="Reaplica también sobre productos que ya tienen receta configurada.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Solo disponible con DEBUG activo.")
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("Solo disponible con SQLite local.")

        resultado = aplicar_recetas_estandar(solo_faltantes=not options["forzar"])
        insumos = resultado["insumos"]
        self.stdout.write(
            self.style.SUCCESS(
                f"Insumos creados: {len(insumos['creados'])}; "
                f"reutilizados: {len(insumos['reutilizados'])}."
            )
        )
        if insumos["creados"]:
            self.stdout.write("  + " + ", ".join(insumos["creados"]))

        self.stdout.write(
            self.style.SUCCESS(f"Recetas aplicadas: {len(resultado['aplicadas'])}.")
        )
        for fila in resultado["aplicadas"]:
            self.stdout.write(
                f"  · {fila['slug']} ({fila['variante']}) · {fila['ingredientes']} ingredientes"
            )

        if resultado["saltadas"]:
            self.stdout.write(f"Omitidas por ya estar listas o pendientes especiales: {len(resultado['saltadas'])}.")
            for fila in resultado["saltadas"]:
                self.stdout.write(f"  - {fila['slug']}: {fila['motivo']}")

        if resultado["omitidas"]:
            self.stdout.write(self.style.WARNING(f"No aplicadas: {len(resultado['omitidas'])}."))
            for fila in resultado["omitidas"]:
                self.stdout.write(f"  ! {fila['slug']}: {fila['motivo']}")
