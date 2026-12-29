"""Live check of the Claude routes. Costs a fraction of a cent. Run from backend/:

    uv run python -m athena.ai.smoke_test
    uv run python -m athena.ai.smoke_test --routes openrouter

Needs LLM_MODE=live and the key for each route (CLAUDE_API_KEY and/or OPENROUTER_API_KEY). A route
without a key is skipped. Only made-up text is sent. One line per check with the model, tokens,
seconds and, on OpenRouter, the host that served the reply and what it charged.
"""
import argparse
import sys
import time

import httpx

from athena.ai.llm import LLMError, get_llm
from athena.ai.schemas import PostCaption
from athena.config import Settings

ROUTES = ("anthropic", "openrouter")
SYSTEM = "You write short social media captions."
USER = "Write one caption for a made-up bakery's new sourdough loaf, with two hashtags."


def _openrouter_host(generation_id: str | None, api_key: str) -> str | None:
    """Asks OpenRouter which host served a reply. The record can take a few seconds to appear."""
    if not generation_id:
        return None
    for _ in range(5):
        time.sleep(2)
        reply = httpx.get("https://openrouter.ai/api/v1/generation", params={"id": generation_id},
                          headers={"Authorization": f"Bearer {api_key}"}, timeout=15)
        if reply.status_code == 200:
            return reply.json().get("data", {}).get("provider_name")
    return None


def run_route(settings: Settings, route: str) -> bool:
    started = time.monotonic()
    try:
        llm = get_llm(settings.model_copy(update={"llm_provider": route}))
        result = llm.structured(SYSTEM, USER, PostCaption)
    except (LLMError, RuntimeError, ValueError) as exc:
        cause = exc.__context__  # only made-up text was sent, so the full message is safe to show
        detail = f": {str(cause)[:300]}" if cause else ""
        print(f"  FAIL  structured reply  {exc}{detail}")
        return False
    last = llm.usage.last
    ok = bool(result.caption)
    print(f"  {'PASS' if ok else 'FAIL'}  structured reply  {llm.usage.model}  "
          f"in={last.get('input_tokens')} out={last.get('output_tokens')}  "
          f"{time.monotonic() - started:.1f}s")
    if route != "openrouter":
        return ok

    thinking = last.get("reasoning_tokens") or 0
    print(f"  {'PASS' if not thinking else 'FAIL'}  thinking off      reasoning tokens={thinking}")
    host = last.get("host") or _openrouter_host(last.get("id"), settings.openrouter_api_key)
    print(f"  {'PASS' if host == 'Anthropic' else 'FAIL'}  served by         {host or 'unknown'}"
          + (f"  cost=${last['cost_usd']:.6f}" if last.get("cost_usd") is not None else ""))
    return ok and not thinking and host == "Anthropic"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Live check of the Claude routes.")
    parser.add_argument("--routes", nargs="+", choices=ROUTES, default=list(ROUTES))
    args = parser.parse_args(argv)

    settings = Settings()
    if settings.llm_mode != "live":
        print("Smoke test not run: LLM_MODE is not live.")
        return 2
    keys = {"anthropic": ("CLAUDE_API_KEY", settings.claude_api_key),
            "openrouter": ("OPENROUTER_API_KEY", settings.openrouter_api_key)}
    results = []
    for route in args.routes:
        name, value = keys[route]
        if not value:
            print(f"{route}: skipped, {name} is not set")
            continue
        print(f"{route}:")
        results.append(run_route(settings, route))
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
