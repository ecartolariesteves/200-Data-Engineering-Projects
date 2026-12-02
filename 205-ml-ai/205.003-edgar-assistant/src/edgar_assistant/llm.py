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


class _ThinkingUnsupported(OllamaError):
    pass


class OllamaClient:
    def __init__(self, host: str, model: str, temperature: float = 0.2, timeout: int = 300,
                 keep_alive: str = "60m", think: bool | None = False, debug: bool = False,
                 num_ctx: int | None = None):
        self.host = host.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.keep_alive = keep_alive  # tiempo que el modelo sigue cargado en RAM tras usarlo
        # think=False: desactiva el "razonamiento" oculto de modelos como Gemma 4 / Qwen 3.
        # Para traducir emails no aporta y en CPU puede multiplicar el tiempo de respuesta.
        self.think = think
        self.num_ctx = num_ctx  # tokens de contexto; Ollama RECORTA en silencio lo que no quepa
        self.debug = debug  # True: pide a Ollama las probabilidades de cada token y sus alternativas
        self.last_stats: dict | None = None
        self.last_payload: dict | None = None  # petición exacta enviada (para el modo debug)
        self.last_logprobs: list[dict] = []
        self.thinking_chars = 0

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
            if e.code == 400 and "think" in body:
                raise _ThinkingUnsupported(body) from e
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
        try:
            yield from self._chat_stream(system, user)
        except _ThinkingUnsupported:
            # El modelo no tiene modo "pensar": repetimos sin el parámetro
            self.think = None
            yield from self._chat_stream(system, user)

    def _chat_stream(self, system: str, user: str) -> Iterator[str]:
        self.thinking_chars = 0
        self.last_logprobs = []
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
        if self.num_ctx:
            payload["options"]["num_ctx"] = self.num_ctx
        if self.think is not None:
            payload["think"] = self.think
        if self.debug:
            payload["logprobs"] = True
            payload["top_logprobs"] = 5
        self.last_payload = payload
        with self._post("/api/chat", payload) as resp:
            for line in resp:
                if not line.strip():
                    continue
                chunk = json.loads(line)
                if "error" in chunk:
                    raise OllamaError(chunk["error"])
                self.last_logprobs.extend(chunk.get("logprobs") or [])
                msg = chunk.get("message", {})
                self.thinking_chars += len(msg.get("thinking", "") or "")
                text = msg.get("content", "")
                if text:
                    yield text
                if chunk.get("done"):
                    self.last_stats = chunk
                    break

    def preload(self) -> None:
        """Carga el modelo en memoria sin generar nada (petición vacía a /api/generate)."""
        payload = {"model": self.model, "keep_alive": self.keep_alive}
        if self.num_ctx:  # mismo contexto que el chat; si no, Ollama recargaría el modelo
            payload["options"] = {"num_ctx": self.num_ctx}
        with self._post("/api/generate", payload) as resp:
            resp.read()

    def chat(self, system: str, user: str) -> str:
        return "".join(self.chat_stream(system, user))

    def tokens_per_second(self) -> float | None:
        stats = self.last_stats
        if not stats or not stats.get("eval_duration"):
            return None
        return stats["eval_count"] / (stats["eval_duration"] / 1e9)

    def was_truncated(self) -> bool:
        """True si el texto + respuesta llenaron el contexto: Ollama habrá descartado parte."""
        s = self.last_stats or {}
        if not self.num_ctx or not s:
            return False
        return s.get("prompt_eval_count", 0) + s.get("eval_count", 0) >= self.num_ctx - 32

    def stats_line(self) -> str:
        """Desglose del tiempo: dónde se va cada segundo (útil para elegir modelo)."""
        s = self.last_stats or {}
        if not s:
            return self.model
        sec = lambda k: s.get(k, 0) / 1e9  # noqa: E731  (Ollama da nanosegundos)
        parts = [f"{self.model} · total {sec('total_duration'):.1f}s"]
        if sec("load_duration") >= 0.5:
            parts.append(f"cargar modelo {sec('load_duration'):.1f}s")
        parts.append(f"leer {s.get('prompt_eval_count', 0)} tok {sec('prompt_eval_duration'):.1f}s")
        tps = self.tokens_per_second()
        parts.append(f"escribir {s.get('eval_count', 0)} tok {sec('eval_duration'):.1f}s"
                     + (f" ({tps:.1f} tok/s)" if tps else ""))
        if self.thinking_chars:
            parts.append(f"⚠️ pensó {self.thinking_chars} caracteres ocultos")
        return " · ".join(parts)


def estimate_tokens(text: str) -> int:
    """Aproximación rápida (~3,5 caracteres por token; el código suele salir algo peor)."""
    return int(len(text) / 3.5)


def print_stream(chunks: Iterator[str]) -> str:
    out = []
    for c in chunks:
        sys.stdout.write(c)
        sys.stdout.flush()
        out.append(c)
    sys.stdout.write("\n")
    return "".join(out)
