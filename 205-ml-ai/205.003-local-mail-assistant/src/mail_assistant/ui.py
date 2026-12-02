"""
ui.py
Pantalla tipo chat (Streamlit): pegas el email (o el código, o subes un .sql/.dtsx), eliges la acción
en la barra lateral y copias el resultado.
Arrancar con:  mail-ui      (o: streamlit run src/mail_assistant/ui.py)
"""

import json
import uuid

import pandas as pd
import streamlit as st

from mail_assistant import debug, feedback
from mail_assistant.actions import available_actions, build_prompt, load_system_prompt
from mail_assistant.config import load_settings
from mail_assistant.extractors import read_source
from mail_assistant.llm import OllamaClient, OllamaError, estimate_tokens

LABELS = {
    "traducir": "🌍 Traducir",
    "formalizar": "👔 Formalizar",
    "acortar": "✂️ Acortar",
    "corregir": "✅ Corregir",
    "responder": "↩️ Responder",
    "documentar": "📄 Documentar código",
}
# Acciones sobre código: aceptan archivos y devuelven Markdown (no un email)
CODE_ACTIONS = {"documentar"}
UPLOAD_TYPES = ["sql", "dtsx", "py", "txt", "yml", "yaml", "json", "dax", "m"]
LANGUAGES = ["inglés", "español", "portugués", "italiano", "francés", "alemán", "ruso"]
TONES = ["profesional y cordial", "formal", "cercano", "directo y breve"]

settings = load_settings()
st.set_page_config(page_title="Mail Assistant", page_icon="✉️", layout="centered")


@st.cache_resource(show_spinner=False)
def preload(model: str, num_ctx: int) -> bool:
    """Carga el modelo en RAM al abrir la pantalla, para que el primer email no sea lento."""
    try:
        OllamaClient(settings.host, model, keep_alive=settings.keep_alive, num_ctx=num_ctx).preload()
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
    is_code = action in CODE_ACTIONS
    tono = st.selectbox("Tono", TONES if settings.default_tone in TONES else [settings.default_tone, *TONES],
                        disabled=is_code)
    # Cada acción recuerda su modelo (config.toml → [acciones.<nombre>])
    model = st.text_input("Modelo", value=settings.model_for(action), key=f"model_{action}")
    num_ctx = settings.num_ctx_for(action)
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
    ready = preload(model, num_ctx)
if not ready:
    st.error(st.session_state.get("preload_error", "No se pudo cargar el modelo."))
    st.stop()

# ---------------- Conversación ----------------
if "messages" not in st.session_state:
    st.session_state.messages = []

if not st.session_state.messages:
    if is_code:
        st.info("Pega el código abajo (SQL, procedimiento, Python…) o sube un archivo .sql / .dtsx. "
                "Recibirás la documentación en Markdown, lista para un README o una wiki.")
    else:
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


def render_user(m: dict) -> None:
    st.caption(m["label"])
    lines = m["content"].count("\n") + 1
    if lines > 25:  # el código largo, plegado
        with st.expander(f"Ver texto enviado ({lines} líneas)"):
            st.code(m["content"], language=None)
    else:
        st.text(m["content"])


def render_answer(m: dict) -> None:
    if m["action"] in CODE_ACTIONS:
        with st.container(border=True):
            st.markdown(m["content"])
        c1, c2 = st.columns(2)
        with c1:
            st.download_button("⬇️ Descargar .md", m["content"], file_name=f"{m.get('doc_name', 'documentacion')}.md",
                               mime="text/markdown", key=f"dl_{m['id']}", use_container_width=True)
        with c2:
            with st.popover("📋 Markdown para copiar", use_container_width=True):
                st.code(m["content"], language="markdown")
    else:
        st.code(m["content"], language=None, wrap_lines=True)  # icono de copiar arriba a la derecha
    if m.get("warning"):
        st.warning(m["warning"])
    st.caption(m["stats"])


for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            render_user(m)
            continue
        render_answer(m)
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


def generate(text: str, label: str, doc_name: str = "documentacion") -> None:
    """Envía el texto al modelo, lo muestra según llega y lo guarda en la conversación."""
    user_msg = {"role": "user", "content": text, "label": label}
    st.session_state.messages.append(user_msg)
    with st.chat_message("user"):
        render_user(user_msg)

    prompt = build_prompt(action, text, idioma, tono, settings.signature_name)
    system = load_system_prompt(action)
    needed = estimate_tokens(system + prompt)
    with st.chat_message("assistant"):
        if needed > num_ctx * 0.75:
            st.warning(f"El texto ocupa ~{needed:,} tokens y el contexto es de {num_ctx:,}: puede no caber "
                       "entero o dejar poco sitio para la respuesta. Considera dividirlo.")
        box = st.empty()
        client = OllamaClient(settings.host, model, settings.temperature, keep_alive=settings.keep_alive,
                              think=settings.think, debug=debug_mode, num_ctx=num_ctx)
        out = ""
        try:
            for chunk in client.chat_stream(system, prompt):
                out += chunk
                if action in CODE_ACTIONS:
                    box.markdown(out + " ▌")
                else:
                    box.code(out + " ▌", language=None, wrap_lines=True)
        except OllamaError as e:
            box.error(str(e))
            st.stop()

    warning = None
    if client.was_truncated():
        warning = (f"⚠️ Se llenó el contexto ({num_ctx:,} tokens): el modelo no vio todo el texto o la "
                   "respuesta quedó cortada. Divide el código o sube num_ctx en config.toml.")
    st.session_state.messages.append({
        "role": "assistant", "id": uuid.uuid4().hex[:12], "content": out, "stats": client.stats_line(),
        "action": action, "idioma": idioma, "tono": tono, "model": model, "input": text,
        "prompt_version": feedback.prompt_version(action), "warning": warning, "doc_name": doc_name,
        "debug": {"payload": client.last_payload, "logprobs": client.last_logprobs,
                  "stats": client.last_stats} if debug_mode else None,
    })
    st.rerun()  # vuelve a pintar todo con los botones de valoración


def label_for(extra: str = "") -> str:
    lbl = LABELS.get(action, action)
    if action in ("traducir", "responder"):
        lbl += f" → {idioma}"
    return lbl + (f" · {extra}" if extra else "")


if is_code:
    with st.expander("📎 Subir archivo", expanded=not st.session_state.messages):
        up = st.file_uploader("Archivo de código", type=UPLOAD_TYPES, label_visibility="collapsed")
        if up and st.button(f"📄 Documentar {up.name}", type="primary", use_container_width=True):
            source = read_source(up.name, up.getvalue())
            generate(source, label_for(up.name), doc_name=up.name.rsplit(".", 1)[0])

text = st.chat_input("Pega aquí el código…" if is_code else "Pega aquí el email…")
if text:
    generate(text, label_for())
