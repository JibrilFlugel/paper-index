import json
from types import SimpleNamespace

from kb.chat import ChatAnswer, article_urls_from_text, ask, build_config, sources_from_response
from kb.prompt import SYSTEM_PROMPT


def fake_response(text, chunks=()):
    grounding = SimpleNamespace(grounding_chunks=[
        SimpleNamespace(retrieved_context=SimpleNamespace(title=title, uri=uri)) for title, uri in chunks
    ])
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(grounding_metadata=grounding)])


class FakeModels:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


class FakeClient:
    def __init__(self, response):
        self.models = FakeModels(response)


def test_sources_from_response_dedupes_in_order():
    response = fake_response("x", [("a", "u1"), ("a", "u1"), ("b", "u2")])
    assert sources_from_response(response) == [("a", "u1"), ("b", "u2")]


def test_sources_from_response_without_candidates():
    assert sources_from_response(SimpleNamespace(text="x", candidates=[])) == []
    assert sources_from_response(SimpleNamespace(text="x")) == []


def test_article_urls_from_text_extracts_and_strips_punctuation():
    text = "answer\nArticle URL: https://support.optisigns.com/hc/en-us/articles/1-Foo.\nmore"
    assert article_urls_from_text(text) == ["https://support.optisigns.com/hc/en-us/articles/1-Foo"]


def test_article_urls_from_text_dedupes_and_ignores_other_lines():
    text = "Article URL: https://x/1\nSee also https://x/2\nArticle URL: https://x/1"
    assert article_urls_from_text(text) == ["https://x/1"]


def test_build_config_uses_verbatim_prompt_and_store_tool():
    config = build_config("fileSearchStores/s")
    assert config.system_instruction == SYSTEM_PROMPT
    tool = config.tools[0]
    assert tool.file_search.file_search_store_names == ["fileSearchStores/s"]


def test_ask_returns_answer_with_sources_and_model():
    response = fake_response(
        "  Bullet one\n\nArticle URL: https://support.optisigns.com/hc/en-us/articles/1-Foo  ",
        [("https://support.optisigns.com/hc/en-us/articles/1-Foo", "")])
    client = FakeClient(response)
    answer = ask(client, "gemini-helium", "fileSearchStores/s", "How?")
    assert isinstance(answer, ChatAnswer)
    assert answer.text.startswith("Bullet one")
    assert answer.article_urls == ["https://support.optisigns.com/hc/en-us/articles/1-Foo"]
    assert answer.sources == [("https://support.optisigns.com/hc/en-us/articles/1-Foo", "")]
    assert answer.model == "gemini-helium"
    call = client.models.calls[0]
    assert call["model"] == "gemini-helium" and call["contents"] == "How?"


def test_chat_answer_to_dict_is_json_serialisable():
    payload = ChatAnswer(text="a", sources=[("t", "u")], article_urls=["u"], model="m").to_dict()
    assert payload == {"text": "a", "sources": [{"title": "t", "uri": "u"}], "article_urls": ["u"], "model": "m"}
    assert json.dumps(payload)


class FlakyModels:
    def __init__(self, failures, response):
        self.failures = list(failures)
        self.response = response
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return self.response


class FlakyClient:
    def __init__(self, failures, response=None):
        self.models = FlakyModels(failures, response or fake_response("ok"))


def test_ask_retries_transient_error_then_succeeds(monkeypatch):
    import kb.chat as chat_module
    monkeypatch.setattr(chat_module.time, "sleep", lambda seconds: None)
    client = FlakyClient([RuntimeError("504 DEADLINE_EXCEEDED")])
    answer = ask(client, "m", "s", "q", attempts=2)
    assert answer.text == "ok"
    assert client.models.calls == 2


def test_ask_does_not_retry_non_transient_error(monkeypatch):
    import pytest
    import kb.chat as chat_module
    sleeps = []
    monkeypatch.setattr(chat_module.time, "sleep", lambda seconds: sleeps.append(seconds))
    client = FlakyClient([ValueError("bad request")])
    with pytest.raises(ValueError):
        ask(client, "m", "s", "q", attempts=3)
    assert client.models.calls == 1 and sleeps == []


def test_ask_gives_up_after_attempts(monkeypatch):
    import pytest
    import kb.chat as chat_module
    monkeypatch.setattr(chat_module.time, "sleep", lambda seconds: None)
    client = FlakyClient([RuntimeError("429 rate limit"), RuntimeError("429 rate limit")])
    with pytest.raises(RuntimeError):
        ask(client, "m", "s", "q", attempts=2)
    assert client.models.calls == 2


class ScriptedModels:
    """Per-model scripted failures, then a fixed answer; records which models were called."""

    def __init__(self, errors_by_model, text="ok"):
        self.errors = {k: list(v) for k, v in errors_by_model.items()}
        self.text = text
        self.calls = []

    def generate_content(self, **kwargs):
        model = kwargs["model"]
        self.calls.append(model)
        pending = self.errors.get(model)
        if pending:
            raise pending.pop(0)
        return fake_response(self.text)


class FakeClientTwo:
    def __init__(self, errors_by_model, text="ok"):
        self.models = ScriptedModels(errors_by_model, text)

    @property
    def calls(self):
        return self.models.calls


def test_ask_falls_back_to_second_model_after_primary_fails(monkeypatch):
    import kb.chat as chat_module
    monkeypatch.setattr(chat_module.time, "sleep", lambda seconds: None)
    client = FakeClientTwo({"primary": [RuntimeError("503 UNAVAILABLE")] * 2}, text="from fallback")
    answer = ask(client, "primary", "s", "q", attempts=2, fallback_model="fallback")
    assert answer.text == "from fallback" and answer.model == "fallback"
    assert client.calls == ["primary", "primary", "fallback"]


def test_ask_fallback_is_not_used_for_non_transient_errors(monkeypatch):
    import pytest
    client = FakeClientTwo({"primary": [ValueError("bad request")]})
    with pytest.raises(ValueError):
        ask(client, "primary", "s", "q", attempts=2, fallback_model="fallback")
    assert client.calls == ["primary"]


def test_ask_records_fallback_not_used_when_primary_succeeds(monkeypatch):
    client = FakeClientTwo({}, text="primary ok")
    answer = ask(client, "primary", "s", "q", fallback_model="fallback")
    assert answer.model == "primary" and client.calls == ["primary"]


def test_ask_handles_missing_text():
    client = FakeClient(SimpleNamespace(text=None, candidates=[]))
    assert ask(client, "m", "s", "q").text == ""
