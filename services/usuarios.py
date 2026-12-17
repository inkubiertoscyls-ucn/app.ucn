"""
Usuarios service - Business logic for users, permissions.
"""
from typing import List, Dict, Optional
from repositories.usuarios import UsuariosRepository
from repositories.base import BaseRepository
from core.areas import resolver_area_id
from core.exceptions import ValidationError, NotFoundError, AuthorizationError, InvalidRUTError, AuthenticationError
from core.utils import es_rut_empresa, normalizar_rut, validar_rut
from core.auth_password import hash_password, verify_password


class UsuariosService:
    def __init__(self):
        self.repo = UsuariosRepository()

    def listar_usuarios(self, solo_activos: bool = False) -> List[Dict]:
        """List users."""
        if solo_activos:
            return self.repo.get_activos()
        return self.repo.get_all()

    def consultar_usuario(self, rut: str) -> Optional[Dict]:
        """Get user by RUT."""
        return self.repo.get_by_rut(rut)

    def registrar_usuario(self, data: Dict, creado_por_rut: str = None) -> Dict:
        """Register new user.

        El registro público solo puede crear Operarios. Las cuentas de
        Operario siempre nacen inactivas y solo un administrador las habilita.
        La creación de Administradores exige un administrador autorizado.
        """
        datos = dict(data)
        self._validar_usuario(datos)
        rut_norm = normalizar_rut(datos["rut_usuario"])
        self._exigir_rut_persona(rut_norm)

        # Password is required for new accounts
        if "password_hash" in datos and "password" not in datos:
            raise ValidationError("No se acepta password_hash directo desde registro público")
        if "password" not in datos or not datos.get("password"):
            raise ValidationError("Contraseña es requerida")

        if datos.get("rol") == "Administrador":
            # Prevent public admin creation.
            if not creado_por_rut:
                raise AuthorizationError("Solo un administrador autorizado puede crear cuentas de Administrador")
            self._administrador_autorizado(creado_por_rut)
            datos.setdefault("activo", True)
        else:
            # Ningún registro público puede autoasignarse otro rol ni activarse.
            datos["rol"] = "Operario"
            datos["activo"] = False

        datos["solicitud_pendiente"] = datos["rol"] == "Operario"

        if self.repo.get_by_rut(rut_norm):
            raise ValidationError("Ya existe un usuario con ese RUT")
        datos["rut_usuario"] = rut_norm

        # Hash password securely
        try:
            datos["password_hash"] = hash_password(datos["password"])
        except ValueError as e:
            raise ValidationError(str(e))
        except Exception:
            raise ValidationError("Error al procesar contraseña")

        # Remove plain password
        datos.pop("password", None)
        # Ensure no direct hash injection
        if "password_hash" not in datos or not datos["password_hash"]:
            raise ValidationError("Error al generar hash de contraseña")

        return self.repo.create(datos)

    def crear_primer_administrador(self, data: Dict) -> Dict:
        """Create first administrator only if no administrator exists. For local bootstrap only."""
        # Check if any administrator exists
        try:
            admins = self.repo.get_by_rol("Administrador")
            if admins and len(admins) > 0:
                raise AuthorizationError("Ya existe un administrador. Use el proceso normal de autorización.")
        except AuthorizationError:
            raise
        except Exception as e:
            raise ValidationError(f"Error al verificar administradores existentes: {e}")

        if not data.get("rut_usuario"):
            raise ValidationError("RUT es requerido")
        if not data.get("nombre_usuario") or not str(data["nombre_usuario"]).strip():
            raise ValidationError("Nombre de usuario es requerido")

        try:
            rut_norm = normalizar_rut(data["rut_usuario"])
            if not validar_rut(rut_norm):
                raise InvalidRUTError("RUT inválido")
        except (InvalidRUTError, ValidationError):
            raise
        except Exception as e:
            raise ValidationError(f"RUT inválido: {e}")

        if "password" not in data or not data.get("password"):
            raise ValidationError("Contraseña es requerida")

        if self.repo.get_by_rut(rut_norm):
            raise ValidationError("Ya existe un usuario con ese RUT")

        user_data = {
            "rut_usuario": rut_norm,
            "nombre_usuario": str(data["nombre_usuario"]).strip(),
            "rol": "Administrador",
            "area_asignada": "Todas",
            "activo": True,
        }

        try:
            user_data["password_hash"] = hash_password(data["password"])
        except ValueError as e:
            raise ValidationError(str(e))
        except Exception:
            raise ValidationError("Error al procesar contraseña")

        if "password_hash" not in user_data or not user_data["password_hash"]:
            raise ValidationError("Error al generar hash de contraseña")

        return self.repo.create(user_data)

    def autenticar(self, rut: str, password: str) -> Dict:
        """Authenticate user with RUT and password."""
        if not rut or not password:
            raise AuthenticationError("Credenciales inválidas")
        try:
            rut_norm = normalizar_rut(rut)
            if not validar_rut(rut_norm):
                raise InvalidRUTError("RUT inválido")
        except (InvalidRUTError, Exception):
            raise AuthenticationError("Credenciales inválidas")

        usuario = self.repo.get_by_rut(rut_norm)
        if not usuario:
            raise AuthenticationError("Credenciales inválidas")

        # La contraseña se verifica ANTES de revelar si la cuenta está
        # inactiva; así un RUT por sí solo no permite saber si existe.
        password_hash = usuario.get("password_hash")
        if not password_hash or not verify_password(password, password_hash):
            raise AuthenticationError("Credenciales inválidas")

        if not usuario.get("activo", False):
            raise AuthenticationError("Cuenta inactiva")

        # Return user info without sensitive data
        usuario_seguro = dict(usuario)
        usuario_seguro.pop("password_hash", None)
        return usuario_seguro


    def modificar_usuario(self, rut: str, data: Dict, modificado_por_rut: str = None) -> Dict:
        """Modify user. Un administrador activo debe autorizar la acción."""
        self._exigir_autorizador(modificado_por_rut)
        rut_norm = normalizar_rut(rut)
        usuario = self.consultar_usuario(rut_norm)
        if not usuario:
            raise NotFoundError("Usuario no encontrado")
        self._administrador_autorizado(modificado_por_rut)
        datos = dict(data)  # no modificar el diccionario de quien llama
        if "password_hash" in datos:
            raise ValidationError("No se acepta password_hash directo")
        if "solicitud_pendiente" in datos:
            raise ValidationError("La solicitud se gestiona desde el flujo de activación")
        if "rol" in datos and datos["rol"] not in ["Administrador", "Operario"]:
            raise ValidationError("Rol inválido. Debe ser 'Administrador' o 'Operario'")
        if "password" in datos:
            try:
                datos["password_hash"] = hash_password(datos.pop("password"))
            except ValueError as e:
                raise ValidationError(str(e))
        return self.repo.update("rut_usuario", rut_norm, datos)

    def editar_cuenta(
        self, rut: str, *, nuevo_rut: str, area_asignada: str,
        password: Optional[str] = None, nuevo_rol: Optional[str] = None,
        autorizado_por: Optional[str] = None,
    ) -> Dict:
        """Actualiza una cuenta y valida rol y área como una sola operación."""
        self._exigir_autorizador(autorizado_por)
        admin = self._administrador_autorizado(autorizado_por)
        rut_actual = normalizar_rut(rut)
        cuenta = self.consultar_usuario(rut_actual)
        if not cuenta:
            raise NotFoundError("Usuario no encontrado")

        rut_destino = normalizar_rut(nuevo_rut)
        if not validar_rut(rut_destino):
            raise InvalidRUTError("RUT inválido")
        if rut_destino != rut_actual:
            self._exigir_rut_persona(rut_destino)
        if rut_destino != rut_actual and self.consultar_usuario(rut_destino):
            raise ValidationError("Ese RUT ya pertenece a otra cuenta")

        rol_actual = cuenta["rol"]
        rol = rol_actual if nuevo_rol is None else nuevo_rol
        if rol not in {"Administrador", "Operario"}:
            raise ValidationError("Selecciona un rol válido")
        rut_admin = normalizar_rut(admin["rut_usuario"])
        if rol != rol_actual:
            if rut_actual == rut_admin:
                raise AuthorizationError("No puedes cambiar el rol de tu propia cuenta")
            if not cuenta.get("activo"):
                raise ValidationError("Activa la cuenta antes de cambiar su rol")

        area = str(area_asignada or "").strip()
        if rol == "Administrador":
            area = "Todas"
        else:
            if not area or area.casefold() == "todas":
                raise ValidationError("Selecciona un área específica para el operario")
            areas = BaseRepository("dim_area").get_all({"activo": True})
            id_area = resolver_area_id(area, areas)
            if id_area is None:
                raise ValidationError("Selecciona un área activa para el operario")
            area = next(fila["nombre_area"] for fila in areas if int(fila["id_area"]) == id_area)

        try:
            clave_hash = hash_password(password) if password else None
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return self.repo.editar_cuenta(
            rut=rut_actual, administrador=rut_admin, nuevo_rut=rut_destino,
            rol_actual=rol_actual, rol=rol, area=area, clave_hash=clave_hash,
        )

    def eliminar_cuenta(self, rut: str, autorizado_por: Optional[str] = None) -> bool:
        """Elimina una cuenta ajena solo si no tiene registros asociados."""
        self._exigir_autorizador(autorizado_por)
        autorizador = self._administrador_autorizado(autorizado_por)
        rut_cuenta = normalizar_rut(rut)
        rut_admin = normalizar_rut(autorizador["rut_usuario"])
        if rut_cuenta == rut_admin:
            raise AuthorizationError("No puedes eliminar tu propia cuenta")
        if not self.consultar_usuario(rut_cuenta):
            raise NotFoundError("Usuario no encontrado")
        if self.repo.ruts_con_historial([rut_cuenta]):
            raise ValidationError("La cuenta tiene historial. Puedes desactivarla para conservar sus registros.")
        if not self.repo.eliminar_cuenta(rut_cuenta, rut_admin):
            raise NotFoundError("Usuario no encontrado")
        return True

    def activar_usuario(self, rut: str, autorizado_por: str = None) -> Dict:
        """Activate user. Un administrador activo debe autorizar la acción."""
        self._exigir_autorizador(autorizado_por)
        rut_norm = normalizar_rut(rut)
        usuario = self.consultar_usuario(rut_norm)
        if not usuario:
            raise NotFoundError("Usuario no encontrado")
        self._administrador_autorizado(autorizado_por)
        if usuario.get("activo", False):
            return usuario
        return self.repo.update(
            "rut_usuario", rut_norm, {"activo": True, "solicitud_pendiente": False}
        )

    def desactivar_usuario(self, rut: str, autorizado_por: str = None) -> Dict:
        """Deactivate user without deleting their history.

        Reglas de seguridad:
        - Solo un administrador activo puede autorizar la desactivación.
        - Un administrador no puede desactivar su propia cuenta.
        - Nunca se puede quedar el sistema sin administradores activos.
        """
        self._exigir_autorizador(autorizado_por)
        rut_norm = normalizar_rut(rut)
        usuario = self.consultar_usuario(rut_norm)
        if not usuario:
            raise NotFoundError("Usuario no encontrado")

        self._administrador_autorizado(autorizado_por)
        if normalizar_rut(autorizado_por) == rut_norm:
            raise AuthorizationError(
                "No puedes desactivar tu propia cuenta. Otro administrador debe hacerlo."
            )

        if usuario.get("activo", False) and usuario.get("rol") == "Administrador":
            administradores = self.repo.get_by_rol("Administrador")
            activos = [admin for admin in administradores if admin.get("activo", False)]
            if len(activos) <= 1:
                raise AuthorizationError(
                    "Debe quedar al menos un administrador activo en el sistema."
                )

        if not usuario.get("activo", False):
            return usuario
        return self.repo.deactivate("rut_usuario", rut_norm)

    def solicitudes_pendientes(self) -> List[Dict]:
        """Solicitudes de registro aún sin aprobar."""
        candidatos = [
            usuario
            for usuario in self.repo.get_by_rol("Operario")
            if not usuario.get("activo", False) and usuario.get("solicitud_pendiente") is True
        ]
        if not candidatos:
            return []
        con_historial = self.repo.ruts_con_historial(
            [str(usuario.get("rut_usuario")) for usuario in candidatos]
        )
        return [
            usuario
            for usuario in candidatos
            if str(usuario.get("rut_usuario")) not in con_historial
        ]

    def rechazar_solicitud(self, rut: str, autorizado_por: str = None) -> bool:
        """Rechaza una solicitud de ingreso eliminando la cuenta pendiente.

        Solo procede con operarios inactivos sin ningún historial, de modo que
        nunca se borran registros de inventario ni ventas. La persona puede
        volver a registrarse si fue un error.
        """
        self._exigir_autorizador(autorizado_por)
        rut_norm = normalizar_rut(rut)
        usuario = self.consultar_usuario(rut_norm)
        if not usuario:
            raise NotFoundError("Usuario no encontrado")
        self._administrador_autorizado(autorizado_por)

        if (
            usuario.get("rol") != "Operario"
            or usuario.get("activo", False)
            or usuario.get("solicitud_pendiente") is not True
        ):
            raise ValidationError(
                "Solo se pueden rechazar solicitudes de operarios pendientes de activación."
            )
        if self.repo.ruts_con_historial([rut_norm]):
            raise ValidationError(
                "La cuenta ya tiene movimientos o ventas registradas; "
                "no es una solicitud pendiente. Mantenla desactivada."
            )
        return self.repo.delete("rut_usuario", rut_norm)

    @staticmethod
    def _exigir_autorizador(rut: Optional[str]) -> None:
        """Rechaza cambios de cuentas que no indiquen qué administrador los autoriza."""
        if not rut:
            raise AuthorizationError(
                "Solo administradores autorizados pueden gestionar usuarios"
            )

    def _administrador_autorizado(self, rut: str) -> Dict:
        """Devuelve el administrador activo o rechaza la operación."""
        try:
            rut_norm = normalizar_rut(rut)
        except InvalidRUTError:
            raise AuthorizationError(
                "Solo administradores autorizados pueden gestionar usuarios"
            )
        autorizador = self.repo.get_by_rut(rut_norm)
        if (
            not autorizador
            or not autorizador.get("activo")
            or autorizador.get("rol") != "Administrador"
        ):
            raise AuthorizationError(
                "Solo administradores autorizados pueden gestionar usuarios"
            )
        return autorizador

    def verificar_permisos(self, rut: str, requiere_admin: bool = False) -> bool:
        """Verify user permissions."""
        usuario = self.consultar_usuario(rut)
        if not usuario:
            return False
        if not usuario.get("activo", False):
            return False
        if requiere_admin:
            return usuario.get("rol") == "Administrador"
        return usuario.get("rol") in ["Administrador", "Operario"]

    def puede_gestionar_usuarios(self, rut: str) -> bool:
        """Check if user can manage users (Admin only)."""
        return self.verificar_permisos(rut, requiere_admin=True)

    def puede_registrar_movimientos(self, rut: str) -> bool:
        """Check if user can register movements."""
        usuario = self.consultar_usuario(rut)
        if not usuario:
            return False
        return usuario.get("activo", False) and usuario.get("rol") in ["Administrador", "Operario"]

    @staticmethod
    def _exigir_rut_persona(rut: str) -> None:
        """Una cuenta identifica a una persona, no a una empresa."""
        if es_rut_empresa(rut):
            raise ValidationError(
                "Ese RUT corresponde a una empresa. Usa el RUT de la persona"
            )

    def _validar_usuario(self, data: Dict) -> None:
        """Validate user data."""
        if not data.get("rut_usuario"):
            raise ValidationError("RUT es requerido")
        try:
            rut_norm = normalizar_rut(data["rut_usuario"])
            if not validar_rut(rut_norm):
                raise InvalidRUTError("RUT inválido")
        except InvalidRUTError:
            raise
        except Exception as e:
            raise ValidationError(f"RUT inválido: {e}")

        if not data.get("nombre_usuario") or not str(data["nombre_usuario"]).strip():
            raise ValidationError("Nombre de usuario es requerido")
        if not data.get("rol"):
            raise ValidationError("Rol es requerido")
        if data["rol"] not in ["Administrador", "Operario"]:
            raise ValidationError("Rol inválido. Debe ser 'Administrador' o 'Operario'")
