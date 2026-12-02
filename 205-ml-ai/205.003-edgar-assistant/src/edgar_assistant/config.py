"""
config.py
Lee config.toml (raíz del proyecto). Se puede sobrescribir con variables de entorno:
  EDGAR_ASSISTANT_MODEL, OLLAMA_HOST
"""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config.toml"
PROMPTS_DIR = PROJECT_ROOT / "prompts"


@dataclass
class Settings:
    model: str
    host: str
    temperature: float
    keep_alive: str
    think: bool | None
    default_target_language: str
    default_tone: str
    signature_name: str
    num_ctx: int = 8192
    actions: dict = field(default_factory=dict)  # [acciones.<nombre>] en config.toml

    def model_for(self, action: str) -> str:
        """Modelo de la acción si config.toml lo define; si no, el general."""
        if os.getenv("EDGAR_ASSISTANT_MODEL"):
            return self.model
        return self.actions.get(action, {}).get("model", self.model)

    def num_ctx_for(self, action: str) -> int:
        return int(self.actions.get(action, {}).get("num_ctx", self.num_ctx))


def load_settings(path: Path = DEFAULT_CONFIG) -> Settings:
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    llm = data.get("llm", {})
    email = data.get("email", {})
    return Settings(
        model=os.getenv("EDGAR_ASSISTANT_MODEL", llm.get("model", "gemma4:e4b")),
        host=os.getenv("OLLAMA_HOST", llm.get("host", "http://localhost:11434")),
        temperature=float(llm.get("temperature", 0.2)),
        keep_alive=str(llm.get("keep_alive", "60m")),
        think=llm.get("think", False),
        default_target_language=email.get("default_target_language", "inglés"),
        default_tone=email.get("default_tone", "profesional y cordial"),
        signature_name=email.get("signature_name", ""),
        num_ctx=int(llm.get("num_ctx", 8192)),
        actions=data.get("acciones", {}),
    )
