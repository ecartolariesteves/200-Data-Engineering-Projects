"""
llm.py
Cliente mínimo para la API local de Ollama (http://localhost:11434).
Solo usa la librería estándar: sin dependencias extra.
"""

import json
import sys
import urllib.error
import urllib.request
from typing import Iterator


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, host: str, model: str, temperature: float = 0.2, timeout: int = 300,
                 keep_alive: str = "60m"):
        self.host = host.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.keep_alive = keep_alive  # tiempo que el modelo sigue cargado en RAM tras usarlo

    def _post(self, path: str, payload: dict):
        req = urllib.request.Request(
            f"{self.host}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            return urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if e.code == 404 and "not found" in body:
                raise OllamaError(
                    f"El modelo '{self.model}' no está descargado. Ejecuta: ollama pull {self.model}"
                ) from e
            raise OllamaError(f"Ollama devolvió {e.code}: {body}") from e
        except urllib.error.URLError as e:
            raise OllamaError(
                f"No puedo conectar con Ollama en {self.host}. ¿Está arrancado? (ollama serve)"
            ) from e

    def chat_stream(self, system: str, user: str) -> Iterator[str]:
        """Devuelve el texto a trozos según lo genera el modelo (mejor experiencia en CPU)."""
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": {"temperature": self.temperature},
        }
        with self._post("/api/chat", payload) as resp:
            for line in resp:
                if not line.strip():
                    continue
                chunk = json.loads(line)
                if "error" in chunk:
                    raise OllamaError(chunk["error"])
                text = chunk.get("message", {}).get("content", "")
                if text:
                    yield text
                if chunk.get("done"):
                    self.last_stats = chunk
                    break

    def preload(self) -> None:
        """Carga el modelo en memoria sin generar nada (petición vacía a /api/generate)."""
        with self._post("/api/generate", {"model": self.model, "keep_alive": self.keep_alive}) as resp:
            resp.read()

    def chat(self, system: str, user: str) -> str:
        return "".join(self.chat_stream(system, user))

    def tokens_per_second(self) -> float | None:
        stats = getattr(self, "last_stats", None)
        if not stats or not stats.get("eval_duration"):
            return None
        return stats["eval_count"] / (stats["eval_duration"] / 1e9)


def print_stream(chunks: Iterator[str]) -> str:
    out = []
    for c in chunks:
        sys.stdout.write(c)
        sys.stdout.flush()
        out.append(c)
    sys.stdout.write("\n")
    return "".join(out)
