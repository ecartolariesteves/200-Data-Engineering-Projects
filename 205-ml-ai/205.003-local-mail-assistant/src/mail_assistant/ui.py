"""
ui.py
Pantalla tipo chat (Streamlit): pegas el email, eliges la acción en la barra lateral y copias el resultado.
Arrancar con:  mail-ui      (o: streamlit run src/mail_assistant/ui.py)
"""

import json
import uuid

import pandas as pd
import streamlit as st

from mail_assistant import debug, feedback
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
    debug_mode = st.toggle("🔍 Modo debug", help="Muestra la petición exacta a Ollama y la seguridad "
                           "del modelo en cada palabra (con sus alternativas).")
    if st.button("🗑️ Limpiar conversación", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
    with st.expander("📊 Mis valoraciones"):
        rows = feedback.summary(feedback.load())
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True)
            st.caption("`prompt` es la huella del prompt: si lo editas, cambia, y ves si mejoró.")
        else:
            st.caption("Aún no hay valoraciones. Usa 👍/👎 debajo de cada respuesta.")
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



def save_feedback(m: dict) -> None:
    """Se llama al pulsar 👍/👎 o al escribir un comentario."""
    rating = st.session_state.get(f"fb_{m['id']}")
    feedback.save({
        "id": m["id"], "rating": rating, "comment": st.session_state.get(f"note_{m['id']}", ""),
        "action": m["action"], "idioma": m["idioma"], "tono": m["tono"], "model": m["model"],
        "prompt_version": m["prompt_version"], "input": m["input"], "output": m["content"],
        "stats": m["stats"],
    })
    st.toast("Valoración guardada 👍" if rating == 1 else "Valoración guardada 👎")


def render_debug(m: dict) -> None:
    d = m["debug"]
    with st.expander("🔍 Debug: qué se envió y cómo eligió cada palabra"):
        tab1, tab2, tab3 = st.tabs(["🎨 Seguridad por palabra", "🤔 Dónde dudó", "📤 Petición enviada"])
        with tab1:
            if d["logprobs"]:
                conf = debug.avg_confidence(d["logprobs"])
                st.caption(f"Seguridad media: {conf:.0%} en {len(d['logprobs'])} tokens")
                st.html(debug.colored_html(d["logprobs"]))
            else:
                st.warning("Ollama no devolvió probabilidades. Actualiza Ollama (≥ 0.12.11).")
        with tab2:
            rows = debug.doubts(d["logprobs"])
            if rows:
                st.caption("Los puntos donde el modelo tuvo más dudas entre varias opciones:")
                st.dataframe(pd.DataFrame(rows), hide_index=True)
            elif d["logprobs"]:
                st.success("Ningún token por debajo del 90 % de seguridad.")
        with tab3:
            payload = d["payload"]
            params = {k: v for k, v in payload.items() if k != "messages"}
            st.markdown("**Parámetros**")
            st.code(json.dumps(params, indent=2, ensure_ascii=False), language="json")
            for msg in payload["messages"]:
                st.markdown(f"**Mensaje `{msg['role']}`**")
                st.code(msg["content"], language=None, wrap_lines=True)
            st.markdown("**Respuesta final de Ollama (métricas)**")
            st.code(json.dumps(d["stats"], indent=2), language="json")


for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            st.caption(m["label"])
            st.text(m["content"])
            continue
        st.code(m["content"], language=None, wrap_lines=True)  # icono de copiar arriba a la derecha
        st.caption(m["stats"])
        c1, c2 = st.columns([1, 4], vertical_alignment="center")
        with c1:
            st.feedback("thumbs", key=f"fb_{m['id']}", on_change=save_feedback, args=(m,))
        with c2:
            if st.session_state.get(f"fb_{m['id']}") is not None:
                st.text_input("Comentario", key=f"note_{m['id']}", on_change=save_feedback, args=(m,),
                              placeholder="¿Qué cambiarías? (opcional, Enter para guardar)",
                              label_visibility="collapsed")
        if m.get("debug"):
            render_debug(m)

text = st.chat_input("Pega aquí el email…")
if text:
    label = LABELS.get(action, action) + (f" → {idioma}" if action in ("traducir", "responder") else "")
    st.session_state.messages.append({"role": "user", "content": text, "label": label})
    with st.chat_message("user"):
        st.caption(label)
        st.text(text)

    with st.chat_message("assistant"):
        box = st.empty()
        client = OllamaClient(settings.host, model, settings.temperature,
                              keep_alive=settings.keep_alive, think=settings.think, debug=debug_mode)
        prompt = build_prompt(action, text, idioma, tono, settings.signature_name)
        out = ""
        try:
            for chunk in client.chat_stream(load_system_prompt(), prompt):
                out += chunk
                box.code(out + " ▌", language=None, wrap_lines=True)
        except OllamaError as e:
            box.error(str(e))
            st.stop()

    st.session_state.messages.append({
        "role": "assistant", "id": uuid.uuid4().hex[:12], "content": out, "stats": client.stats_line(),
        "action": action, "idioma": idioma, "tono": tono, "model": model, "input": text,
        "prompt_version": feedback.prompt_version(action),
        "debug": {"payload": client.last_payload, "logprobs": client.last_logprobs,
                  "stats": client.last_stats} if debug_mode else None,
    })
    st.rerun()  # vuelve a pintar todo con los botones de valoración
