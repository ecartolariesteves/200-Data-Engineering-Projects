"""
feedback.py
Guarda tus valoraciones (👍/👎 + comentario) en data/feedback.jsonl, una línea por cambio.
Al leer, se queda con la última versión de cada respuesta.

⚠️ El fichero contiene el texto de tus emails: está en .gitignore y nunca se sube a GitHub.
"""

import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .actions import system_prompt_path
from .config import PROJECT_ROOT, PROMPTS_DIR

FEEDBACK_FILE = PROJECT_ROOT / "data" / "feedback.jsonl"


def prompt_version(action: str) -> str:
    """Huella corta del prompt system + <accion>.md: si editas un prompt, cambia, y puedes comparar versiones."""
    h = hashlib.sha1()
    for path in (system_prompt_path(action), PROMPTS_DIR / f"{action}.md"):
        if path.exists():
            h.update(path.read_bytes())
    return h.hexdigest()[:8]


def save(record: dict, path: Path = FEEDBACK_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {**record, "saved_at": datetime.now().isoformat(timespec="seconds")}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def load(path: Path = FEEDBACK_FILE) -> list[dict]:
    """Última versión de cada respuesta valorada."""
    if not path.exists():
        return []
    latest: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            latest[rec["id"]] = rec
    return [r for r in latest.values() if r.get("rating") is not None]


def summary(records: list[dict]) -> list[dict]:
    """% de 👍 por modelo + acción + versión del prompt."""
    groups: dict[tuple, list[int]] = defaultdict(list)
    for r in records:
        groups[(r["model"], r["action"], r.get("prompt_version", "?"))].append(r["rating"])
    rows = []
    for (model, action, version), ratings in sorted(groups.items()):
        rows.append({
            "modelo": model, "acción": action, "prompt": version,
            "valoradas": len(ratings), "👍": sum(ratings),
            "% 👍": round(100 * sum(ratings) / len(ratings)),
        })
    return rows
