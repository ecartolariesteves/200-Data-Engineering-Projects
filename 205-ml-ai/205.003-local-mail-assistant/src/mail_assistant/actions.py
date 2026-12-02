"""
actions.py
Cada acción = un prompt en /prompts/<accion>.md con variables {texto}, {idioma}, {tono}, {firma}.
Para añadir una acción nueva basta con crear el .md: no hay que tocar código.

Reglas generales (mensaje "system"): prompts/system.md, salvo que exista
prompts/system/<accion>.md, que la sustituye para esa acción (p. ej. documentar código ≠ emails).
"""

from pathlib import Path

from .config import PROMPTS_DIR

SYSTEM_FILE = "system.md"


def available_actions(prompts_dir: Path = PROMPTS_DIR) -> list[str]:
    return sorted(p.stem for p in prompts_dir.glob("*.md") if p.name != SYSTEM_FILE)


def system_prompt_path(action: str | None = None, prompts_dir: Path = PROMPTS_DIR) -> Path:
    if action:
        specific = prompts_dir / "system" / f"{action}.md"
        if specific.exists():
            return specific
    return prompts_dir / SYSTEM_FILE


def load_system_prompt(action: str | None = None, prompts_dir: Path = PROMPTS_DIR) -> str:
    return system_prompt_path(action, prompts_dir).read_text(encoding="utf-8").strip()


def build_prompt(action: str, text: str, idioma: str, tono: str, firma: str = "",
                 prompts_dir: Path = PROMPTS_DIR) -> str:
    path = prompts_dir / f"{action}.md"
    if not path.exists():
        raise ValueError(
            f"Acción desconocida '{action}'. Disponibles: {', '.join(available_actions(prompts_dir))}"
        )
    template = path.read_text(encoding="utf-8")
    # replace en lugar de str.format: el email puede contener llaves { }
    return (
        template.replace("{idioma}", idioma)
        .replace("{tono}", tono)
        .replace("{firma}", firma or "(sin firma)")
        .replace("{texto}", text.strip())
    )
