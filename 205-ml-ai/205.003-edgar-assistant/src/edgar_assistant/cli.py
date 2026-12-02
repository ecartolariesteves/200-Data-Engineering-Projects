"""
cli.py
Uso:
  edgar traducir --a inglés < email.txt
  edgar formalizar archivo.txt
  pbpaste | edgar acortar            (macOS)
  Get-Clipboard | edgar corregir     (Windows PowerShell)
  edgar documentar procedimiento.sql > doc.md
  edgar documentar paquete.dtsx      (extrae lo relevante del XML de SSIS)
  edgar --listar
"""

import argparse
import sys
from pathlib import Path

from .actions import available_actions, build_prompt, load_system_prompt
from .config import load_settings
from .extractors import read_source
from .llm import OllamaClient, OllamaError, print_stream


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(prog="edgar", description="Edgar Assistant: emails y documentación de código con IA local (Ollama)")
    parser.add_argument("accion", nargs="?", help="Acción a ejecutar (ver --listar)")
    parser.add_argument("archivo", nargs="?", help="Archivo con el email. Si no, lee de stdin")
    parser.add_argument("--a", dest="idioma", default=settings.default_target_language,
                        help="Idioma de destino (para traducir)")
    parser.add_argument("--tono", default=settings.default_tone)
    parser.add_argument("--modelo", help="Sobrescribe el modelo de config.toml")
    parser.add_argument("--listar", action="store_true", help="Lista las acciones disponibles")
    parser.add_argument("--stats", action="store_true", help="Muestra tiempo y tokens/s")
    args = parser.parse_args(argv)

    if args.listar or not args.accion:
        print("Acciones disponibles:", ", ".join(available_actions()))
        return 0

    if args.archivo:
        path = Path(args.archivo)
        text = read_source(path.name, path.read_bytes())
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
    else:
        print("Pega el email y termina con Ctrl+D (Linux/macOS) o Ctrl+Z + Enter (Windows):",
              file=sys.stderr)
        text = sys.stdin.read()

    if not text.strip():
        print("No hay texto de entrada.", file=sys.stderr)
        return 1

    try:
        user_prompt = build_prompt(args.accion, text, args.idioma, args.tono, settings.signature_name)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1

    model = args.modelo or settings.model_for(args.accion)
    client = OllamaClient(settings.host, model, settings.temperature,
                          keep_alive=settings.keep_alive, think=settings.think,
                          num_ctx=settings.num_ctx_for(args.accion))
    try:
        print_stream(client.chat_stream(load_system_prompt(args.accion), user_prompt))
    except OllamaError as e:
        print(f"\n[error] {e}", file=sys.stderr)
        return 2

    if client.was_truncated():
        print(f"\n[aviso] El texto no cabía en el contexto ({client.num_ctx} tokens): parte se ha "
              "descartado. Sube num_ctx en config.toml o divide el código.", file=sys.stderr)
    if args.stats:
        print(f"[{client.stats_line()}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
