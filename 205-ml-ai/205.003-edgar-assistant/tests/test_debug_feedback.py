import math

from edgar_assistant import debug, feedback


def lp(token, p, alts=()):
    return {"token": token, "logprob": math.log(p),
            "top_logprobs": [{"token": token, "logprob": math.log(p)}]
            + [{"token": t, "logprob": math.log(q)} for t, q in alts]}


LOGPROBS = [lp("Hi", 0.99), lp(" John", 0.98), lp(",\n", 0.95),
            lp(" need", 0.55, [(" would", 0.35)]), lp(" <b>", 0.2, [(" file", 0.6)])]


def test_doubts_ordena_por_menor_seguridad():
    rows = debug.doubts(LOGPROBS)
    assert [r["eligió"] for r in rows] == ["' <b>'", "' need'"]
    assert "' would' 35%" in rows[1]["alternativas"]


def test_colored_html_escapa_y_tiene_tooltip():
    h = debug.colored_html(LOGPROBS)
    assert "&lt;b&gt;" in h and "<b>" not in h.replace("<br>", "")
    assert "would" in h and "↵<br>" in h


def test_feedback_guarda_y_resume_ultima_version(tmp_path):
    f = tmp_path / "fb.jsonl"
    base = {"id": "a", "model": "m", "action": "traducir", "prompt_version": "v1"}
    feedback.save({**base, "rating": 0}, f)
    feedback.save({**base, "rating": 1, "comment": "ok"}, f)   # cambia de opinión
    feedback.save({**base, "id": "b", "rating": 0}, f)
    feedback.save({**base, "id": "c", "rating": None}, f)      # sin valorar: se ignora
    rows = feedback.summary(feedback.load(f))
    assert rows == [{"modelo": "m", "acción": "traducir", "prompt": "v1",
                     "valoradas": 2, "👍": 1, "% 👍": 50}]


def test_prompt_version_cambia_por_accion():
    assert feedback.prompt_version("traducir") != feedback.prompt_version("acortar")
