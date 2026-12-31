"""`POST /orchestrator/<tool>`: the read-only door for the Copilot Studio Orchestrator.

Reached only through the MCP gateway (`gateway/`), over the Docker network, with
ORCHESTRATOR_API_KEY in `X-Orchestrator-Key`. With no key, or a short one, it answers 503:
removing the key and recreating the container switches the connection off. The questions it
answers are in athena.features.orchestrator.
"""
import hmac
import threading
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from athena.api.deps import get_session, get_settings
from athena.config import Settings
from athena.features.orchestrator import TOOLS
from athena.logging_setup import get_logger

MIN_KEY_LENGTH = 32
MAX_PER_MINUTE = 10          # one person asking in a chat; a few a minute is already a lot
FAIL_MAX = 10
FAIL_WINDOW_SECONDS = 300
MAX_BODY_BYTES = 2_000

log = get_logger("athena.orchestrator")
router = APIRouter(prefix="/orchestrator", tags=["orchestrator"])

_lock = threading.Lock()
_failures: dict[str, list[float]] = {}
_calls: list[float] = []


def reset_limits() -> None:
    """For tests: forget every failed attempt and every call."""
    with _lock:
        _failures.clear()
        _calls.clear()


def _guard(request: Request, x_orchestrator_key: str = Header(""),
           settings: Settings = Depends(get_settings)) -> None:
    key = settings.orchestrator_api_key
    if len(key) < MIN_KEY_LENGTH:
        raise HTTPException(503, "The Orchestrator connection is not enabled on this server.")
    # The gateway passes on Cloudflare's view of who called.
    who = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()[:64]
           or (request.client.host if request.client else "unknown"))
    now = time.monotonic()
    with _lock:
        recent = [t for t in _failures.get(who, []) if now - t < FAIL_WINDOW_SECONDS]
        if len(recent) >= FAIL_MAX:
            raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
        if not hmac.compare_digest(x_orchestrator_key.encode(), key.encode()):
            if len(_failures) > 1_000:
                _failures.clear()
            _failures[who] = [*recent, now]
            raise HTTPException(401, "Not allowed.")
        _failures.pop(who, None)
        _calls[:] = [t for t in _calls if now - t < 60]
        if len(_calls) >= MAX_PER_MINUTE:
            raise HTTPException(429, "The marketing agent is at its limit. Try again in a minute.")
        _calls.append(now)
    try:
        length = int(request.headers.get("content-length") or 0)
    except ValueError:
        length = MAX_BODY_BYTES + 1
    if length > MAX_BODY_BYTES:
        raise HTTPException(413, "That request is too long.")


@router.post("/{tool}", dependencies=[Depends(_guard)],
             summary="Answer one of the Orchestrator's read-only questions")
def ask(tool: str, args: dict | None = Body(None), settings: Settings = Depends(get_settings),
        session: Session = Depends(get_session)) -> dict:
    if tool not in TOOLS:
        raise HTTPException(404, f"There is no tool called {tool[:40]}.")
    shape, answer = TOOLS[tool]
    try:
        asked = shape.model_validate(args or {})
    except ValidationError as exc:
        wrong = ", ".join(dict.fromkeys(str(e["loc"][0]) for e in exc.errors() if e["loc"]))
        raise HTTPException(422, f"{tool} cannot take that value for: {wrong[:100]}.") from None
    log.info("orchestrator question", extra={"tool": tool})
    return {"data": answer(session, settings, asked, datetime.now(timezone.utc))}
