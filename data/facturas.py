"""Registro de facturas de compra y sus entradas de inventario.

Una factura se guarda una vez en `dim_factura` y cada producto que trae se
registra como movimiento de **entrada** ligado a ella (`hecho_inventario.id_factura`),
usando el mismo `registrar_movimiento` que el registro manual: mismas
validaciones de rol, área, producto y costo.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Optional

from core.exceptions import AuthorizationError, DuplicateError
from core.facturas import TIPOS_DOCUMENTO, agrupar_lineas, normalizar_folio, rut_valido
from core.tiempo import ahora_chile
from core.utils import formatear_rut
from data.cache import limpiar_cache
from data.catalogos import listar_areas, listar_proveedores, listar_tipos_movimiento
from data.errors import DUPLICADO, ESQUEMA, VALIDACION, ErrorDatos, como_error
from data.movimientos import _area_de_registro, _normalizar, registrar_movimiento
from data.permisos import exigir_sesion
from repositories.facturas import FacturasRepository

MENSAJE_MIGRACION = (
    "Falta crear la tabla de facturas en la base de datos. El administrador debe "
    "ejecutar db/migrations/009_add_dim_factura.sql en Supabase."
)


def _error_datos(exc: BaseException) -> ErrorDatos:
    error = exc if isinstance(exc, ErrorDatos) else como_error(exc)
    if error.tipo == ESQUEMA:
        return ErrorDatos(MENSAJE_MIGRACION, tipo=ESQUEMA, causa=exc)
    return error


def _tipo_entrada() -> Dict[str, Any]:
    for tipo in listar_tipos_movimiento():
        if _normalizar(tipo.get("tipo_movimiento")) == "entrada":
            return tipo
    raise ErrorDatos(
        "No existe el tipo de movimiento «Entrada» activo en el catálogo.",
        tipo=VALIDACION,
    )


def _monto(valor: Any, nombre: str, obligatorio: bool = False) -> Optional[float]:
    if valor is None or valor == "":
        if obligatorio:
            raise ErrorDatos(f"Ingresa el {nombre} de la factura.", tipo=VALIDACION)
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ErrorDatos(f"El {nombre} debe ser un número.", tipo=VALIDACION)
    if numero < 0:
        raise ErrorDatos(f"El {nombre} no puede ser negativo.", tipo=VALIDACION)
    return numero


def _lineas_validas(lineas: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    validas = []
    for n, linea in enumerate(lineas, start=1):
        if linea.get("id_producto") is None:
            continue  # línea marcada como «No ingresar»
        try:
            cantidad = float(linea.get("cantidad"))
            costo = float(linea.get("costo_unitario"))
        except (TypeError, ValueError):
            raise ErrorDatos(f"La línea {n} necesita cantidad y costo unitario.", tipo=VALIDACION)
        if cantidad <= 0 or not cantidad.is_integer():
            raise ErrorDatos(
                f"La cantidad de la línea {n} debe ser un entero mayor que cero.",
                tipo=VALIDACION,
            )
        if costo < 0:
            raise ErrorDatos(f"El costo unitario de la línea {n} no puede ser negativo.", tipo=VALIDACION)
        validas.append({"id_producto": int(linea["id_producto"]), "cantidad": cantidad, "costo_unitario": costo})
    if not validas:
        raise ErrorDatos(
            "Elige al menos un producto del inventario para ingresar con la factura.",
            tipo=VALIDACION,
        )
    return agrupar_lineas(validas)


def factura_existente(rut_proveedor: Any, tipo_documento: str, numero_factura: Any) -> Optional[Dict[str, Any]]:
    """Factura ya registrada con el mismo proveedor, tipo y folio (o None)."""
    rut = rut_valido(rut_proveedor)
    try:
        folio = normalizar_folio(numero_factura)
    except ValueError:
        return None
    if not rut:
        return None
    try:
        return FacturasRepository().buscar(rut, tipo_documento, folio)
    except Exception as exc:
        raise _error_datos(exc) from exc


def registrar_factura(
    *,
    rut_proveedor: Any,
    numero_factura: Any,
    tipo_documento: str,
    fecha_emision: date,
    monto_neto: Any,
    monto_iva: Any,
    monto_total: Any,
    lineas: Iterable[Dict[str, Any]],
    id_area: Optional[int] = None,
    leida_con_ia: bool = False,
    datos_lectura: Optional[Dict[str, Any]] = None,
    usuario: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Guarda la factura y registra una entrada por cada producto.

    Valida todo antes de escribir. Si una entrada falla a mitad de camino, las
    ya guardadas se mantienen (no se borran movimientos confirmados) y el error
    indica cuáles faltaron.
    """
    actual = exigir_sesion(usuario)
    rut_usuario = str(actual.get("rut_usuario") or "").strip()
    if not rut_usuario:
        raise AuthorizationError("Tu sesión no tiene un usuario válido. Vuelve a iniciar sesión.")

    # ── Validaciones (antes de escribir nada) ──────────────────────────────
    try:
        folio = normalizar_folio(numero_factura)
    except ValueError as exc:
        raise ErrorDatos(str(exc), tipo=VALIDACION) from exc
    if tipo_documento not in TIPOS_DOCUMENTO:
        raise ErrorDatos("Elige el tipo de documento.", tipo=VALIDACION)
    if not isinstance(fecha_emision, date):
        raise ErrorDatos("Ingresa la fecha de emisión de la factura.", tipo=VALIDACION)
    if fecha_emision > ahora_chile().date():
        raise ErrorDatos("La fecha de emisión no puede ser futura.", tipo=VALIDACION)

    rut = rut_valido(rut_proveedor)
    if not rut:
        raise ErrorDatos("Elige el proveedor de la factura.", tipo=VALIDACION)
    try:
        proveedores = listar_proveedores()
        areas = listar_areas()
        tipo = _tipo_entrada()
    except ErrorDatos:
        raise
    except Exception as exc:
        raise _error_datos(exc) from exc
    proveedor = next((p for p in proveedores if rut_valido(p.get("rut_proveedor")) == rut), None)
    if proveedor is None:
        raise ErrorDatos(
            f"El proveedor {formatear_rut(rut)} no está registrado. Créalo en "
            "Administración › Proveedores y vuelve a intentar.",
            tipo=VALIDACION,
        )
    rut_db = str(proveedor["rut_proveedor"])

    area, nombre_area = _area_de_registro(id_area, actual, areas)
    neto = _monto(monto_neto, "monto neto")
    iva = _monto(monto_iva, "IVA")
    total = _monto(monto_total, "monto total", obligatorio=True)
    lineas_ok = _lineas_validas(lineas)

    if factura_existente(rut_db, tipo_documento, folio):
        raise ErrorDatos(
            f"La {tipo_documento.lower()} N° {folio} de {proveedor.get('nombre_proveedor') or formatear_rut(rut)} "
            "ya está registrada. No se puede ingresar dos veces.",
            tipo=DUPLICADO,
        )

    # ── Escritura ──────────────────────────────────────────────────────────
    datos_factura = {
        "rut_proveedor": rut_db,
        "numero_factura": folio,
        "tipo_documento": tipo_documento,
        "fecha_emision": fecha_emision.isoformat(),
        "monto_total": total,
        "leida_con_ia": bool(leida_con_ia),
        "rut_usuario": rut_usuario,
    }
    if neto is not None:
        datos_factura["monto_neto"] = neto
    if iva is not None:
        datos_factura["monto_iva"] = iva
    if datos_lectura:
        datos_factura["datos_lectura"] = datos_lectura

    repo = FacturasRepository()
    try:
        factura = repo.create(datos_factura)
    except DuplicateError as exc:
        raise ErrorDatos(
            f"La factura N° {folio} de este proveedor ya está registrada.",
            tipo=DUPLICADO,
        ) from exc
    except Exception as exc:
        raise _error_datos(exc) from exc
    id_factura = int(factura["id_factura"])

    registrados: List[Dict[str, Any]] = []
    fecha_hora = datetime.combine(
        ahora_chile().date(), ahora_chile().time().replace(second=0, microsecond=0)
    ).isoformat(timespec="seconds")
    for linea in lineas_ok:
        try:
            registrados.append(registrar_movimiento(
                id_producto=linea["id_producto"],
                id_tipo_movimiento=int(tipo["id_tipo_movimiento"]),
                cantidad=int(linea["cantidad"]),
                id_area=area,
                costo_unitario=linea["costo_unitario"],
                observacion=f"{tipo_documento} N° {folio}",
                fecha_hora_movimiento=fecha_hora,
                rut_proveedor=rut_db,
                id_factura=id_factura,
                usuario=actual,
            ))
        except Exception as exc:
            error = _error_datos(exc)
            if not registrados:
                # Nada quedó ligado a la factura: se elimina para poder reintentar.
                try:
                    repo.delete("id_factura", id_factura)
                except Exception:
                    pass
                raise error from exc
            faltan = len(lineas_ok) - len(registrados)
            raise ErrorDatos(
                f"Se guardó la factura N° {folio} con {len(registrados)} producto(s), pero "
                f"falló el ingreso de {faltan}: {error.mensaje} Regístralos desde "
                "«Registrar movimiento manual» indicando la factura en observaciones.",
                tipo=error.tipo,
            ) from exc

    limpiar_cache()
    return {
        "id_factura": id_factura,
        "numero_factura": folio,
        "tipo_documento": tipo_documento,
        "proveedor": str(proveedor.get("nombre_proveedor") or formatear_rut(rut)),
        "area": nombre_area,
        "monto_total": total,
        "movimientos": registrados,
    }
