from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from athena.api import schemas
from athena.api.deps import get_settings
from athena.config import Settings
from athena.features import chats, dms
from athena.features.period import Period, make_period
from athena.logging_setup import get_logger

log = get_logger("athena.api.chats")

router = APIRouter(prefix="/chats", tags=["chats"])

Channel = Literal["whatsapp", "facebook", "instagram"]
UNREADABLE = {"whatsapp": "The Sales chats could not be read.",
              "facebook": "Facebook messages could not be read from Zoho Social.",
              "instagram": "Instagram messages could not be read from Zoho Social."}


def asked_period(days: int | None = None, start: date | None = None,
                 end: date | None = None) -> Period | None:
    """`days` (30, 90 or 365), or `start` and `end`. None when nothing is asked for."""
    if days is None and start is None and end is None:
        return None
    period = make_period(days, start, end, datetime.now(timezone.utc))
    if period is None:
        raise HTTPException(status_code=422, detail="These dates cannot be used.")
    return period


def _connected(settings: Settings, channel: str) -> bool:
    if channel == "whatsapp":
        return bool(settings.sales_database_url)
    return dms.connected(settings)


def _read(channel: str, load):
    """Run one read. A failure is logged by its kind only: the message can name the server."""
    try:
        return load()
    except Exception as exc:
        log.warning("chats could not be read",
                    extra={"channel": channel, "reason": type(exc).__name__})
        return None


@router.get("", response_model=schemas.ChatList, summary="Customer chats, newest first (no AI)")
def chat_list(channel: Channel = "whatsapp", limit: int = Query(chats.PAGE, ge=1, le=100),
              offset: int = Query(0, ge=0), period: Period | None = Depends(asked_period),
              settings: Settings = Depends(get_settings)):
    """WhatsApp is read from the Sales agent's database, Facebook and Instagram from Zoho Social.
    `status` is `off` when that source is not set up, `error` when it cannot be read, and `live`
    otherwise. `partial` means Zoho would not hand over the older conversations.
    With a period, only chats with a message in it are listed."""
    if not _connected(settings, channel):
        return {"status": "off"}
    if channel == "whatsapp":
        when = (period.since, period.until) if period else ()
        found = _read(channel, lambda: (
            *chats.list_chats(settings.sales_database_url, limit, offset, *when), False))
    else:
        found = _read(channel, lambda: dms.list_chats(settings, channel, limit, offset, period))
    if found is None:
        return {"status": "error", "message": UNREADABLE[channel]}
    return {"status": "live", "items": found[0], "total": found[1], "partial": found[2]}


@router.post("/refresh", status_code=204, summary="Read Facebook and Instagram again next time")
def refresh():
    dms.forget()
    return Response(status_code=204)


# `:path` because Instagram's conversation ids can hold a slash.
@router.get("/{chat_id:path}", response_model=schemas.ChatOut, summary="The messages of one chat")
def chat(chat_id: str, channel: Channel = "whatsapp", settings: Settings = Depends(get_settings)):
    if not _connected(settings, channel):
        raise HTTPException(status_code=503, detail="Customer chats are not connected.")
    if channel == "whatsapp":
        found = _read(channel, lambda: chats.chat_messages(settings.sales_database_url, chat_id))
    else:
        found = _read(channel, lambda: dms.chat_messages(settings, channel, chat_id))
    if found is None:
        raise HTTPException(status_code=503, detail=UNREADABLE[channel])
    if not found:
        raise HTTPException(status_code=404, detail="There is no such chat.")
    return {"items": found}
