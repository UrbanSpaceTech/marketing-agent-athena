"""The connection to the Zoho Social MCP server: the saved sign-in and calls to its read tools.

The server URL embeds a secret key, so nothing here logs it or lets it into an error message.
"""
import asyncio
import json
import logging
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

TOKEN_DIR = Path.home() / ".athena" / "zoho_mcp_oauth"
# Fixed, so the redirect address registered on the first sign-in stays valid on later runs.
CALLBACK_PORT = 8917
SIGN_IN_HINT = ("sign in again with: python -m athena.zoho_signin on a server, or "
                "uv run python scripts/zoho_mcp_probe.py on your own computer")
# These libraries log request and sign-in addresses, which carry the server URL.
_QUIET = {"fastmcp": logging.CRITICAL, "mcp": logging.CRITICAL,
          "httpx": logging.WARNING, "httpx2": logging.WARNING,
          "httpcore": logging.WARNING, "httpcore2": logging.WARNING}


def redact(text: str, url: str) -> str:
    """Remove the server URL, and the key inside it, from anything about to be shown."""
    parts = urlsplit(url)
    secrets = {url, parts.query}
    secrets.update(value for _, value in parse_qsl(parts.query))
    # The key may sit in the path instead; long segments are treated as secret.
    secrets.update(segment for segment in parts.path.split("/") if len(segment) >= 16)
    for secret in sorted(filter(None, secrets), key=len, reverse=True):
        text = text.replace(secret, "<redacted>")
    return text


def describe(exc: BaseException) -> str:
    """Name an error, unwrapping the exception groups async transports raise."""
    nested = getattr(exc, "exceptions", None)
    if nested:
        return "; ".join(describe(e) for e in nested)
    return f"{type(exc).__name__}: {exc}"


def quiet_libraries() -> None:
    for name, level in _QUIET.items():
        logging.getLogger(name).setLevel(level)


def saved_signin(interactive: bool, provider=None):
    """OAuth that keeps its tokens on disk. Unless `interactive`, a missing or expired
    sign-in raises instead of opening a browser, which a server job cannot answer.
    `provider` is an OAuth subclass that asks for approval some other way."""
    from fastmcp.client.auth import OAuth
    from key_value.aio.stores.filetree import (FileTreeStore,
                                               FileTreeV1CollectionSanitizationStrategy,
                                               FileTreeV1KeySanitizationStrategy)

    class StoredOnly(OAuth):
        async def redirect_handler(self, authorization_url: str) -> None:
            raise RuntimeError(f"Zoho Social sign-in needed; {SIGN_IN_HINT}")

    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    # The store's keys are URLs, which are not legal file names without sanitizing.
    store = FileTreeStore(
        data_directory=TOKEN_DIR,
        key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(TOKEN_DIR),
        collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(TOKEN_DIR))
    provider = provider or (OAuth if interactive else StoredOnly)
    return provider(token_storage=store, callback_port=CALLBACK_PORT)


class ZohoSocialSession:
    """An open connection, limited to Zoho Social's read tools."""

    def __init__(self, client):
        self._client = client

    async def get(self, tool: str, *, headers: dict | None = None, query: dict | None = None,
                  path: dict | None = None) -> dict:
        """Call one read tool and return the API's response body."""
        if not tool.startswith("get"):
            raise ValueError(f"not a read tool: {tool}")
        arguments = {key: value for key, value in
                     (("headers", headers), ("query_params", query), ("path_variables", path))
                     if value}
        result = await self._client.call_tool("ZohoMCP_executeTool", {"body": {
            "service_name": "ZohoSocial", "tool_name": tool, "arguments": arguments}},
            raise_on_error=False)
        content = result.structured_content
        if content is None:
            text = " ".join(getattr(block, "text", "") for block in result.content)
            try:
                content = json.loads(text)
            except ValueError:
                raise RuntimeError(f"{tool}: {text[:200]}") from None
        status = content.get("status") if isinstance(content, dict) else None
        if result.is_error or (isinstance(status, int) and status >= 400):
            raise RuntimeError(f"{tool} failed: {json.dumps(content)[:300]}")
        data = content.get("data", content) if isinstance(content, dict) else content
        return data if isinstance(data, dict) else {"data": data}


def run(url: str, work, *, interactive: bool = False, provider=None, timeout: float = 60):
    """Open a connection, await `work(session)` and return its result."""
    if not url:
        raise RuntimeError("ZOHO_MCP_URL is not set; add it to backend/.env")

    async def _run():
        from fastmcp import Client
        from fastmcp.client.transports import StreamableHttpTransport

        # Uncompressed: a gzipped Zoho reply has arrived truncated and dropped the connection.
        transport = StreamableHttpTransport(url, headers={"Accept-Encoding": "identity"},
                                            auth=saved_signin(interactive, provider))
        async with Client(transport, timeout=timeout) as client:
            return await work(ZohoSocialSession(client))

    quiet_libraries()
    try:
        return asyncio.run(_run())
    except Exception as exc:
        # `from None`: the original traceback names the server URL.
        raise RuntimeError(redact(describe(exc), url)) from None
