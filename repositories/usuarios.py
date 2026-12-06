"""
Usuarios repository.
"""
from typing import List, Dict, Optional
from .base import BaseRepository
from core.utils import normalizar_rut, validar_rut
from core.exceptions import InvalidRUTError


class UsuariosRepository(BaseRepository):
    def __init__(self):
        super().__init__("dim_usuario")
    
    def get_by_rut(self, rut: str) -> Optional[Dict]:
        """Get user by RUT (PK)."""
        rut_norm = normalizar_rut(rut)
        if not validar_rut(rut_norm):
            raise InvalidRUTError("RUT inválido")
        return self.get_by_id("rut_usuario", rut_norm)
    
    def get_activos(self) -> List[Dict]:
        """Get active users."""
        return self.get_all({"activo": True})
    
    def get_by_rol(self, rol: str) -> List[Dict]:
        """Get users by role."""
        return self.get_all({"rol": rol})

    def nombres_por_rut(self) -> List[Dict]:
        """Devuelve solo RUT y nombre, sin datos sensibles.

        Se usa para mostrar al responsable de un movimiento en el historial.
        """
        response = (
            self.client.table(self.table_name)
            .select("rut_usuario, nombre_usuario")
            .execute()
        )
        return response.data or []
    
    def ruts_con_historial(self, ruts: List[str]) -> set:
        """RUTs (de la lista) que ya registraron movimientos o importaron ventas.

        Una cuenta con historial no se puede eliminar: sus registros la
        referencian. Se usa para distinguir solicitudes de ingreso pendientes
        de cuentas desactivadas.
        """
        if not ruts:
            return set()
        con_historial = set()
        for tabla, columna in (
            ("hecho_inventario", "rut_usuario"),
            ("hecho_venta_fudo", "importado_por"),
        ):
            try:
                response = (
                    self.client.table(tabla)
                    .select(columna)
                    .in_(columna, list(ruts))
                    .execute()
                )
            except Exception as exc:
                # Una tabla que no existe en este despliegue (p. ej.
                # hecho_venta_fudo) no aporta historial; otros errores sí se
                # propagan para no aprobar/rechazar con datos incompletos.
                if "PGRST205" in str(exc):
                    continue
                raise
            con_historial.update(
                str(fila.get(columna)) for fila in (response.data or [])
            )
        return con_historial

    def editar_cuenta(
        self, *, rut: str, administrador: str, nuevo_rut: str,
        rol_actual: str, rol: str, area: str, clave_hash: Optional[str],
    ) -> Dict:
        respuesta = self.client.rpc(
            "ink_editar_cuenta",
            {
                "p_rut": rut, "p_administrador": administrador, "p_nuevo_rut": nuevo_rut,
                "p_rol_actual": rol_actual, "p_rol": rol, "p_area": area,
                "p_password_hash": clave_hash,
            },
        ).execute()
        return respuesta.data

    def eliminar_cuenta(self, rut: str, autorizado_por: str) -> bool:
        resultado = self.client.rpc(
            "ink_eliminar_cuenta",
            {"p_rut": rut, "p_administrador": autorizado_por},
        ).execute()
        return resultado.data is True

    def es_activo(self, rut: str) -> bool:
        """Check if user is active."""
        usuario = self.get_by_rut(rut)
        if not usuario:
            return False
        return usuario.get("activo", False)
    
    def es_administrador(self, rut: str) -> bool:
        """Check if user is admin."""
        usuario = self.get_by_rut(rut)
        if not usuario:
            return False
        return usuario.get("activo", False) and usuario.get("rol") == "Administrador"
    
    def es_operario(self, rut: str) -> bool:
        """Check if user is operator."""
        usuario = self.get_by_rut(rut)
        if not usuario:
            return False
        return usuario.get("activo", False) and usuario.get("rol") == "Operario"
