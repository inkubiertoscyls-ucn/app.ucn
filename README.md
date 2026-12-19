# INKubiertos

Sistema de control de inventario y rentabilidad de INKubiertos (Tattoo & food, La Serena, Chile).
Aplicación Streamlit con base de datos en Supabase.

## Objetivo
Registrar entradas, salidas, mermas y ajustes de inventario; calcular el stock por producto y
área desde el historial; y cruzar las ventas exportadas desde FUDO para analizar la rentabilidad.

## Estructura
```
inkubiertos/
├── app.py          # Punto de entrada de Streamlit (enrutador de pantallas)
├── auth/           # Documentación de autenticación
├── components/     # Login y menú lateral
├── config/         # Configuración (.env / secrets de Streamlit)
├── core/           # Reglas puras: RUT, stock, áreas, hora de Chile, límite de login
├── data/           # Capa de datos para la interfaz (permisos, caché, errores en español)
├── db/             # Cliente Supabase, migraciones y verificación de esquema
├── imagenes/       # Imágenes originales (logo y fotografía del local)
├── repositories/   # Acceso a tablas de Supabase
├── scripts/        # Utilidades de línea de comandos
├── services/       # Reglas de negocio (inventario, usuarios, FUDO, importación)
├── static/         # Imágenes optimizadas que sirve Streamlit (generadas)
├── tests/          # Pruebas automatizadas
├── ui/             # Tema visual, formatos y componentes reutilizables
└── views/          # Pantallas de la aplicación
```

## Instalación
1. Crear entorno virtual: `python -m venv .venv`
2. Activarlo:
   - Windows: `.venv\Scripts\activate`
   - Linux/Mac: `source .venv/bin/activate`
3. Instalar dependencias:
   - Solo la app: `pip install -r requirements.txt`
   - App + pruebas: `pip install -r requirements-dev.txt`
4. Copiar `.env.example` a `.env` y completar los valores (o usar `.streamlit/secrets.toml`).
5. Ejecutar: `streamlit run app.py`

## Configuración de Supabase
**Nunca escribir claves en el código.** Usar `.env` o `st.secrets`.

| Variable | Uso |
|---|---|
| `SUPABASE_URL` | URL del proyecto |
| `SUPABASE_KEY` | Clave pública (publishable / anon) |
| `SUPABASE_SERVICE_ROLE_KEY` | Clave secreta. La usa el servidor de Streamlit para conectarse; el navegador nunca la ve |
| `SESSION_TIMEOUT_MINUTES` | Minutos de inactividad antes de cerrar la sesión (por defecto 60) |
| `GEMINI_API_KEY` | Clave de Google Gemini para leer facturas desde una foto (opcional) |
| `GEMINI_API_KEY_BACKUP` | Clave opcional. Se intenta una vez ante HTTP 429. En secretos de Streamlit se configura como `backup_api_key` bajo `[gemini]`. |
| `GEMINI_MODEL` | Modelo de Gemini (opcional, por defecto `gemini-flash-latest`) |

## Facturas de compra
En **Movimientos › Ingresar factura** se registra una compra completa:
1. Se toma una foto (o se sube la imagen o el PDF) de la factura.
2. Gemini lee el folio, el RUT del proveedor, la fecha, el neto, el IVA, el total y cada producto
   con su cantidad y precio. La app revisa que los montos cuadren y sugiere el producto del
   inventario que corresponde a cada línea.
3. El usuario revisa y corrige los datos y guarda: se crea la factura en `dim_factura` y una
   **entrada** de inventario por producto, ligada a ella (`hecho_inventario.id_factura`).

Reglas: el folio es obligatorio y un proveedor no puede repetir el mismo número de factura; el
proveedor debe estar registrado; las cantidades son enteras y el costo unitario es neto (sin IVA).
Sin `GEMINI_API_KEY` la vista funciona igual con ingreso manual. Requiere ejecutar
`db/migrations/009_add_dim_factura.sql` en Supabase.

Con la clave secreta configurada, ejecutar `db/migrations/005_enable_rls.sql` en el SQL Editor
de Supabase para bloquear el acceso de la clave pública a las tablas.

## Base de datos
El esquema está en `db/migrations/`. Las migraciones **no** se ejecutan automáticamente:
revisarlas, ejecutarlas en Supabase SQL Editor y verificar con
`python scripts/verificar_conexion.py`.

### Tablas principales
- `dim_fecha`, `dim_area`, `dim_usuario` (PK `rut_usuario`), `dim_proveedor` (PK `rut_proveedor`),
  `dim_producto`, `dim_tipo_movimiento`, `dim_evento`
- `hecho_inventario` (sin `costo_total`)
- `hecho_venta_fudo` (independiente)

## Imágenes
Los originales están en `imagenes/`. Si se reemplaza el logo o la fotografía, regenerar las
versiones optimizadas con:
```bash
python scripts/generar_imagenes.py
```

## Pruebas
```bash
pytest -v
```
Las pruebas usan datos ficticios y no escriben en Supabase.

## Notas
- **Stock**: se calcula desde `hecho_inventario` con el `factor_stock` de cada tipo de movimiento.
  Las salidas se validan antes y después de registrarse para evitar stock negativo cuando dos
  personas registran a la vez.
- **Fechas**: todas las marcas de tiempo se guardan en hora de Chile (`America/Santiago`).
- **Permisos**: `Administrador` y `Operario`. La sesión se revalida cada minuto contra la base de
  datos y se cierra tras el tiempo de inactividad configurado.
- **Login**: tras 5 intentos fallidos para un mismo RUT se bloquea durante 5 minutos.
- **Rentabilidad por artista**: cada evento guarda la fecha de presentación del artista
  (`fecha_evento`, migración `006_add_fecha_evento.sql`). En *Rentabilidad* se calcula, para
  cada presentación, la ganancia del día (utilidad estimada de las ventas de FUDO de esa fecha
  menos el costo del artista) y la ganancia frente a un día normal (comparada con el promedio
  de los días sin evento).
- **FUDO**: los duplicados se detectan por fecha, total, cantidad y producto; si el archivo trae
  número de venta, ticket, comanda u hora, también se usan para distinguir ventas iguales.
