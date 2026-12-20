"""Reglas puras para facturas de compra.

Normaliza lo que devuelve la lectura automática de una foto (o lo que escribe
el usuario), revisa que los montos cuadren y sugiere qué producto del catálogo
corresponde a cada línea de la factura. No depende de Streamlit ni de Supabase,
así que se puede probar sin conexión.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import Any, Dict, Iterable, List, Optional, Tuple

from core.utils import normalizar_rut, validar_rut

IVA = 0.19
TIPOS_DOCUMENTO = (
    "Factura electrónica",
    "Factura exenta electrónica",
    "Factura",
    "Boleta",
    "Guía de despacho",
)
# Similitud mínima para sugerir un producto del catálogo automáticamente.
UMBRAL_SUGERENCIA = 0.55
# Diferencia que se tolera al cuadrar montos (redondeos de la factura).
TOLERANCIA_PESOS = 10.0
TOLERANCIA_RELATIVA = 0.01


# ── Números, folios y fechas ──────────────────────────────────────────────
def a_numero(valor: Any) -> Optional[float]:
    """Convierte montos escritos al estilo chileno a número.

    Acepta "$ 1.234.567", "1.234,50", "1234.5", 1200 o None.
    """
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = re.sub(r"[^\d,.\-]", "", str(valor))
    if not texto or texto in {"-", ".", ","}:
        return None
    if "," in texto:
        # Coma decimal: los puntos son separadores de miles.
        texto = texto.replace(".", "").replace(",", ".")
    elif texto.count(".") > 1 or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", texto):
        # "1.234.567" o "12.000": puntos de miles.
        texto = texto.replace(".", "")
    try:
        return float(texto)
    except ValueError:
        return None


def normalizar_folio(valor: Any) -> str:
    """Deja solo los dígitos del número de factura, sin ceros a la izquierda."""
    digitos = re.sub(r"\D", "", str(valor or ""))
    digitos = digitos.lstrip("0")
    if not digitos:
        raise ValueError("Ingresa el número de la factura (folio).")
    if len(digitos) > 20:
        raise ValueError("El número de factura es demasiado largo.")
    return digitos


def a_fecha(valor: Any) -> Optional[date]:
    """Lee fechas como 2026-12-10, 10-12-2026, 10/12/2026 o 10.12.2026."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    for formato in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    return None


def rut_valido(valor: Any) -> Optional[str]:
    """RUT normalizado (sin puntos ni guion) si es válido; si no, None."""
    try:
        rut = normalizar_rut(str(valor or ""))
    except Exception:
        return None
    return rut if validar_rut(rut) else None


# ── Lectura ───────────────────────────────────────────────────────────────
def _texto(valor: Any) -> str:
    return re.sub(r"\s+", " ", str(valor or "")).strip()


def normalizar_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Limpia una línea de la factura y completa el costo unitario si falta."""
    cantidad = a_numero(item.get("cantidad"))
    precio = a_numero(item.get("precio_unitario"))
    total = a_numero(item.get("total_linea"))
    descuento = a_numero(item.get("descuento")) or 0.0
    if precio is None and total is not None and cantidad:
        precio = (total + descuento) / cantidad
    if total is None and precio is not None and cantidad is not None:
        total = precio * cantidad - descuento
    if cantidad is None and precio and total is not None:
        cantidad = (total + descuento) / precio
    return {
        "descripcion": _texto(item.get("descripcion")) or "Sin descripción",
        "codigo": _texto(item.get("codigo")),
        "unidad": _texto(item.get("unidad")),
        "cantidad": cantidad,
        "precio_unitario": precio,
        "descuento": descuento,
        "total_linea": total,
    }


def normalizar_lectura(datos: Dict[str, Any]) -> Dict[str, Any]:
    """Convierte la respuesta de la lectura en datos listos para el formulario.

    Nunca lanza error por datos raros: lo que no se entiende queda vacío y se
    explica en `advertencias`, para que el usuario lo corrija antes de guardar.
    """
    datos = datos or {}
    advertencias: List[str] = []

    folio = ""
    try:
        folio = normalizar_folio(datos.get("numero_factura"))
    except ValueError:
        advertencias.append("No se pudo leer el número de factura: escríbelo a mano.")

    rut_leido = _texto(datos.get("rut_proveedor"))
    rut = rut_valido(rut_leido)
    if rut_leido and not rut:
        advertencias.append(
            f"El RUT del proveedor leído ({rut_leido}) no es válido: revísalo."
        )
    elif not rut_leido:
        advertencias.append("No se pudo leer el RUT del proveedor.")

    fecha = a_fecha(datos.get("fecha_emision"))
    if datos.get("fecha_emision") and fecha is None:
        advertencias.append("No se pudo entender la fecha de emisión: revísala.")

    tipo = _texto(datos.get("tipo_documento"))
    tipo = next(
        (t for t in TIPOS_DOCUMENTO if _clave(t) == _clave(tipo)),
        "Factura electrónica",
    )

    items = [normalizar_item(i) for i in (datos.get("items") or []) if isinstance(i, dict)]
    if not items:
        advertencias.append("No se encontraron productos en la factura: agrégalos a mano.")
    for item in items:
        cantidad = item["cantidad"]
        if cantidad is not None and not float(cantidad).is_integer():
            advertencias.append(
                f"«{item['descripcion']}» tiene una cantidad con decimales "
                f"({cantidad:g}); el inventario solo acepta cantidades enteras."
            )

    neto = a_numero(datos.get("monto_neto"))
    iva = a_numero(datos.get("monto_iva"))
    total = a_numero(datos.get("monto_total"))
    advertencias.extend(revisar_totales(items, neto, iva, total, tipo))
    subtotales = [item["total_linea"] for item in items]
    factor = 1.0
    if (
        neto and iva and total is not None and subtotales
        and all(valor is not None for valor in subtotales)
        and _cuadra(sum(subtotales), neto)
        and not _cuadra(sum(subtotales), total)
        and _cuadra(neto * IVA, iva)
        and _cuadra(neto + iva, total)
        and "exenta" not in _clave(tipo)
    ):
        factor = (neto + iva) / neto
    for item in items:
        cantidad = item["cantidad"]
        subtotal = item["total_linea"]
        item["costo_unitario_pagado"] = (
            subtotal * factor / cantidad if subtotal is not None and cantidad
            else item["precio_unitario"]
        )


    return {
        "numero_factura": folio,
        "tipo_documento": tipo,
        "rut_proveedor": rut,
        "rut_proveedor_leido": rut_leido,
        "razon_social": _texto(datos.get("razon_social_proveedor")),
        "fecha_emision": fecha,
        "monto_neto": neto,
        "monto_iva": iva,
        "monto_total": total,
        "items": items,
        "advertencias": advertencias,
    }


# ── Montos ────────────────────────────────────────────────────────────────
def _cuadra(a: float, b: float) -> bool:
    return abs(a - b) <= max(TOLERANCIA_PESOS, abs(b) * TOLERANCIA_RELATIVA)


def revisar_totales(
    items: Iterable[Dict[str, Any]],
    neto: Optional[float],
    iva: Optional[float],
    total: Optional[float],
    tipo_documento: str = "Factura electrónica",
) -> List[str]:
    """Avisos cuando los montos de la factura no cuadran entre sí."""
    avisos: List[str] = []
    lineas = [i.get("total_linea") for i in items]
    suma = sum(float(x) for x in lineas if x is not None)
    exenta = "exenta" in _clave(tipo_documento)

    referencias = [importe for importe in (neto, total) if importe is not None]
    if (
        referencias and lineas and all(x is not None for x in lineas)
        and not any(_cuadra(suma, importe) for importe in referencias)
    ):
        avisos.append(
            f"La suma de los productos (${suma:,.0f}) no cuadra con los montos del "
            "documento. Revisa si falta una línea o si hay descuentos o impuestos adicionales."
            .replace(",", ".")
        )
    if not exenta and neto is not None and iva is not None and not _cuadra(neto * IVA, iva):
        avisos.append(
            f"El IVA (${iva:,.0f}) no es el 19 % del neto (${neto:,.0f}).".replace(",", ".")
        )
    if neto is not None and total is not None:
        esperado = neto + (iva or 0.0)
        if not _cuadra(esperado, total):
            avisos.append(
                f"El total (${total:,.0f}) no es igual a neto + IVA (${esperado:,.0f}). "
                "Puede tener impuestos adicionales; revísalo.".replace(",", ".")
            )
    if total is None:
        avisos.append("No se pudo leer el monto total.")
    return avisos


# ── Productos del catálogo ────────────────────────────────────────────────
def _clave(texto: Any) -> str:
    """Texto sin tildes, en minúsculas y sin signos, para comparar nombres."""
    sin_tildes = unicodedata.normalize("NFKD", str(texto or ""))
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", sin_tildes.lower()).strip()


def similitud(a: str, b: str) -> float:
    """Parecido entre dos nombres (0 a 1), tolerante al orden de las palabras."""
    ka, kb = _clave(a), _clave(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    directa = SequenceMatcher(None, ka, kb).ratio()
    pa, pb = set(ka.split()), set(kb.split())
    comunes = len(pa & pb) / max(1, min(len(pa), len(pb)))
    contenida = 0.9 if (ka in kb or kb in ka) else 0.0
    return max(directa, comunes * 0.95, contenida)


def sugerir_producto(
    descripcion: str,
    productos: Iterable[Dict[str, Any]],
    umbral: float = UMBRAL_SUGERENCIA,
) -> Tuple[Optional[int], float]:
    """Producto del catálogo que mejor coincide con la línea de la factura."""
    mejor_id: Optional[int] = None
    mejor = 0.0
    for producto in productos:
        puntaje = similitud(descripcion, producto.get("nombre_producto") or "")
        if puntaje > mejor:
            try:
                mejor_id, mejor = int(producto.get("id_producto")), puntaje
            except (TypeError, ValueError):
                continue
    return (mejor_id, mejor) if mejor >= umbral else (None, mejor)


def agrupar_lineas(lineas: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Une las líneas del mismo producto (suma cantidades, costo promedio).

    Así una factura con el mismo producto en dos líneas genera un solo
    movimiento de entrada por producto.
    """
    grupos: Dict[int, Dict[str, Any]] = {}
    for linea in lineas:
        id_producto = int(linea["id_producto"])
        cantidad = float(linea["cantidad"])
        costo = float(linea["costo_unitario"])
        if id_producto not in grupos:
            grupos[id_producto] = {"id_producto": id_producto, "cantidad": 0.0, "_valor": 0.0}
        grupos[id_producto]["cantidad"] += cantidad
        grupos[id_producto]["_valor"] += cantidad * costo
    resultado = []
    for grupo in grupos.values():
        cantidad = grupo["cantidad"]
        resultado.append({
            "id_producto": grupo["id_producto"],
            "cantidad": cantidad,
            "costo_unitario": round(grupo["_valor"] / cantidad, 2) if cantidad else 0.0,
        })
    return resultado
