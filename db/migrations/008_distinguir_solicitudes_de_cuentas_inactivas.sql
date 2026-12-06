BEGIN;
SET LOCAL lock_timeout = '5s';

-- Existing inactive accounts do not reliably indicate a pending registration.
-- Preserve them as inactive and let an administrator activate them explicitly.
ALTER TABLE public.dim_usuario
  ADD COLUMN solicitud_pendiente boolean NOT NULL DEFAULT false;

CREATE FUNCTION public.ink_resguardar_solicitud_usuario()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $fn$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.rol <> 'Operario' OR OLD.activo OR NOT OLD.solicitud_pendiente THEN
      RAISE EXCEPTION USING ERRCODE = '23514',
        MESSAGE = 'Solo se puede eliminar una solicitud de ingreso pendiente.';
    END IF;
    RETURN OLD;
  END IF;

  IF TG_OP = 'INSERT' THEN
    -- Compatibility with the published registration flow during rollout.
    NEW.solicitud_pendiente := NEW.rol = 'Operario' AND NOT NEW.activo;
  ELSE
    -- Once approved, disabling an account cannot turn it into a request.
    NEW.solicitud_pendiente :=
      OLD.solicitud_pendiente AND NOT OLD.activo AND NOT NEW.activo AND NEW.rol = 'Operario';
  END IF;
  RETURN NEW;
END
$fn$;

CREATE TRIGGER ink_resguardar_solicitud_usuario
BEFORE INSERT OR UPDATE OR DELETE ON public.dim_usuario
FOR EACH ROW EXECUTE FUNCTION public.ink_resguardar_solicitud_usuario();

REVOKE ALL ON FUNCTION public.ink_resguardar_solicitud_usuario() FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE VIEW public.vista_solicitudes_pendientes
WITH (security_invoker = true) AS
SELECT u.rut_usuario, u.nombre_usuario, u.rol, u.area_asignada, u.fecha_creacion
FROM public.dim_usuario AS u
WHERE u.rol = 'Operario' AND NOT u.activo AND u.solicitud_pendiente
  AND NOT EXISTS (
    SELECT 1 FROM public.hecho_inventario AS m WHERE m.rut_usuario = u.rut_usuario
  );

REVOKE ALL ON public.vista_solicitudes_pendientes FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.vista_solicitudes_pendientes TO service_role;
COMMIT;
