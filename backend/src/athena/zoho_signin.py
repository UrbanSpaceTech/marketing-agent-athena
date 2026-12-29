"""Sign in to Zoho Social on a machine with no web browser, such as the server.

    docker exec -it athena-api python -m athena.zoho_signin

It prints a Zoho link. Open the link in a browser on any computer and approve. The browser
then fails to load a "localhost" page, which is expected: copy that page's address and paste
it here. The sign-in is saved where the app reads it.
"""
import asyncio
import sys
from urllib.parse import parse_qs, urlsplit

from athena.adapters import zoho_mcp
from athena.config import Settings

# Long enough for a person to open the link, sign in and paste the address back.
_WAIT_SECONDS = 900


def parse_callback(address: str) -> dict:
    """Read the approval code from the address Zoho sent the browser to."""
    query = {key: values[0] for key, values in parse_qs(urlsplit(address.strip()).query).items()}
    if "error" in query:
        raise RuntimeError(f"Zoho did not approve the sign-in: {query['error']}")
    if not query.get("code"):
        raise ValueError("that address has no approval code in it")
    return {"code": query["code"], "state": query.get("state"), "iss": query.get("iss")}


def _paste_provider(ask):
    """The library's OAuth, with the browser and its local listener swapped for copy and paste."""
    from fastmcp.client.auth import OAuth
    from mcp.shared.auth import AuthorizationCodeResult

    class Pasted(OAuth):
        async def redirect_handler(self, authorization_url: str) -> None:
            print("\n1. Open this link in your browser and approve access. It contains your "
                  "server key, so don't share or screenshot it.\n")
            print(authorization_url)
            print("\n2. The browser then says it can't reach \"localhost\". That is expected. "
                  "Copy the whole address from its address bar.")

        async def callback_handler(self) -> AuthorizationCodeResult:
            while True:
                address = await asyncio.to_thread(ask, "\n3. Paste it here and press Enter: ")
                try:
                    return AuthorizationCodeResult(**parse_callback(address))
                except ValueError as exc:
                    print(f"Try again: {exc}.")

    return Pasted


async def _nothing(_session) -> None:
    return None


def sign_in(url: str, ask=input) -> None:
    """Sign in by pasting, then check that the saved sign-in works without any help."""
    zoho_mcp.run(url, _nothing, provider=_paste_provider(ask), timeout=_WAIT_SECONDS)
    zoho_mcp.run(url, _nothing)


def main() -> int:
    url = Settings().zoho_mcp_url
    if not url:
        print("ZOHO_MCP_URL is not set.", file=sys.stderr)
        return 2
    try:
        sign_in(url)
    except RuntimeError as exc:  # run() has already removed the key from the message
        print(f"\nSign-in failed: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nSign-in cancelled.", file=sys.stderr)
        return 1
    print("\nSigned in. The sign-in is saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
