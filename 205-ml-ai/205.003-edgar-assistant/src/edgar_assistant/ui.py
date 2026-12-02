"""
ui.py
Edgar Assistant: pantalla tipo chat (Streamlit) con dos espacios de trabajo.
  - Emails: pegas un email, eliges qué hacer (traducir, formalizar…) y copias el resultado.
  - Código: pegas código o subes un .sql/.dtsx y recibes la documentación en Markdown.
Arrancar con:  edgar-ui   ·   como app de escritorio: edgar-app (ver README → Instalar como app)
"""

import json
import os
import threading
import uuid

import pandas as pd
import streamlit as st

from edgar_assistant import debug, feedback
from edgar_assistant.actions import available_actions, build_prompt, load_system_prompt
from edgar_assistant.config import PROJECT_ROOT, load_settings
from edgar_assistant.extractors import read_source
from edgar_assistant.llm import OllamaClient, OllamaError, estimate_tokens

LABELS = {
    "traducir": "Traducir",
    "formalizar": "Formalizar",
    "acortar": "Acortar",
    "corregir": "Corregir",
    "responder": "Responder",
    "documentar": "Documentar",
}
# Acciones sobre código: aceptan archivos y devuelven Markdown (no un email)
CODE_ACTIONS = {"documentar"}
WORKSPACES = {"emails": ":material/mail: Emails", "codigo": ":material/code: Código"}
AVATARS = {"user": ":material/person:", "emails": ":material/edit_note:", "codigo": ":material/description:"}
UPLOAD_TYPES = ["sql", "dtsx", "py", "txt", "yml", "yaml", "json", "dax", "m"]
LANGUAGES = ["inglés", "español", "portugués", "italiano", "francés", "alemán", "ruso"]
TONES = ["profesional y cordial", "formal", "cercano", "directo y breve"]
TRANSLATING = ("traducir", "responder")

settings = load_settings()
st.set_page_config(page_title="Edgar Assistant", page_icon=str(PROJECT_ROOT / "assets" / "icon.png"),
                   layout="centered")


def load_css() -> None:
    css = (PROJECT_ROOT / "assets" / "style.css").read_text(encoding="utf-8")
    st.html(f"<style>{css}</style>")


@st.cache_resource(show_spinner=False)
def preload(model: str, num_ctx: int) -> bool:
    """Carga el modelo en RAM al abrir la pantalla, para que la primera petición no sea lenta."""
    try:
        OllamaClient(settings.host, model, keep_alive=settings.keep_alive, num_ctx=num_ctx).preload()
        return True
    except OllamaError as e:
        st.session_state["preload_error"] = str(e)
        return False


def ordered(actions: list[str]) -> list[str]:
    """Primero las acciones conocidas en orden de uso; luego cualquier prompt nuevo que añadas."""
    return sorted(actions, key=lambda a: (list(LABELS).index(a) if a in LABELS else 99, a))


def pick(options: list[str], key: str) -> str:
    """Pills que no se pueden dejar vacías: si deseleccionas, vuelve a la última elegida."""
    last = st.session_state.get(f"{key}_last", options[0])
    if len(options) == 1:
        return options[0]
    choice = st.pills("Acción", options, default=last if last in options else options[0],
                      format_func=lambda a: LABELS.get(a, a.capitalize()), key=key,
                      label_visibility="collapsed")
    choice = choice or last
    st.session_state[f"{key}_last"] = choice
    return choice


def shutdown() -> None:
    st.session_state["closing"] = True
    threading.Timer(1.0, os._exit, args=(0,)).start()  # deja que el mensaje llegue al navegador


load_css()
if st.session_state.get("closing"):
    st.html('<div class="ea-closed"><h1>Edgar Assistant se ha cerrado</h1>'
            "<p>Ya puedes cerrar esta ventana. Para volver, abre el acceso directo.</p></div>")
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []

# ---------------- Cabecera: espacio de trabajo y acción ----------------
all_actions = ordered(available_actions())
email_actions = [a for a in all_actions if a not in CODE_ACTIONS]
code_actions = [a for a in all_actions if a in CODE_ACTIONS]

header = st.container()
with header:
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    with left:
        st.html('<h1 class="ea-wordmark">Edgar <span>Assistant</span></h1>')
    with right:
        status_slot = st.empty()

    workspace = st.segmented_control("Espacio de trabajo", list(WORKSPACES), format_func=WORKSPACES.get,
                                     default="emails", key="workspace", label_visibility="collapsed") \
        or "emails"
    is_code = workspace == "codigo"
    action = pick(code_actions if is_code else email_actions, key=f"action_{workspace}")

    idioma, tono = settings.default_target_language, settings.default_tone
    if not is_code:
        langs = LANGUAGES if idioma in LANGUAGES else [idioma, *LANGUAGES]
        tones = TONES if tono in TONES else [tono, *TONES]
        c1, c2 = st.columns(2)
        with c1:
            idioma = st.selectbox("Idioma de destino", langs, index=langs.index(idioma),
                                  disabled=action not in TRANSLATING,
                                  help="Solo para Traducir y Responder.")
        with c2:
            tono = st.selectbox("Tono", tones, index=tones.index(tono))

# ---------------- Barra lateral: ajustes ----------------
with st.sidebar:
    st.subheader("Ajustes")
    # Cada acción recuerda su modelo (config.toml → [acciones.<nombre>])
    model = st.text_input("Modelo", value=settings.model_for(action), key=f"model_{action}",
                          help="Cualquier modelo descargado con `ollama pull`.")
    num_ctx = settings.num_ctx_for(action)
    debug_mode = st.toggle("Modo debug", help="Muestra la petición exacta a Ollama y la seguridad "
                           "del modelo en cada palabra, con sus alternativas.")
    if st.button("Vaciar esta conversación", icon=":material/delete_sweep:", use_container_width=True):
        st.session_state.messages = [m for m in st.session_state.messages if m["ws"] != workspace]
        st.rerun()

    st.subheader("Mis valoraciones")
    rows = feedback.summary(feedback.load())
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True)
        st.caption("`prompt` cambia cuando editas un prompt: así ves si la edición mejoró las notas.")
    else:
        st.caption("Aún no hay valoraciones. Usa 👍 o 👎 debajo de cada respuesta.")

    st.divider()
    st.caption("Todo se procesa en este portátil. Ni los emails ni el código salen a internet.")
    st.button("Cerrar Edgar Assistant", icon=":material/power_settings_new:", on_click=shutdown,
              use_container_width=True, help="Detiene la aplicación y libera la memoria.")

with st.spinner(f"Cargando {model} en memoria…"):
    ready = preload(model, num_ctx)
status_slot.html(
    f'<p class="ea-status {"ok" if ready else "down"}"><span></span>{model}<br>'
    f'<small>{"en este portátil" if ready else "sin conexión con Ollama"}</small></p>')
if not ready:
    st.error(st.session_state.get("preload_error", "No se pudo cargar el modelo.") +
             "\n\nComprueba que Ollama está abierto (icono de la llama en la bandeja) y vuelve a cargar la página.")
    st.stop()


# ---------------- Conversación ----------------
def save_feedback(m: dict) -> None:
    """Se llama al pulsar 👍/👎 o al escribir un comentario."""
    rating = st.session_state.get(f"fb_{m['id']}")
    feedback.save({
        "id": m["id"], "rating": rating, "comment": st.session_state.get(f"note_{m['id']}", ""),
        "action": m["action"], "idioma": m["idioma"], "tono": m["tono"], "model": m["model"],
        "prompt_version": m["prompt_version"], "input": m["input"], "output": m["content"],
        "stats": m["stats"],
    })
    st.toast("Valoración guardada", icon="👍" if rating == 1 else "👎")


def render_debug(m: dict) -> None:
    d = m["debug"]
    with st.expander("Debug: qué se envió y cómo eligió cada palabra", icon=":material/bug_report:"):
        tab1, tab2, tab3 = st.tabs(["Seguridad por palabra", "Dónde dudó", "Petición enviada"])
        with tab1:
            if d["logprobs"]:
                conf = debug.avg_confidence(d["logprobs"])
                st.caption(f"Seguridad media: {conf:.0%} en {len(d['logprobs'])} tokens")
                st.html(debug.colored_html(d["logprobs"]))
            else:
                st.warning("Ollama no devolvió probabilidades. Actualiza Ollama (0.12.11 o posterior).")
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
        st.html('<i class="ea-doc"></i>')  # marca para el estilo (filete azul de plano)
        st.markdown(m["content"])
        c1, c2 = st.columns(2)
        with c1:
            st.download_button("Descargar .md", m["content"], file_name=f"{m.get('doc_name', 'documentacion')}.md",
                               mime="text/markdown", key=f"dl_{m['id']}", icon=":material/download:",
                               use_container_width=True)
        with c2:
            with st.popover("Copiar Markdown", icon=":material/content_copy:", use_container_width=True):
                st.code(m["content"], language="markdown")
    else:
        st.code(m["content"], language=None, wrap_lines=True)  # icono de copiar arriba a la derecha
    if m.get("warning"):
        st.warning(m["warning"])
    st.caption(m["stats"])


visible = [m for m in st.session_state.messages if m["ws"] == workspace]
if not visible:
    if is_code:
        st.html('<div class="ea-empty"><h2>Documenta código heredado</h2>'
                "<p>Pega un procedimiento, una query o un script, o sube un <code>.sql</code> o un "
                "<code>.dtsx</code>. Recibirás qué hace, sus reglas de negocio, riesgos y una propuesta "
                "de modelos dbt.</p></div>")
    else:
        st.html('<div class="ea-empty"><h2>¿Qué hacemos con este email?</h2>'
                "<p>Elige la acción arriba, pega el email abajo y pulsa Enter. El resultado sale listo "
                "para copiar.</p></div>")

for m in visible:
    avatar = AVATARS["user"] if m["role"] == "user" else AVATARS[m["ws"]]
    with st.chat_message(m["role"], avatar=avatar):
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
    user_msg = {"role": "user", "content": text, "label": label, "ws": workspace}
    st.session_state.messages.append(user_msg)
    with st.chat_message("user", avatar=AVATARS["user"]):
        render_user(user_msg)

    prompt = build_prompt(action, text, idioma, tono, settings.signature_name)
    system = load_system_prompt(action)
    needed = estimate_tokens(system + prompt)
    with st.chat_message("assistant", avatar=AVATARS[workspace]):
        if needed > num_ctx * 0.75:
            st.warning(f"El texto ocupa unos {needed:,} tokens y el contexto es de {num_ctx:,}: puede no "
                       "caber entero o dejar poco sitio para la respuesta. Considera dividirlo.")
        box = st.empty()
        client = OllamaClient(settings.host, model, settings.temperature, keep_alive=settings.keep_alive,
                              think=settings.think, debug=debug_mode, num_ctx=num_ctx)
        out = ""
        try:
            for chunk in client.chat_stream(system, prompt):
                out += chunk
                if is_code:
                    box.markdown(out + " ▌")
                else:
                    box.code(out + " ▌", language=None, wrap_lines=True)
        except OllamaError as e:
            box.error(str(e))
            st.stop()

    warning = None
    if client.was_truncated():
        warning = (f"Se llenó el contexto ({num_ctx:,} tokens): el modelo no vio todo el texto o la "
                   "respuesta quedó cortada. Divide el código o sube num_ctx en config.toml.")
    st.session_state.messages.append({
        "role": "assistant", "ws": workspace, "id": uuid.uuid4().hex[:12], "content": out,
        "stats": client.stats_line(), "action": action, "idioma": idioma, "tono": tono, "model": model,
        "input": text, "prompt_version": feedback.prompt_version(action), "warning": warning,
        "doc_name": doc_name,
        "debug": {"payload": client.last_payload, "logprobs": client.last_logprobs,
                  "stats": client.last_stats} if debug_mode else None,
    })
    st.rerun()  # vuelve a pintar todo con los botones de valoración


def label_for(extra: str = "") -> str:
    lbl = LABELS.get(action, action.capitalize())
    if action == "traducir":
        lbl += f" al {idioma}"
    elif action == "responder":
        lbl += f" en {idioma}"
    return lbl + (f": {extra}" if extra else "")


if is_code:
    with st.expander("Subir un archivo", icon=":material/upload_file:", expanded=not visible):
        up = st.file_uploader("Archivo de código", type=UPLOAD_TYPES, label_visibility="collapsed")
        if up and st.button(f"Documentar {up.name}", type="primary", use_container_width=True):
            source = read_source(up.name, up.getvalue())
            generate(source, label_for(up.name), doc_name=up.name.rsplit(".", 1)[0])

text = st.chat_input("Pega aquí el código…" if is_code else "Pega aquí el email…")
if text:
    generate(text, label_for())
