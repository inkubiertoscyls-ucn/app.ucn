"""Lectura automática de facturas con Google Gemini.

Recibe la foto (o el PDF) de una factura chilena y devuelve sus datos
ordenados: folio, proveedor, fecha, montos y productos. Usa la API REST de
Gemini con `httpx`, que ya es dependencia del proyecto.

La clave se lee de `GEMINI_API_KEY` (.env) o de `st.secrets["gemini"]["api_key"]`.
La clave nunca llega al navegador: la llamada se hace desde el servidor de
Streamlit.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from datetime import datetime, time, timedelta
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

import httpx

from core.tiempo import ZONA_CHILE, ahora_chile

logger = logging.getLogger(__name__)

URL_API = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
# Alias que Google mantiene apuntando al modelo Flash vigente; se puede fijar
# otro con GEMINI_MODEL en el .env.
MODELO_POR_DEFECTO = "gemini-flash-latest"
TIPOS_PERMITIDOS = {"image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"}
TAMANO_MAXIMO = 15 * 1024 * 1024  # bytes
TIEMPO_ESPERA = 90.0  # segundos

INSTRUCCIONES = """Eres un asistente que lee documentos tributarios chilenos de compra
(facturas electrónicas, facturas exentas, boletas o guías de despacho) para
un local de comida y tatuajes en La Serena.

Extrae los datos del documento de la imagen y responde SOLO con el JSON pedido.
Reglas:
- numero_factura: el folio ("N°" en el recuadro rojo de arriba a la derecha). Solo dígitos.
- rut_proveedor y razon_social_proveedor: los del EMISOR (quien vende), no los del cliente.
- fecha_emision: en formato AAAA-MM-DD.
- Montos en pesos chilenos como números, sin "$" ni puntos de miles.
- items: una entrada por cada línea de detalle. cantidad y precio_unitario tal cual
  aparecen; total_linea es el valor de la línea; descuento solo si la línea lo indica.
- Si un dato no se ve o no existe, usa null. No inventes valores.
"""

ESQUEMA = {
    "type": "OBJECT",
    "properties": {
        "tipo_documento": {"type": "STRING", "nullable": True},
        "numero_factura": {"type": "STRING", "nullable": True},
        "rut_proveedor": {"type": "STRING", "nullable": True},
        "razon_social_proveedor": {"type": "STRING", "nullable": True},
        "fecha_emision": {"type": "STRING", "nullable": True},
        "monto_neto": {"type": "NUMBER", "nullable": True},
        "monto_iva": {"type": "NUMBER", "nullable": True},
        "monto_total": {"type": "NUMBER", "nullable": True},
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "codigo": {"type": "STRING", "nullable": True},
                    "descripcion": {"type": "STRING"},
                    "cantidad": {"type": "NUMBER", "nullable": True},
                    "unidad": {"type": "STRING", "nullable": True},
                    "precio_unitario": {"type": "NUMBER", "nullable": True},
                    "descuento": {"type": "NUMBER", "nullable": True},
                    "total_linea": {"type": "NUMBER", "nullable": True},
                },
                "required": ["descripcion"],
            },
        },
    },
    "required": ["numero_factura", "rut_proveedor", "monto_total", "items"],
}


class LectorFacturaError(Exception):
    """Error de lectura con un mensaje apto para mostrar al usuario."""


class LimiteGeminiError(LectorFacturaError):
    """Gemini rechazó la solicitud por un límite de uso."""


def _secreto(seccion: str, campo: str) -> str:
    try:
        import streamlit as st

        return str(st.secrets.get(seccion, {}).get(campo, "") or "")
    except Exception:
        return ""


def clave_gemini() -> str:
    return (os.getenv("GEMINI_API_KEY") or _secreto("gemini", "api_key")).strip()


def clave_gemini_respaldo() -> str:
    return (
        os.getenv("GEMINI_API_KEY_BACKUP") or _secreto("gemini", "backup_api_key")
    ).strip()


def modelo_gemini() -> str:
    return (os.getenv("GEMINI_MODEL") or _secreto("gemini", "model") or MODELO_POR_DEFECTO).strip()


def lectura_disponible() -> bool:
    """Indica si hay una clave configurada para leer facturas con IA."""
    return bool(clave_gemini())


def tipo_archivo(nombre: str, tipo_declarado: Optional[str]) -> str:
    """Tipo MIME del archivo subido (la cámara de Streamlit entrega JPEG)."""
    tipo = (tipo_declarado or "").lower()
    if tipo == "image/jpg":
        tipo = "image/jpeg"
    if tipo in TIPOS_PERMITIDOS:
        return tipo
    extension = (nombre or "").rsplit(".", 1)[-1].lower()
    return {
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
        "webp": "image/webp", "heic": "image/heic", "pdf": "application/pdf",
    }.get(extension, "")


def _cuerpo(contenido: bytes, mime: str) -> Dict[str, Any]:
    return {
        "contents": [{
            "role": "user",
            "parts": [
                {"text": INSTRUCCIONES},
                {"inline_data": {"mime_type": mime, "data": base64.b64encode(contenido).decode("ascii")}},
            ],
        }],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": ESQUEMA,
        },
    }


def _texto_respuesta(respuesta: Dict[str, Any]) -> str:
    candidatos = respuesta.get("candidates") or []
    if not candidatos:
        motivo = (respuesta.get("promptFeedback") or {}).get("blockReason")
        raise LectorFacturaError(
            "La IA no devolvió datos para esta imagen"
            + (f" ({motivo})." if motivo else ".")
            + " Prueba con otra foto o ingresa la factura a mano."
        )
    partes = (candidatos[0].get("content") or {}).get("parts") or []
    texto = "".join(str(p.get("text") or "") for p in partes).strip()
    if not texto:
        raise LectorFacturaError("La IA no pudo leer la factura. Prueba con una foto más nítida.")
    return texto


def _aviso_limite(respuesta: httpx.Response) -> str:
    generico = "Se alcanzó un límite de uso de Gemini. Intenta más tarde o usa «Ingresar a mano»."
    try:
        cuerpo = respuesta.json()
        detalles = cuerpo["error"]["details"]
        cuotas = [
            str(violacion.get("quotaId") or "").casefold()
            for detalle in detalles
            if str(detalle.get("@type") or "").endswith("google.rpc.QuotaFailure")
            for violacion in detalle.get("violations", [])
        ]
    except (ValueError, KeyError, TypeError, AttributeError):
        return generico

    if any("perday" in cuota for cuota in cuotas):
        pacifico = ZoneInfo("America/Los_Angeles")
        manana_pacifico = ahora_chile().astimezone(pacifico).date() + timedelta(days=1)
        reinicio = datetime.combine(manana_pacifico, time.min, pacifico).astimezone(ZONA_CHILE)
        return (
            "Se alcanzó el límite diario de Gemini. La cuota diaria se renueva "
            f"el {reinicio:%d/%m/%Y} a las {reinicio:%H:%M} (hora de Chile continental). "
            "Puedes usar «Ingresar a mano»."
        )
    if any("perminute" in cuota and "token" in cuota for cuota in cuotas):
        return (
            "Se alcanzó el límite de procesamiento por minuto de Gemini. "
            "Espera un momento o usa «Ingresar a mano»."
        )
    if any("perminute" in cuota and "request" in cuota for cuota in cuotas):
        return (
            "Se alcanzó el límite de lecturas por minuto de Gemini. "
            "Espera un momento o usa «Ingresar a mano»."
        )
    return generico


def _solicitar_lectura(
    http: httpx.Client, url: str, cuerpo: Dict[str, Any], clave: str
) -> Dict[str, Any]:
    try:
        respuesta = http.post(
            url, headers={"x-goog-api-key": clave, "Content-Type": "application/json"},
            json=cuerpo,
        )
    except httpx.TimeoutException as exc:
        raise LectorFacturaError("La IA tardó demasiado en responder. Intenta nuevamente.") from exc
    except httpx.HTTPError as exc:
        logger.warning("Gemini sin conexión: %s", type(exc).__name__)
        raise LectorFacturaError("No se pudo conectar con el servicio de IA. Revisa tu conexión.") from exc

    if respuesta.status_code == 429:
        logger.warning("Gemini respondió 429")
        raise LimiteGeminiError(_aviso_limite(respuesta))
    if respuesta.status_code in (401, 403):
        raise LectorFacturaError("La clave de Gemini no es válida o no tiene permiso. Revisa GEMINI_API_KEY.")
    if respuesta.status_code == 404:
        raise LectorFacturaError("El modelo de Gemini configurado no existe. Revisa GEMINI_MODEL en el .env.")
    if respuesta.status_code >= 400:
        logger.warning("Gemini respondió %s", respuesta.status_code)
        if respuesta.status_code == 503:
            raise LectorFacturaError(
                "Gemini no puede atender la solicitud en este momento. "
                "Espere unos minutos o seleccione Ingresar a mano"
            )
        raise LectorFacturaError(
            "El servicio de IA no pudo procesar el archivo. Prueba con otra foto o ingrésala a mano."
        )

    try:
        texto = _texto_respuesta(respuesta.json())
        datos = json.loads(texto)
    except (ValueError, AttributeError, TypeError, IndexError) as exc:
        raise LectorFacturaError("La respuesta de la IA vino incompleta. Intenta nuevamente.") from exc
    if not isinstance(datos, dict):
        raise LectorFacturaError("La respuesta de la IA no tiene el formato esperado.")
    return datos


def leer_factura(
    contenido: bytes,
    mime: str,
    *,
    cliente: Optional[httpx.Client] = None,
) -> Dict[str, Any]:
    """Envía el documento a Gemini y devuelve el JSON leído (sin normalizar)."""
    clave = clave_gemini()
    if not clave:
        raise LectorFacturaError(
            "La lectura con IA no está configurada. Agrega GEMINI_API_KEY en el "
            "archivo .env (ver README) o ingresa la factura a mano."
        )
    if mime not in TIPOS_PERMITIDOS:
        raise LectorFacturaError("Sube una foto (JPG, PNG, WEBP o HEIC) o un PDF de la factura.")
    if not contenido:
        raise LectorFacturaError("El archivo está vacío.")
    if len(contenido) > TAMANO_MAXIMO:
        raise LectorFacturaError("El archivo es muy grande (máximo 15 MB). Prueba con una foto más liviana.")

    url = URL_API.format(modelo=modelo_gemini())
    propio = cliente is None
    http = cliente or httpx.Client(timeout=TIEMPO_ESPERA)
    cuerpo = _cuerpo(contenido, mime)
    try:
        try:
            return _solicitar_lectura(http, url, cuerpo, clave)
        except LimiteGeminiError:
            respaldo = clave_gemini_respaldo()
            if not respaldo or respaldo == clave:
                raise
            logger.info("Reintentando lectura de Gemini con la clave de respaldo")
            return _solicitar_lectura(http, url, cuerpo, respaldo)
    finally:
        if propio:
            http.close()
