"""
debug.py
Convierte las probabilidades que devuelve Ollama (logprobs) en algo legible:
  - texto coloreado según la seguridad del modelo en cada token
  - lista de los momentos en que más dudó y qué alternativas tenía
"""

import html
import math


def prob(logprob: float) -> float:
    """Ollama devuelve log(probabilidad); exp() la pasa a 0–1."""
    return math.exp(logprob)


def _color(p: float) -> str:
    if p >= 0.9:
        return "rgba(46,160,67,.25)"   # verde: muy seguro
    if p >= 0.5:
        return "rgba(210,153,34,.35)"  # amarillo: dudó algo
    return "rgba(248,81,73,.40)"       # rojo: dudó mucho


def _alternatives(entry: dict) -> list[tuple[str, float]]:
    return [(t["token"], prob(t["logprob"])) for t in entry.get("top_logprobs", [])]


def colored_html(logprobs: list[dict]) -> str:
    """Cada token con fondo de color; al pasar el ratón se ven las alternativas."""
    spans = []
    for e in logprobs:
        p = prob(e["logprob"])
        tip = " | ".join(f"{t!r} {q:.0%}" for t, q in _alternatives(e)) or f"{p:.0%}"
        text = html.escape(e["token"]).replace("\n", "↵<br>")
        spans.append(f'<span title="{html.escape(tip)}" style="background:{_color(p)};'
                     f'border-radius:3px;padding:0 1px">{text}</span>')
    legend = ('<div style="font-size:.8em;opacity:.8;margin-top:.6em">'
              f'<span style="background:{_color(.95)}">&nbsp;≥90%&nbsp;</span> '
              f'<span style="background:{_color(.7)}">&nbsp;50–90%&nbsp;</span> '
              f'<span style="background:{_color(.2)}">&nbsp;&lt;50%&nbsp;</span> '
              '· pasa el ratón por encima para ver las alternativas</div>')
    return f'<div style="font-family:monospace;line-height:1.9">{"".join(spans)}</div>{legend}'


def doubts(logprobs: list[dict], top: int = 10) -> list[dict]:
    """Los tokens donde el modelo estuvo menos seguro, con las opciones que barajó."""
    rows = []
    for i, e in enumerate(logprobs):
        p = prob(e["logprob"])
        if p >= 0.9:
            continue
        context = "".join(x["token"] for x in logprobs[max(0, i - 6):i]).replace("\n", " ")
        alts = [f"{t!r} {q:.0%}" for t, q in _alternatives(e) if t != e["token"]][:3]
        rows.append({"contexto": "…" + context, "eligió": repr(e["token"]),
                     "seguridad": f"{p:.0%}", "alternativas": ", ".join(alts), "_p": p})
    rows.sort(key=lambda r: r["_p"])
    return [{k: v for k, v in r.items() if k != "_p"} for r in rows[:top]]


def avg_confidence(logprobs: list[dict]) -> float | None:
    if not logprobs:
        return None
    return sum(prob(e["logprob"]) for e in logprobs) / len(logprobs)
