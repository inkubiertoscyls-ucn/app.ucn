"""Reglas puras de proveedores: tipos permitidos y formato de contacto."""
from __future__ import annotations

import re
from typing import Optional

TIPOS_PROVEEDOR = (
    "Abarrotes",
    "Aseo",
    "Bebidas",
    "Carnes",
    "Frutas y verduras",
    "Insumos",
    "Lácteos",
    "Licores",
    "Panadería",
    "Pescados y mariscos",
    "Servicios",
    "Otro",
)


def telefono_normalizado(contacto: object) -> Optional[str]:
    """Dígitos del teléfono sin prefijo 56, o None si no es solo un teléfono.

    El contacto también puede ser un nombre o un correo: esos valores no se
    interpretan como teléfono.
    """
    texto = str(contacto or "").strip()
    if not texto or not re.fullmatch(r"[\d\s+().-]+", texto):
        return None
    digitos = re.sub(r"\D", "", texto)
    if len(digitos) == 11 and digitos.startswith("56"):
        digitos = digitos[2:]
    return digitos


def error_contacto(contacto: object) -> Optional[str]:
    """Explica por qué un teléfono no sirve; None si el contacto es aceptable."""
    digitos = telefono_normalizado(contacto)
    if digitos is None:
        return None
    extranjero = str(contacto).strip().startswith("+") and not re.sub(
        r"\D", "", str(contacto)
    ).startswith("56")
    if not extranjero and len(digitos) != 9:
        return (
            "El teléfono debe tener 9 dígitos, por ejemplo +56 9 8765 4321"
        )
    cuerpo = digitos[-8:]
    if len(set(cuerpo)) == 1 or cuerpo in "01234567890" or cuerpo in "09876543210":
        return "El teléfono parece de relleno. Ingresa uno real o deja el campo vacío"
    return None
