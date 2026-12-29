"""The copy-and-paste Zoho sign-in, run against a stand-in server that requires OAuth."""
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastmcp import FastMCP
from fastmcp.server.auth.providers.in_memory import InMemoryOAuthProvider
from mcp.server.auth.settings import ClientRegistrationOptions

from athena import zoho_signin
from athena.adapters import zoho_mcp


@pytest.fixture()
def server_url(tmp_path, monkeypatch):
    # Never touch the real saved sign-in.
    monkeypatch.setattr(zoho_mcp, "TOKEN_DIR", tmp_path / "tokens")
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    auth = InMemoryOAuthProvider(
        base_url=base, client_registration_options=ClientRegistrationOptions(enabled=True))
    server = uvicorn.Server(uvicorn.Config(
        FastMCP("stand-in", auth=auth).http_app(), host="127.0.0.1", port=port,
        log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"{base}/mcp"
    server.should_exit = True
    thread.join(timeout=10)


def _approve(capsys) -> str:
    """Act as the person: open the printed link and return the address it leads to."""
    link = next(line for line in capsys.readouterr().out.splitlines() if line.startswith("http"))
    return httpx.get(link, follow_redirects=False).headers["location"]


def test_pasted_address_signs_in_and_is_saved(server_url, capsys):
    addresses = []

    def ask(_prompt):
        # The first paste is wrong, to check it asks again.
        if not addresses:
            addresses.append(_approve(capsys))
            return "not an address"
        return addresses[0]

    zoho_signin.sign_in(server_url, ask=ask)

    assert "Try again" in capsys.readouterr().out
    # A later run, as the worker does it, must not need anyone to approve anything.
    zoho_mcp.run(server_url, zoho_signin._nothing)


def test_without_a_sign_in_the_app_says_how_to_get_one(server_url):
    with pytest.raises(RuntimeError, match="python -m athena.zoho_signin"):
        zoho_mcp.run(server_url, zoho_signin._nothing)


def test_parse_callback():
    address = "  http://localhost:8917/callback?code=abc&state=xyz  "
    assert zoho_signin.parse_callback(address) == {"code": "abc", "state": "xyz", "iss": None}
    with pytest.raises(ValueError):
        zoho_signin.parse_callback("http://localhost:8917/callback")
    with pytest.raises(RuntimeError, match="access_denied"):
        zoho_signin.parse_callback("http://localhost:8917/callback?error=access_denied")
