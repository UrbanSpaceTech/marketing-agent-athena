from fastapi import APIRouter, Depends, HTTPException, Query

from athena.api import schemas
from athena.api.deps import get_settings
from athena.config import Settings
from athena.features import chats
from athena.logging_setup import get_logger

log = get_logger("athena.api.chats")

router = APIRouter(prefix="/chats", tags=["chats"])

UNREADABLE = "The Sales chats could not be read."


def _read(load):
    """Run one read. A failure is logged by its kind only: the message can name the server."""
    try:
        return load()
    except Exception as exc:
        log.warning("sales chats could not be read", extra={"reason": type(exc).__name__})
        return None


@router.get("", response_model=schemas.ChatList, summary="WhatsApp chats, newest first (no AI)")
def chat_list(limit: int = Query(chats.PAGE, ge=1, le=100), offset: int = Query(0, ge=0),
              settings: Settings = Depends(get_settings)):
    """Read from the Sales agent's database. `status` is `off` when SALES_DATABASE_URL is not
    set, `error` when it cannot be read, and `live` otherwise."""
    if not settings.sales_database_url:
        return {"status": "off"}
    found = _read(lambda: chats.list_chats(settings.sales_database_url, limit, offset))
    if found is None:
        return {"status": "error", "message": UNREADABLE}
    return {"status": "live", "items": found[0], "total": found[1]}


@router.get("/{chat_id}", response_model=schemas.ChatOut, summary="The messages of one chat")
def chat(chat_id: str, settings: Settings = Depends(get_settings)):
    if not settings.sales_database_url:
        raise HTTPException(status_code=503, detail="Customer chats are not connected.")
    found = _read(lambda: chats.chat_messages(settings.sales_database_url, chat_id))
    if found is None:
        raise HTTPException(status_code=503, detail=UNREADABLE)
    if not found:
        raise HTTPException(status_code=404, detail="There is no such chat.")
    return {"items": found}
