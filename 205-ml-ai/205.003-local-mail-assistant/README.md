# 205.003 — Local Mail Assistant

Asistente de emails que corre **100 % en local, sin GPU**: traduce, formaliza, acorta, corrige y redacta respuestas con un LLM pequeño servido por [Ollama](https://ollama.com). El texto de los emails no sale nunca del portátil.

## Stack

| Capa | Tecnología |
|---|---|
| LLM local (CPU) | Ollama + Gemma 4 E4B (por defecto) |
| Cliente | Python 3.11+ (solo librería estándar) |
| Prompts | Ficheros `.md` editables en `prompts/` |
| Interfaz | CLI (`mail …`) · Streamlit en la fase 2 |

## Roadmap

| Fase | Qué | Estado |
|---|---|---|
| 1 | CLI + prompts por acción + tests | ✅ |
| 2 | Benchmark de modelos con emails reales (calidad vs. tokens/s) | 🔜 |
| 3 | UI Streamlit: pegar → elegir acción → copiar | 🔜 |
| 4 | Atajo de teclado global (portapapeles → resultado) | 🔜 |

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
│   └── cli.py
├── examples/            # emails de prueba
└── tests/               # pytest, sin necesidad de Ollama
```

## Tests

```bash
pytest -q
```
