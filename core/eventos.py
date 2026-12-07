"""Catálogo de tipos de evento, sin acceso a datos.

`dim_evento.tipo_evento` tiene en Supabase la restricción
`dim_evento_tipo_evento_check`, que solo acepta estos valores exactos
(con tildes y mayúsculas). Si se cambia la restricción en la base, hay que
actualizar esta lista.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from typing import Dict, Iterable, Optional

TIPOS_EVENTO = (
    "Música en Vivo",
    "Stand-up Comedy",
    "Noche Temática",
    "Jornada Normal",
    "Otro tipo",
)


def tipos_evento_texto() -> str:
    """Lista legible de los tipos permitidos: 'A, B, ... o E'."""
    return ", ".join(TIPOS_EVENTO[:-1]) + " o " + TIPOS_EVENTO[-1]


# ── Artistas ────────────────────────────────────────────────────────────────
# El artista se guarda como texto en `dim_evento.nombre_artista`. Para que un
# mismo artista que vuelve varias veces quede correlacionado, dos nombres se
# consideran el mismo artista si coinciden sin importar mayúsculas, tildes ni
# espacios sobrantes ("Juan  Pérez", "juan perez" y "JUAN PEREZ").


def limpiar_artista(nombre: object) -> str:
    """Quita espacios al inicio/fin y colapsa los espacios internos."""
    return " ".join(str(nombre or "").split())


def clave_artista(nombre: object) -> str:
    """Clave de comparación: minúsculas, sin tildes y sin espacios extra."""
    texto = unicodedata.normalize("NFKD", limpiar_artista(nombre))
    sin_tildes = "".join(c for c in texto if not unicodedata.combining(c))
    return sin_tildes.casefold()


def nombres_canonicos_artista(nombres: Iterable[object]) -> Dict[str, str]:
    """Mapa clave → forma de escribir el artista más usada.

    Ante empate gana la primera forma encontrada. Los nombres vacíos se
    ignoran.
    """
    conteo: Dict[str, Counter] = {}
    orden: Dict[str, Dict[str, int]] = {}
    for nombre in nombres:
        limpio = limpiar_artista(nombre)
        if not limpio:
            continue
        clave = clave_artista(limpio)
        conteo.setdefault(clave, Counter())[limpio] += 1
        orden.setdefault(clave, {}).setdefault(limpio, len(orden[clave]))
    return {
        clave: min(
            formas,
            key=lambda forma: (-formas[forma], orden[clave][forma]),
        )
        for clave, formas in conteo.items()
    }


def resolver_artista(
    nombre: object, existentes: Iterable[object]
) -> Optional[str]:
    """Devuelve el nombre ya registrado del artista, o el nombre limpio.

    Así un artista que vuelve no se guarda como una persona distinta solo por
    escribirlo con otras mayúsculas, tildes o espacios.
    """
    limpio = limpiar_artista(nombre)
    if not limpio:
        return ""
    return nombres_canonicos_artista(existentes).get(clave_artista(limpio), limpio)
