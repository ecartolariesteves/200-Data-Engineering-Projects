import json
from pathlib import Path
from unittest.mock import patch

from edgar_assistant.actions import available_actions, build_prompt, load_system_prompt
from edgar_assistant.config import load_settings
from edgar_assistant.extractors import decode, read_source
from edgar_assistant.llm import OllamaClient

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_documentar_tiene_su_propio_system():
    assert "documentar" in available_actions()
    assert "ingeniero de datos" in load_system_prompt("documentar")
    assert "emails" in load_system_prompt("traducir")  # el resto sigue con el general
    assert "## Propuesta para dbt" in build_prompt("documentar", "SELECT 1", "", "")


def test_config_por_accion(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[llm]\nmodel = "a"\nnum_ctx = 4096\n[acciones.documentar]\nmodel = "b"\nnum_ctx = 16384\n')
    s = load_settings(cfg)
    assert (s.model_for("documentar"), s.num_ctx_for("documentar")) == ("b", 16384)
    assert (s.model_for("traducir"), s.num_ctx_for("traducir")) == ("a", 4096)


def test_sql_utf16_de_ssms():
    raw = "SELECT 'Coruña'".encode("utf-16")  # con BOM, como guarda SSMS
    assert decode(raw) == "SELECT 'Coruña'"
    assert decode("Ñ".encode("latin-1")) == "Ñ"


def test_dtsx_extrae_lo_importante_y_oculta_password():
    raw = (EXAMPLES / "ssis_carga_clientes.dtsx").read_bytes()
    out = read_source("paquete.dtsx", raw)
    assert "PAQUETE SSIS: CargaDimCliente" in out
    assert "Sup3rS3cret" not in out and "Password=****" in out
    assert "[Execute SQL] Truncar staging" in out and "TRUNCATE TABLE stg.Cliente;" in out
    assert "FROM dbo.Clientes" in out and "conexión: ERP" in out
    assert 'PaisNormalizado = UPPER(TRIM(Pais))' in out
    assert "Tabla: [stg].[Cliente]" in out
    assert "Cargar clientes → Merge DimCliente (si éxito)" in out
    assert len(out) < len(raw) / 3  # mucho más corto que el XML


def test_dtsx_roto_se_manda_tal_cual():
    assert read_source("x.dtsx", b"<no es xml") == "<no es xml"


class FakeResp:
    def __init__(self, lines):
        self.lines = [json.dumps(x).encode() + b"\n" for x in lines]

    def __iter__(self):
        return iter(self.lines)

    def read(self):
        return b"".join(self.lines)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_num_ctx_se_envia_y_detecta_recorte():
    sent = []

    def fake(req, timeout):
        sent.append(json.loads(req.data))
        return FakeResp([{"message": {"content": "x"}, "done": True,
                          "prompt_eval_count": 4090, "eval_count": 6}])

    c = OllamaClient("http://x", "m", num_ctx=4096)
    with patch("urllib.request.urlopen", side_effect=fake):
        c.preload()
        c.chat("s", "u")
    assert sent[0]["options"]["num_ctx"] == 4096  # preload con el mismo contexto: no recarga
    assert sent[1]["options"]["num_ctx"] == 4096
    assert c.was_truncated()
