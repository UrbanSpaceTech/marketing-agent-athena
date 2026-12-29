"""The OpenRouter route and the AI limits. No network: the HTTP client is replaced."""
import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from athena.ai import limits
from athena.ai.llm import (AnthropicLLM, LLMError, OpenRouterLLM, get_llm,
                           openrouter_model_name, openrouter_routing)
from athena.ai.schemas import PostCaption
from athena.config import Settings


def _settings(**overrides) -> Settings:
    base = dict(llm_mode="live", llm_provider="openrouter", openrouter_api_key="test-key",
                claude_api_key="test-key", claude_model="claude-sonnet-5",
                openrouter_provider_order="anthropic", openrouter_allow_fallbacks=False)
    return Settings(_env_file=None, **{**base, **overrides})


def _reply(arguments: str, request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, request=request, json={
        "id": "gen-test", "object": "chat.completion", "created": 0, "system_fingerprint": None,
        "model": "anthropic/claude-sonnet-5", "provider": "Anthropic",
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": None, "tool_calls": [{
                "id": "call-1", "type": "function",
                "function": {"name": "PostCaption", "arguments": arguments}}]}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}})


@pytest.fixture
def openrouter_http(monkeypatch):
    """Captures what would be sent to OpenRouter and answers with a canned reply."""
    sent: list[httpx.Request] = []
    answer = {"status": 200, "arguments": json.dumps({"caption": "Fresh bread", "hashtags": []})}

    def send(_client, request, **_kwargs):
        sent.append(request)
        if answer["status"] != 200:
            return httpx.Response(answer["status"], request=request, json={
                "error": {"code": answer["status"], "message": "SECRET-DETAIL"}})
        return _reply(answer["arguments"], request)

    monkeypatch.setattr(httpx.Client, "send", send)
    return sent, answer


def test_model_names_are_converted():
    assert openrouter_model_name("claude-sonnet-5") == "anthropic/claude-sonnet-5"
    assert openrouter_model_name("claude-haiku-4-5-20251001") == "anthropic/claude-haiku-4.5"
    assert openrouter_model_name("anthropic/claude-sonnet-5") == "anthropic/claude-sonnet-5"
    with pytest.raises(ValueError):
        openrouter_model_name("gpt-5")


def test_routing_defaults_to_anthropic_only():
    assert openrouter_routing(_settings()) == {"order": ["anthropic"], "allow_fallbacks": False}


def test_provider_setting_picks_the_client():
    assert isinstance(get_llm(_settings()), OpenRouterLLM)
    assert isinstance(get_llm(_settings(llm_provider=" Anthropic ")), AnthropicLLM)


def test_missing_openrouter_key_is_refused():
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        get_llm(_settings(openrouter_api_key=""))


def test_request_sent_to_openrouter(openrouter_http):
    sent, _ = openrouter_http
    llm = get_llm(_settings())

    result = llm.structured("system text", "user text", PostCaption)

    assert result == PostCaption(caption="Fresh bread", hashtags=[])
    assert str(sent[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert sent[0].headers["x-title"] == "UrbanSpace Marketing Agent"
    body = json.loads(sent[0].content)
    assert body["model"] == "anthropic/claude-sonnet-5"
    assert body["provider"] == {"order": ["anthropic"], "allow_fallbacks": False}
    assert body["reasoning"] == {"effort": "none"}
    assert body["max_tokens"] == 4096
    assert body["tool_choice"]["function"]["name"] == "PostCaption"
    assert llm.usage.last["id"] == "gen-test"  # what the smoke test looks the host up by
    assert limits.tokens_used_today() == 120


def test_usage_log_has_no_prompt_or_reply(openrouter_http, caplog):
    with caplog.at_level(logging.INFO, logger="athena.ai"):
        get_llm(_settings()).structured("system text", "user text", PostCaption)

    record = next(r for r in caplog.records if r.message == "llm_call")
    assert (record.feature, record.input_tokens, record.output_tokens) == ("PostCaption", 100, 20)
    logged = " ".join(str(r.__dict__) for r in caplog.records if r.name == "athena.ai")
    assert not any(text in logged for text in ("system text", "user text", "Fresh bread"))


def test_failed_reply_does_not_quote_the_reply(openrouter_http):
    _, answer = openrouter_http
    answer["arguments"] = json.dumps({"caption": {"SECRET-DETAIL": 1}})

    with pytest.raises(LLMError) as failure:
        get_llm(_settings()).structured("s", "u", PostCaption)

    assert "SECRET-DETAIL" not in str(failure.value)
    assert failure.value.__suppress_context__


def test_api_error_reports_only_its_kind(openrouter_http):
    _, answer = openrouter_http
    answer["status"] = 401

    with pytest.raises(LLMError) as failure:
        get_llm(_settings()).structured("s", "u", PostCaption)

    assert "401" in str(failure.value)
    assert "SECRET-DETAIL" not in str(failure.value)


def test_both_routes_share_the_sales_request_settings():
    anthropic = get_llm(_settings(llm_provider="anthropic"))._model
    openrouter = get_llm(_settings())._model
    assert (anthropic.max_retries, anthropic.default_request_timeout) == (3, 30.0)
    assert (openrouter.max_retries, openrouter.request_timeout) == (3, 30_000)
    assert anthropic.thinking == {"type": "disabled"}


def test_daily_budget():
    limits.check_daily_budget(1_000)
    limits.record_usage(1_000)
    with pytest.raises(limits.LimitExceeded, match="Daily AI limit reached"):
        limits.check_daily_budget(1_000)


def test_rate_limit_is_per_feature():
    for _ in range(limits.AI_MAX_REQUESTS):
        limits.check_rate_limit("one")
    with pytest.raises(limits.LimitExceeded, match="Too many requests"):
        limits.check_rate_limit("one")
    limits.check_rate_limit("two")


def test_api_answers_429_with_the_reason():
    from athena.api.app import create_app
    from athena.api.deps import get_settings
    app = create_app(Settings(_env_file=None, db_auto_create=False, serve_frontend=False))
    app.dependency_overrides[get_settings] = lambda: _settings(daily_token_limit=10)
    limits.record_usage(10)

    reply = TestClient(app).get("/research/internet-trends")

    assert reply.status_code == 429
    assert "Daily AI limit reached" in reply.json()["detail"]


def test_anthropic_route_still_counts_tokens_with_thinking_off(monkeypatch):
    sent: list[httpx.Request] = []

    def send(_client, request, **_kwargs):
        sent.append(request)
        return httpx.Response(200, request=request, json={
            "id": "msg-test", "type": "message", "role": "assistant", "model": "claude-sonnet-5",
            "content": [{"type": "tool_use", "id": "toolu-1", "name": "PostCaption",
                         "input": {"caption": "Fresh bread", "hashtags": []}}],
            "stop_reason": "tool_use", "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 20}})

    monkeypatch.setattr(httpx.Client, "send", send)

    result = get_llm(_settings(llm_provider="anthropic")).structured("s", "u", PostCaption)

    assert result.caption == "Fresh bread"
    assert sent[0].url.host == "api.anthropic.com"
    assert json.loads(sent[0].content)["thinking"] == {"type": "disabled"}
    assert limits.tokens_used_today() == 120


def test_smoke_test_reports_each_check(openrouter_http, monkeypatch, capsys):
    from athena.ai import smoke_test
    monkeypatch.setattr(smoke_test, "_openrouter_host", lambda *_: "Anthropic")

    assert smoke_test.run_route(_settings(), "openrouter")

    printed = capsys.readouterr().out
    assert printed.count("PASS") == 3 and "FAIL" not in printed
