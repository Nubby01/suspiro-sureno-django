# Plataforma única — histórico ilustrativo en Neon/Vercel

Arquitectura definitiva:

| Pieza | Valor |
|-------|--------|
| GitHub | `Nubby01/suspiro-sureno-django` · rama `master` |
| Vercel | https://suspiro-sureno-django.vercel.app/ |
| Base remota | PostgreSQL Neon **existente** (única) |
| Local | SQLite (`db.sqlite3`) |

No hay segunda URL ni segunda base. Los registros ilustrativos conviven con los comerciales, marcados internamente (`DEMO · Presentación · …`, `clave_demo`, `presentacion.cli*`).

La administradora cambia de vista con el selector **Comercial / Histórico ilustrativo** (sesión). No hace falta otro dominio.

## Generación reproducible

```bash
# Local (SQLite)
python manage.py cargar_finanzas_demostracion --confirmar --semilla 20251130 --emitir-huella
python manage.py verificar_escenario_presentacion --salida private_data/huella_local.json
```

Semilla fija: `20251130`. Idempotente por claves/observaciones. Los códigos `PED-…`/`COT-…` pueden diferir; la equivalencia se mide con la **huella**.

## Publicación (solo con tu autorización)

1. Push a `master` del mismo repo (código + estáticos/fotos).
2. Vercel redeploy automático del único proyecto.
3. Contra Neon (misma base), en un one-off seguro:

```bash
python manage.py migrate
python manage.py cargar_finanzas_demostracion --confirmar --semilla 20251130 --permitir-remoto --en-base-compartida --emitir-huella
python manage.py verificar_escenario_presentacion --salida private_data/huella_neon.json
python manage.py verificar_escenario_presentacion --contra private_data/huella_local.json
```

4. En el panel publicado: selector → **Histórico ilustrativo** para la demo; **Comercial** para el uso habitual.
5. Comparar capturas e importes (Inicio ↔ Finanzas, campana, stock).

## Retiro seguro posterior

```bash
python manage.py retirar_escenario_presentacion --confirmar --permitir-remoto
```

Elimina solo marcados de presentación y revierte ajustes `presentacion-stock-*` / `presentacion-cad-*`. No borra ventas ni existencias comerciales ajenas al escenario.

## Notas SQLite ↔ PostgreSQL

- Mismos modelos/migraciones.
- Orden por nombre (variantes/insumos).
- Stock objetivo fijo por nombre (Harina/Azúcar agotados, etc.).
- Totales vía `resumen_finanzas`.
- Preferir seed idempotente; no dump binario SQLite→Neon.
