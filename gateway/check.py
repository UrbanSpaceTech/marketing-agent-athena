"""Connection test for the deployed marketing gateway, run from your own computer:

    uv run --with httpx python gateway/check.py https://orchestrator-marketing.example.com/mcp
    ... --ask       also ask one real question (competitors: read-only, free)
    ... --key       the gateway is in GATEWAY_AUTH=key mode

It asks for the service token (or key) with hidden input, so nothing lands in your shell history, and
never prints it. It checks that a call WITHOUT credentials is turned away, that a call with them lists
the seven tools, and optionally that a question gets an answer. It sends the credentials in exactly
the single header Copilot Studio will send, so a pass here means the Cloudflare side is right.
"""

import argparse
import getpass
import json
import sys
import time
from urllib.parse import urlsplit

import httpx

MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
TOOLS = {
    "social_summary",
    "top_posts",
    "google_reviews",
    "competitors",
    "website_search",
    "customer_questions",
    "saved_summary",
}


def access_header_value(client_id: str, client_secret: str) -> str:
    """The value of Cloudflare's single-header service token: the two parts as one JSON object."""
    return json.dumps({"cf-access-client-id": client_id, "cf-access-client-secret": client_secret})


def _rpc(client: httpx.Client, url: str, method: str, params: dict, headers: dict) -> httpx.Response:
    return client.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)


def _result(response: httpx.Response) -> dict | None:
    try:
        return response.json()["result"]
    except (ValueError, KeyError, TypeError):
        return None


def run_checks(url: str, auth_headers: dict, *, ask: bool = False, out=print) -> bool:
    """Prints PASS/FAIL lines with a hint for each failure. Returns True when everything passed."""
    # Redirects are not followed: a redirect to a login page is an answer in itself.
    with httpx.Client(timeout=60.0, follow_redirects=False) as client:
        bare = _rpc(client, url, "tools/list", {}, MCP_HEADERS)
        if bare.status_code == 200:
            out("FAIL  a call WITHOUT credentials was accepted. Take the hostname down and check its protection.")
            return False
        out(f"PASS  without credentials it is turned away (HTTP {bare.status_code})")

        headers = {**MCP_HEADERS, **auth_headers}
        listed = _rpc(client, url, "tools/list", {}, headers)
        names = {t.get("name") for t in (_result(listed) or {}).get("tools") or []}
        if listed.status_code != 200 or names != TOOLS:
            out(f"FAIL  with credentials it did not list the seven tools (HTTP {listed.status_code}). {_hint(listed)}")
            return False
        out("PASS  with credentials it offers the seven read-only tools")

        if not ask:
            return True
        started = time.monotonic()
        answered = _rpc(client, url, "tools/call", {"name": "competitors", "arguments": {}}, headers)
        seconds = round(time.monotonic() - started, 1)
        result = _result(answered)
        if answered.status_code != 200 or not result:
            out(f"FAIL  competitors got no reply (HTTP {answered.status_code}, {seconds}s). {_hint(answered)}")
            return False
        text = "".join(part.get("text", "") for part in result.get("content", []))
        if result.get("isError"):
            out(f"FAIL  the marketing agent could not answer ({seconds}s): {text}")
            return False
        out(f"PASS  competitors answered in {seconds}s:\n{text}")
        return True


def _hint(response: httpx.Response) -> str:
    if response.status_code in (301, 302):
        return "Redirected to a login page: the Access policy action must be Service Auth, and the single header set."
    if response.status_code == 403:
        if "cf-mitigated" in response.headers:
            return "Cloudflare challenged the request (bot protection): see Security -> Events."
        return "Refused by Cloudflare: check the token, the Access policy and Security -> Events."
    if response.status_code == 401:
        return "Credentials not accepted: check the token/key, and for Access the AUD tag on the server."
    if response.status_code == 429:
        return "Blocked for too many failed attempts: wait a few minutes."
    if response.status_code in (502, 503, 530):
        return "The gateway is not reachable: check the tunnel hostname and `docker logs marketing-orchestrator-gateway`."
    return "Check `docker logs marketing-orchestrator-gateway` on the server."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Test the deployed marketing gateway.")
    parser.add_argument("url", help="the gateway URL, ending in /mcp")
    parser.add_argument("--key", action="store_true", help="the gateway uses its own key (GATEWAY_AUTH=key)")
    parser.add_argument("--header-name", default="Authorization", help="Access single-header name (default Authorization)")
    parser.add_argument("--ask", action="store_true", help="also ask one real question (competitors)")
    args = parser.parse_args(argv)

    parts = urlsplit(args.url)
    if parts.scheme != "https" and parts.hostname not in LOCAL_HOSTS:
        print("Use an https:// URL, so the credentials are not sent in the clear.")
        return 2

    if args.key:
        auth_headers = {"X-Gateway-Key": getpass.getpass("Gateway key (hidden): ").strip()}
    else:
        client_id = getpass.getpass("Service token Client ID (hidden): ").strip()
        client_secret = getpass.getpass("Service token Client Secret (hidden): ").strip()
        auth_headers = {args.header_name: access_header_value(client_id, client_secret)}

    try:
        return 0 if run_checks(args.url, auth_headers, ask=args.ask) else 1
    except httpx.HTTPError as exc:
        print(f"FAIL  could not connect: {type(exc).__name__}. Is the hostname in DNS and the tunnel running?")
        return 1


if __name__ == "__main__":
    sys.exit(main())
