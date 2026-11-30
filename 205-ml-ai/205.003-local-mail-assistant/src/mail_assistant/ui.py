"""
ui.py
Pantalla tipo chat (Streamlit): pegas el email, eliges la acción en la barra lateral y copias el resultado.
Arrancar con:  mail-ui      (o: streamlit run src/mail_assistant/ui.py)
"""

import time

import streamlit as st

from mail_assistant.actions import available_actions, build_prompt, load_system_prompt
from mail_assistant.config import load_settings
from mail_assistant.llm import OllamaClient, OllamaError

LABELS = {
    "traducir": "🌍 Traducir",
    "formalizar": "👔 Formalizar",
    "acortar": "✂️ Acortar",
    "corregir": "✅ Corregir",
    "responder": "↩️ Responder",
}
LANGUAGES = ["inglés", "español", "portugués", "italiano", "francés", "alemán", "ruso"]
TONES = ["profesional y cordial", "formal", "cercano", "directo y breve"]

settings = load_settings()
st.set_page_config(page_title="Mail Assistant", page_icon="✉️", layout="centered")


@st.cache_resource(show_spinner=False)
def preload(model: str) -> bool:
    """Carga el modelo en RAM al abrir la pantalla, para que el primer email no sea lento."""
    try:
        OllamaClient(settings.host, model, keep_alive=settings.keep_alive).preload()
        return True
    except OllamaError as e:
        st.session_state["preload_error"] = str(e)
        return False


# ---------------- Barra lateral: opciones ----------------
with st.sidebar:
    st.header("✉️ Mail Assistant")
    # Primero las acciones conocidas en orden de uso; luego cualquier prompt nuevo que añadas
    actions = sorted(available_actions(), key=lambda a: (list(LABELS).index(a) if a in LABELS else 99, a))
    action = st.radio(
        "¿Qué hago con el texto?",
        actions,
        index=actions.index("traducir") if "traducir" in actions else 0,
        format_func=lambda a: LABELS.get(a, a.capitalize()),
    )
    default_lang = settings.default_target_language
    langs = LANGUAGES if default_lang in LANGUAGES else [default_lang, *LANGUAGES]
    idioma = st.selectbox("Idioma de destino", langs, index=langs.index(default_lang),
                          disabled=action not in ("traducir", "responder"))
    tono = st.selectbox("Tono", TONES if settings.default_tone in TONES else [settings.default_tone, *TONES])
    model = st.text_input("Modelo", value=settings.model)
    if st.button("🗑️ Limpiar conversación", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
    st.caption("Todo se procesa en tu portátil: el texto no sale a internet.")

with st.spinner(f"Cargando {model} en memoria (solo la primera vez)…"):
    ready = preload(model)
if not ready:
    st.error(st.session_state.get("preload_error", "No se pudo cargar el modelo."))
    st.stop()

# ---------------- Conversación ----------------
if "messages" not in st.session_state:
    st.session_state.messages = []

if not st.session_state.messages:
    st.info("Pega un email abajo y pulsa Enter. Elige la acción en la barra lateral. "
            "Usa Shift+Enter para saltos de línea si lo escribes a mano.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            st.caption(m["label"])
            st.text(m["content"])
        else:
            st.code(m["content"], language=None, wrap_lines=True)  # icono de copiar arriba a la derecha
            st.caption(m["stats"])

text = st.chat_input("Pega aquí el email…")
if text:
    label = LABELS.get(action, action) + (f" → {idioma}" if action in ("traducir", "responder") else "")
    st.session_state.messages.append({"role": "user", "content": text, "label": label})
    with st.chat_message("user"):
        st.caption(label)
        st.text(text)

    with st.chat_message("assistant"):
        box = st.empty()
        client = OllamaClient(settings.host, model, settings.temperature, keep_alive=settings.keep_alive)
        prompt = build_prompt(action, text, idioma, tono, settings.signature_name)
        out, start = "", time.perf_counter()
        try:
            for chunk in client.chat_stream(load_system_prompt(), prompt):
                out += chunk
                box.code(out + " ▌", language=None, wrap_lines=True)
        except OllamaError as e:
            box.error(str(e))
            st.stop()
        box.code(out, language=None, wrap_lines=True)
        tps = client.tokens_per_second()
        stats = f"{model} · {time.perf_counter() - start:.1f}s" + (f" · {tps:.1f} tokens/s" if tps else "")
        st.caption(stats)
    st.session_state.messages.append({"role": "assistant", "content": out, "stats": stats})
