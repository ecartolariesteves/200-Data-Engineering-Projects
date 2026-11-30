"""
cli.py
Uso:
  mail traducir --a inglés < email.txt
  mail formalizar archivo.txt
  pbpaste | mail acortar            (macOS)
  Get-Clipboard | mail corregir     (Windows PowerShell)
  mail --listar
"""

import argparse
import sys
import time
from pathlib import Path

from .actions import available_actions, build_prompt, load_system_prompt
from .config import load_settings
from .llm import OllamaClient, OllamaError, print_stream


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(prog="mail", description="Asistente local de emails (Ollama)")
    parser.add_argument("accion", nargs="?", help="Acción a ejecutar (ver --listar)")
    parser.add_argument("archivo", nargs="?", help="Archivo con el email. Si no, lee de stdin")
    parser.add_argument("--a", dest="idioma", default=settings.default_target_language,
                        help="Idioma de destino (para traducir)")
    parser.add_argument("--tono", default=settings.default_tone)
    parser.add_argument("--modelo", default=settings.model, help="Sobrescribe el modelo de config.toml")
    parser.add_argument("--listar", action="store_true", help="Lista las acciones disponibles")
    parser.add_argument("--stats", action="store_true", help="Muestra tiempo y tokens/s")
    args = parser.parse_args(argv)

    if args.listar or not args.accion:
        print("Acciones disponibles:", ", ".join(available_actions()))
        return 0

    if args.archivo:
        text = Path(args.archivo).read_text(encoding="utf-8")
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

    client = OllamaClient(settings.host, args.modelo, settings.temperature,
                          keep_alive=settings.keep_alive)
    start = time.perf_counter()
    try:
        print_stream(client.chat_stream(load_system_prompt(), user_prompt))
    except OllamaError as e:
        print(f"\n[error] {e}", file=sys.stderr)
        return 2

    if args.stats:
        tps = client.tokens_per_second()
        extra = f" · {tps:.1f} tokens/s" if tps else ""
        print(f"[{args.modelo}] {time.perf_counter() - start:.1f}s{extra}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
