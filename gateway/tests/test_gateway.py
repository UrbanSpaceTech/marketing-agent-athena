"""The gateway, with a stand-in for the marketing app. It needs its own packages (mcp below 2,
unlike the app), so run it apart from the backend's tests:

    uv run --no-project --isolated --with "mcp>=1.9,<2" --with "pyjwt[crypto]>=2.8" \
        --with "httpx>=0.28" --with "uvicorn>=0.32" --with pytest pytest gateway/tests
"""
import json
import sys
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketing_gateway.app import ConfigError, create_app, load_config  # noqa: E402

GATEWAY_KEY = "g" * 40
APP_KEY = "a" * 40
ENV = {"GATEWAY_AUTH": "key", "GATEWAY_API_KEY": GATEWAY_KEY, "ORCHESTRATOR_API_KEY": APP_KEY}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
           "X-Gateway-Key": GATEWAY_KEY}
TOOLS = {"social_summary", "top_posts", "google_reviews", "competitors", "website_search",
         "customer_questions", "saved_summary"}


def rpc(web, method, params, headers=HEADERS):
    return web.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                    headers=headers)


def gateway(reply=None, asked=None):
    def app(request):
        if asked is not None:
            asked.append((str(request.url), request.headers.get("x-orchestrator-key"),
                          json.loads(request.content)))
        return reply or httpx.Response(200, json={"data": {"ok": True}})

    return TestClient(create_app(load_config(ENV), transport=httpx.MockTransport(app)))


def call(web, tool, arguments=None):
    reply = rpc(web, "tools/call", {"name": tool, "arguments": arguments or {}})
    assert reply.status_code == 200, reply.text
    result = reply.json()["result"]
    return result.get("isError", False), result["content"][0]["text"]


def test_it_will_not_start_half_configured():
    for env in ({}, {**ENV, "ORCHESTRATOR_API_KEY": "short"}, {**ENV, "GATEWAY_API_KEY": APP_KEY},
                {"GATEWAY_AUTH": "access", "ORCHESTRATOR_API_KEY": APP_KEY}):
        with pytest.raises(ConfigError):
            load_config(env)


def test_nothing_is_listed_without_signing_in():
    with gateway() as web:
        assert web.get("/health").json() == {"status": "ok"}
        assert rpc(web, "tools/list", {}, headers={"Accept": "application/json"}).status_code == 401


def test_it_offers_the_seven_read_only_tools():
    with gateway() as web:
        listed = rpc(web, "tools/list", {}).json()["result"]["tools"]
    assert {t["name"] for t in listed} == TOOLS


def test_a_question_is_passed_to_the_app_with_its_key_and_only_what_was_asked():
    asked = []
    with gateway(asked=asked) as web:
        error, text = call(web, "top_posts", {"channel": "instagram"})
    assert not error and json.loads(text) == {"ok": True}
    assert asked == [("http://athena-api:8000/orchestrator/top_posts", APP_KEY, {"channel": "instagram"})]


@pytest.mark.parametrize("status, detail, shown", [
    (429, "The marketing agent is at its limit. Try again in a minute.", "at its limit"),
    (401, "Not allowed.", "connection is not available"),
    (500, "a stack trace", "connection is not available"),
])
def test_only_the_apps_messages_for_people_are_passed_on(status, detail, shown):
    with gateway(reply=httpx.Response(status, json={"detail": detail})) as web:
        error, text = call(web, "competitors")
    assert error and shown in text and "stack trace" not in text
