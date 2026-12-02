from edgar_assistant.actions import available_actions, build_prompt, load_system_prompt


def test_actions_disponibles():
    acciones = available_actions()
    for a in ["traducir", "formalizar", "acortar", "corregir", "responder"]:
        assert a in acciones
    assert "system" not in acciones


def test_build_prompt_rellena_variables():
    p = build_prompt("traducir", "  Hola {cliente}  ", idioma="inglés", tono="formal")
    assert "inglés" in p and "formal" in p
    assert "Hola {cliente}" in p  # las llaves del email no rompen la plantilla


def test_accion_desconocida():
    import pytest
    with pytest.raises(ValueError):
        build_prompt("volar", "x", "inglés", "formal")


def test_system_prompt():
    assert "SOLO" in load_system_prompt()
