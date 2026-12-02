import json
from unittest.mock import patch

from edgar_assistant.llm import OllamaClient


class FakeResp:
    def __init__(self, lines):
        self.lines = [json.dumps(l).encode() + b"\n" for l in lines]
    def __iter__(self):
        return iter(self.lines)
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def test_chat_stream_concatena_y_stats():
    lines = [
        {"message": {"content": "Hello "}, "done": False},
        {"message": {"content": "John"}, "done": False},
        {"message": {"content": ""}, "done": True, "eval_count": 20, "eval_duration": 2_000_000_000},
    ]
    client = OllamaClient("http://x", "m")
    with patch("urllib.request.urlopen", return_value=FakeResp(lines)):
        assert client.chat("sys", "user") == "Hello John"
    assert client.tokens_per_second() == 10


def test_envia_think_false_y_desglose():
    lines = [
        {"message": {"content": "Hi"}, "done": False},
        {"message": {"content": ""}, "done": True, "total_duration": 9e9, "load_duration": 1e8,
         "prompt_eval_count": 250, "prompt_eval_duration": 3e9, "eval_count": 60, "eval_duration": 6e9},
    ]
    sent = {}

    def fake_urlopen(req, timeout):
        sent.update(json.loads(req.data))
        return FakeResp(lines)

    client = OllamaClient("http://x", "gemma4:e4b")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        client.chat("s", "u")
    assert sent["think"] is False
    line = client.stats_line()
    assert "total 9.0s" in line and "leer 250 tok" in line and "10.0 tok/s" in line
    assert "cargar modelo" not in line  # 0.1s no se muestra


def test_modelo_sin_modo_pensar_reintenta_sin_think():
    import io
    import urllib.error

    calls = []

    def fake_urlopen(req, timeout):
        payload = json.loads(req.data)
        calls.append(payload)
        if "think" in payload:
            raise urllib.error.HTTPError(req.full_url, 400, "bad", {},
                                         io.BytesIO(b'{"error":"model does not support thinking"}'))
        return FakeResp([{"message": {"content": "ok"}, "done": True}])

    client = OllamaClient("http://x", "llama3.2:3b")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        assert client.chat("s", "u") == "ok"
    assert len(calls) == 2 and "think" not in calls[1]
