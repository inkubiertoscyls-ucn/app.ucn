"""Cámara para fotografiar documentos desde el teléfono.

`st.camera_input` parte siempre con la cámara frontal. Aquí se cambia a la
trasera al abrirla; el botón «Dar vuelta cámara» (estilos en `ui/theme.py`)
permite alternar. Streamlit solo ofrece ese botón en teléfonos y tabletas.
"""
from __future__ import annotations

import streamlit as st

# Pulsa una sola vez el botón de cambio de cada cámara que se abre. La marca
# queda en el contenedor, así no deshace lo que elija después el usuario.
_PARTIR_CON_TRASERA = """
<script>
(function () {
  var intentos = 0;
  (function cambiar() {
    var camara = document.querySelector('[data-testid="stCameraInput"]');
    if (camara && camara.dataset.inkTrasera) return;
    var boton = camara && camara.querySelector(
      '[data-testid="stCameraInputSwitchButton"] button'
    );
    if (boton) { camara.dataset.inkTrasera = "1"; boton.click(); return; }
    // Espera hasta un minuto: el botón aparece al aceptar el permiso.
    if (++intentos < 300) setTimeout(cambiar, 200);
  })();
})();
</script>
"""


def camara_documento(etiqueta: str, *, key: str):
    """Cámara en alta resolución que parte con la trasera en el teléfono."""
    foto = st.camera_input(
        etiqueta,
        key=key,
        resolution="1080p",
        help="Apoya la boleta en una superficie plana y con buena luz.",
    )
    with st.container(key="ink-js-camara"):
        st.html(_PARTIR_CON_TRASERA, unsafe_allow_javascript=True)
    st.caption("En el teléfono, usa «Dar vuelta cámara» para cambiar entre trasera y frontal.")
    return foto
