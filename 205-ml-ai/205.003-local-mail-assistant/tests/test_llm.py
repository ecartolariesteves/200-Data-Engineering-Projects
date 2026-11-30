import json
from unittest.mock import patch

from mail_assistant.llm import OllamaClient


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
