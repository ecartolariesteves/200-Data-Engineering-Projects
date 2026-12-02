# 205.003 — Edgar Assistant

Asistente que corre **100 % en local, sin GPU**, con un LLM pequeño servido por [Ollama](https://ollama.com): traduce, formaliza, acorta, corrige y responde emails, y **documenta código** (SQL, procedimientos, paquetes SSIS). Ni los emails ni el código de clientes salen del portátil.

## Stack

| Capa | Tecnología |
|---|---|
| LLM local (CPU) | Ollama + Gemma 4 E4B (por defecto) |
| Cliente | Python 3.11+ (cliente de Ollama sin dependencias) |
| Prompts | Ficheros `.md` editables en `prompts/` |
| Interfaz | App de escritorio (Streamlit en ventana de Edge) · CLI (`edgar …`) |

## Roadmap

| Fase | Qué | Estado |
|---|---|---|
| 1 | CLI + prompts por acción + tests | ✅ |
| 2 | Pantalla de chat: pegar → elegir acción → copiar | ✅ |
| 3 | Modo debug (probabilidades por palabra) + valoraciones 👍/👎 | ✅ |
| 4 | 📄 Documentar código: SQL, `.dtsx` (SSIS), Python → Markdown + propuesta dbt | ✅ |
| 5 | Edgar Assistant: rediseño, espacios Emails / Código, instalación como app en Windows | ✅ |
| 6 | Benchmark de modelos con emails reales (calidad vs. tokens/s) | 🔜 |
| 7 | Atajo de teclado global (portapapeles → resultado) | 🔜 |

## Instalar como app (Windows, recomendado)

1. Instala [Ollama](https://ollama.com/download) (`winget install Ollama.Ollama`) y descarga los modelos:
   ```powershell
   ollama pull gemma4:e4b      # emails
   ollama pull qwen3.5:9b      # documentar código
   ```
2. Desde esta carpeta, en PowerShell:
   ```powershell
   .\install-windows.ps1                    # o con -AlIniciarWindows para que arranque con el PC
   ```
   Crea el entorno `.venv`, instala la app y pone **Edgar Assistant** en el Escritorio y en el menú Inicio, con su icono.
3. Ábrela con doble clic. Se abre en una ventana propia (Edge en modo app, sin pestañas). No hace falta VS Code ni terminal.

Cerrar la ventana no detiene la app (la próxima vez abre al instante). Para pararla del todo y liberar memoria: **Cerrar Edgar Assistant** en la barra lateral. Si algo falla al arrancar, el registro está en `data/edgar.log`.

> Si Windows bloquea el script: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Instalación para desarrollo

```bash
cd 205-ml-ai/205.003-edgar-assistant
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Uso

La pantalla tiene dos espacios de trabajo, arriba: **Emails** y **Código**. Los ajustes (modelo, modo debug, valoraciones) están en la barra lateral.

```bash
edgar-app     # como app de escritorio (lo que abre el acceso directo)
edgar-ui      # en el navegador, con consola para ver errores (Ctrl+C para cerrar)
```

La app usa el puerto `8765` (en `.streamlit/config.toml`, junto con el tema visual).

### Emails

Elige la acción (Traducir, Formalizar, Acortar, Corregir, Responder), el idioma y el tono, pega el email y pulsa Enter. El resultado tiene un botón de copiar arriba a la derecha.

### Código

En el espacio **Código**, pega el código o sube un archivo (`.sql`, `.dtsx`, `.py`…). Devuelve Markdown con: resumen, entradas, salidas, paso a paso, reglas de negocio, riesgos y **propuesta de modelos dbt**. Botón para descargar el `.md`.

- **Paquetes SSIS (`.dtsx`)**: el XML no se manda entero. `extractors.py` saca solo lo útil (conexiones, variables, tareas en orden, SQL de cada tarea y componente, expresiones, precedencias) y **oculta las contraseñas** de las cadenas de conexión.
- **`.sql` de SSMS** guardados en UTF-16: se detecta la codificación sola.
- Usa su propio modelo y contexto (`[acciones.documentar]` en `config.toml`): por defecto `qwen3.5:9b` con 16k tokens. Necesitas `ollama pull qwen3.5:9b`.
- Si el código no cabe en el contexto, la pantalla avisa (Ollama recortaría en silencio).
- Desde terminal: `edgar documentar procedimiento.sql > doc.md`

### Modo debug y valoraciones

- **Modo debug** (barra lateral): debajo de cada respuesta aparece un desplegable con
  - *Seguridad por palabra*: el texto coloreado (verde ≥ 90 %, amarillo 50–90 %, rojo < 50 %). Pasando el ratón ves qué otras palabras barajó el modelo.
  - *Dónde dudó*: los puntos de menor seguridad y sus alternativas.
  - *Petición enviada*: el JSON exacto que va a Ollama (modelo, temperatura, prompts…).
  Requiere Ollama ≥ 0.12.11.
- **👍/👎** debajo de cada respuesta, con comentario opcional. Se guarda en `data/feedback.jsonl` (no se sube a GitHub: contiene tus emails). En *Mis valoraciones* (barra lateral) ves el % de 👍 por modelo, acción y versión del prompt.

### Terminal

```bash
edgar --listar                                  # acciones disponibles
edgar traducir examples/email_es.txt            # a inglés (por defecto)
edgar traducir --a portugués email.txt
edgar formalizar email.txt --stats              # muestra segundos y tokens/s
edgar acortar email.txt --modelo qwen3.5:4b     # probar otro modelo

# Desde el portapapeles
Get-Clipboard | edgar corregir                  # Windows PowerShell
pbpaste | edgar responder | pbcopy              # macOS
```

Acciones: `traducir`, `formalizar`, `acortar`, `corregir`, `responder`.

## Elegir modelo (sin GPU)

| RAM del portátil | Modelo sugerido | Comentario |
|---|---|---|
| 8 GB | `gemma4:e2b` · `llama3.2:3b` | Rápido, suficiente para emails cortos |
| 16 GB | `gemma4:e4b` · `qwen3.5:4b` | **Punto dulce** calidad/velocidad, buen multilingüe |
| 32 GB+ | modelos 7–8B | Mejor traducción, más lento en CPU |

Cambia el modelo en `config.toml` (general o por acción en `[acciones.<nombre>]`) o con `EDGAR_ASSISTANT_MODEL=qwen3.5:4b`.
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

1. Abre **esta carpeta** en VS Code: `code .` desde `205.003-edgar-assistant`.
2. Instala la extensión recomendada *Python Debugger* si te la ofrece.
3. Pon un punto de interrupción (clic a la izquierda del número de línea) y pulsa **F5**:
   - **🖥️ Pantalla (Streamlit) – debug**: abre la pantalla; al enviar un email se para en tus puntos. Cierra antes la app si está abierta (usan el mismo puerto).
   - **⌨️ Terminal – traducir ejemplo**: lo mismo con `examples/email_es.txt`, sin navegador.

Puntos interesantes: `ui.py` → `if text:` · `actions.py` → `build_prompt` · `llm.py` → `self.last_payload = payload` (petición completa) y `chunk = json.loads(line)` (cada trozo que llega de Ollama).

## Personalizar

- **Prompts**: edita `prompts/<accion>.md`. Variables: `{texto}`, `{idioma}`, `{tono}`, `{firma}`.
- **Acción nueva**: crea `prompts/mi_accion.md` y ya aparece en `edgar --listar`.
- **Reglas globales** (no inventar, conservar cifras…): `prompts/system.md`. Una acción puede tener reglas propias en `prompts/system/<accion>.md` (como `documentar`).
- **Firma, idioma y tono por defecto**: `config.toml`.

## Estructura

```
205.003-edgar-assistant/
├── config.toml
├── install-windows.ps1  # instala la app con accesos directos
├── .streamlit/          # tema visual y puerto
├── assets/              # icono y estilos (style.css)
├── prompts/             # system.md + un .md por acción (+ system/ por acción)
├── src/edgar_assistant/
│   ├── llm.py           # cliente Ollama (streaming + tokens/s)
│   ├── actions.py       # carga y rellena prompts
│   ├── config.py
│   ├── cli.py           # comando `edgar`
│   ├── ui.py            # pantalla de chat (Streamlit)
│   ├── launcher.py      # comando `edgar-ui`
│   ├── app.py           # comando `edgar-app` (ventana de escritorio)
│   ├── extractors.py    # lee .sql (UTF-16) y resume .dtsx
│   ├── debug.py         # probabilidades → colores y dudas
│   └── feedback.py      # valoraciones 👍/👎
├── data/                # tus valoraciones (local, no se sube)
├── examples/            # email, procedimiento SQL y paquete SSIS de prueba
└── tests/               # pytest, sin necesidad de Ollama
```

## Tests

```bash
pytest -q
```
