# 205.003 — Local Mail Assistant

Asistente de emails que corre **100 % en local, sin GPU**: traduce, formaliza, acorta, corrige y redacta respuestas con un LLM pequeño servido por [Ollama](https://ollama.com). El texto de los emails no sale nunca del portátil.

## Stack

| Capa | Tecnología |
|---|---|
| LLM local (CPU) | Ollama + Gemma 4 E4B (por defecto) |
| Cliente | Python 3.11+ (solo librería estándar) |
| Prompts | Ficheros `.md` editables en `prompts/` |
| Interfaz | Pantalla de chat (Streamlit) · CLI (`mail …`) |

## Roadmap

| Fase | Qué | Estado |
|---|---|---|
| 1 | CLI + prompts por acción + tests | ✅ |
| 2 | Pantalla de chat: pegar → elegir acción → copiar | ✅ |
| 3 | Modo debug (probabilidades por palabra) + valoraciones 👍/👎 | ✅ |
| 4 | Benchmark de modelos con emails reales (calidad vs. tokens/s) | 🔜 |
| 5 | Atajo de teclado global (portapapeles → resultado) | 🔜 |

## Instalación

```bash
# 1. Instalar Ollama: https://ollama.com/download  (Windows / macOS / Linux)

# 2. Descargar un modelo (ver tabla de abajo)
ollama pull gemma4:e4b

# 3. Instalar el asistente
cd 205-ml-ai/205.003-local-mail-assistant
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Uso

### Pantalla de chat (recomendado)

```bash
mail-ui
```

Se abre en el navegador (`http://localhost:8501`). Eliges la acción, el idioma y el tono en la barra lateral, pegas el email y pulsas Enter. El resultado tiene un botón de copiar arriba a la derecha. Para cerrarla: `Ctrl+C` en la terminal.

### Modo debug y valoraciones

- **🔍 Modo debug** (barra lateral): debajo de cada respuesta aparece un desplegable con
  - *Seguridad por palabra*: el texto coloreado (verde ≥ 90 %, amarillo 50–90 %, rojo < 50 %). Pasando el ratón ves qué otras palabras barajó el modelo.
  - *Dónde dudó*: los puntos de menor seguridad y sus alternativas.
  - *Petición enviada*: el JSON exacto que va a Ollama (modelo, temperatura, prompts…).
  Requiere Ollama ≥ 0.12.11.
- **👍/👎** debajo de cada respuesta, con comentario opcional. Se guarda en `data/feedback.jsonl` (no se sube a GitHub: contiene tus emails). En *📊 Mis valoraciones* ves el % de 👍 por modelo, acción y versión del prompt.

### Terminal

```bash
mail --listar                                  # acciones disponibles
mail traducir examples/email_es.txt            # a inglés (por defecto)
mail traducir --a portugués email.txt
mail formalizar email.txt --stats              # muestra segundos y tokens/s
mail acortar email.txt --modelo qwen3.5:4b     # probar otro modelo

# Desde el portapapeles
Get-Clipboard | mail corregir                  # Windows PowerShell
pbpaste | mail responder | pbcopy              # macOS
```

Acciones: `traducir`, `formalizar`, `acortar`, `corregir`, `responder`.

## Elegir modelo (sin GPU)

| RAM del portátil | Modelo sugerido | Comentario |
|---|---|---|
| 8 GB | `gemma4:e2b` · `llama3.2:3b` | Rápido, suficiente para emails cortos |
| 16 GB | `gemma4:e4b` · `qwen3.5:4b` | **Punto dulce** calidad/velocidad, buen multilingüe |
| 32 GB+ | modelos 7–8B | Mejor traducción, más lento en CPU |

Cambia el modelo en `config.toml` o con `MAIL_ASSISTANT_MODEL=qwen3.5:4b`.
Comprueba los nombres exactos en [ollama.com/library](https://ollama.com/library): las etiquetas cambian a menudo.

## Cómo funciona

```
 Tú (pantalla o terminal)
   │  email + acción ("traducir") + idioma + tono
   ▼
 actions.py ── lee prompts/traducir.md y rellena {texto}, {idioma}, {tono}, {firma}
   │            + prompts/system.md (reglas: no inventar, solo devolver el email…)
   ▼
 llm.py ────── POST http://localhost:11434/api/chat  (API local de Ollama, streaming)
   │
   ▼
 Ollama ────── ejecuta el modelo (gemma4:e4b) en la CPU y devuelve el texto palabra a palabra
```

- **Ollama** es el "motor": descarga modelos y los sirve en una API local en el puerto 11434. Nada sale a internet.
- **El modelo** no se entrena ni se modifica: todo el comportamiento sale de los **prompts** (`prompts/*.md`).
- **`keep_alive`** (en `config.toml`) mantiene el modelo cargado en RAM tras usarlo; así solo la primera petición es lenta.
- `cli.py` (terminal) y `ui.py` (pantalla) son dos caras de la misma lógica: ambos usan `actions.py` + `llm.py`.

## Depurar línea a línea (VS Code)

1. Abre **esta carpeta** en VS Code: `code .` desde `205.003-local-mail-assistant`.
2. Instala la extensión recomendada *Python Debugger* si te la ofrece.
3. Pon un punto de interrupción (clic a la izquierda del número de línea) y pulsa **F5**:
   - **🖥️ Pantalla (Streamlit) – debug**: abre la pantalla; al enviar un email se para en tus puntos.
   - **⌨️ Terminal – traducir ejemplo**: lo mismo con `examples/email_es.txt`, sin navegador.

Puntos interesantes: `ui.py` → `if text:` · `actions.py` → `build_prompt` · `llm.py` → `self.last_payload = payload` (petición completa) y `chunk = json.loads(line)` (cada trozo que llega de Ollama).

## Personalizar

- **Prompts**: edita `prompts/<accion>.md`. Variables: `{texto}`, `{idioma}`, `{tono}`, `{firma}`.
- **Acción nueva**: crea `prompts/mi_accion.md` y ya aparece en `mail --listar`.
- **Reglas globales** (no inventar, conservar cifras…): `prompts/system.md`.
- **Firma, idioma y tono por defecto**: `config.toml`.

## Estructura

```
205.003-local-mail-assistant/
├── config.toml
├── prompts/             # system.md + un .md por acción
├── src/mail_assistant/
│   ├── llm.py           # cliente Ollama (streaming + tokens/s)
│   ├── actions.py       # carga y rellena prompts
│   ├── config.py
│   ├── cli.py           # comando `mail`
│   ├── ui.py            # pantalla de chat (Streamlit)
│   ├── launcher.py      # comando `mail-ui`
│   ├── debug.py         # probabilidades → colores y dudas
│   └── feedback.py      # valoraciones 👍/👎
├── data/                # tus valoraciones (local, no se sube)
├── examples/            # emails de prueba
└── tests/               # pytest, sin necesidad de Ollama
```

## Tests

```bash
pytest -q
```
