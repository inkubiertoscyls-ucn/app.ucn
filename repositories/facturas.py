"""Facturas de compra (`dim_factura`)."""
from __future__ import annotations

from typing import Dict, List, Optional

from repositories.base import BaseRepository


class FacturasRepository(BaseRepository):
    def __init__(self):
        super().__init__("dim_factura")

    def buscar(self, rut_proveedor: str, tipo_documento: str, numero_factura: str) -> Optional[Dict]:
        """Factura ya registrada con ese proveedor, tipo y folio (o None)."""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("rut_proveedor", rut_proveedor)
            .eq("tipo_documento", tipo_documento)
            .eq("numero_factura", numero_factura)
            .limit(1)
            .execute()
        )
        return response.data[0] if response.data else None

    def recientes(self, limite: int = 50) -> List[Dict]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .order("fecha_hora_registro", desc=True)
            .limit(limite)
            .execute()
        )
        return response.data or []
