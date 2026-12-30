"""Facebook and Instagram messages, read from Zoho Social when they are asked for.

Nothing is stored: what was read is held in memory for an hour, or until Refresh.
Only Zoho's read tools are used, so nothing can be sent or changed.
"""
import threading
import time
from datetime import datetime

from athena.adapters import zoho_mcp
from athena.adapters.zoho_social import ZohoSocialAdapter, _from_millis
from athena.config import Settings
from athena.features.chats import PREVIEW, display_name
from athena.features.period import Period

NETWORKS = {"facebook": "facebookpage", "instagram": "instagram"}
# Instagram fails part of the way through; smaller pages get further before it does.
PAGE_SIZE = {"facebook": "10", "instagram": "5"}
LIST_PAGES = 12
MESSAGE_PAGES = 5           # of ten messages each
KEEP_SECONDS = 3600
NOT_SHOWN = "Open in Zoho Social to see this"

_kept: dict[tuple, tuple[float, object]] = {}
_lock = threading.Lock()    # also stops two people starting the same slow read


class ZohoFailed(RuntimeError):
    """Zoho answered with an error. It does that in a reply marked as a success."""


def connected(settings: Settings) -> bool:
    return (settings.social_provider == "zoho_social" and bool(settings.zoho_mcp_url)
            and settings.source_mode_for("zoho_social") == "live")


def forget() -> None:
    with _lock:
        _kept.clear()


def _keep(key: tuple, read):
    with _lock:
        held = _kept.get(key)
        if held and time.monotonic() - held[0] < KEEP_SECONDS:
            return held[1]
        value = read()
        _kept[key] = (time.monotonic(), value)
        return value


async def _pages(zoho, tool: str, head: dict, query: dict, cap: int) -> tuple[list, bool]:
    """(every item, whether Zoho stopped early). A failure on the first page raises."""
    items, cursor = [], None
    for page in range(cap):
        body = await zoho.get(tool, headers=head,
                              query={**query, **({"cursor": cursor} if cursor else {})})
        data = body.get("data")
        if not isinstance(data, list):
            if page:
                return items, True
            raise ZohoFailed(f"{tool} returned no list")
        items += data
        cursor = body.get("cursor")
        if not data or not cursor:
            break
    return items, False


def _zoho(settings: Settings, work):
    """Await `work(zoho, headers)` over one connection to Zoho Social."""
    async def run(zoho):
        # Which account to read does not change between reads, so it is looked up once.
        if ("account",) not in _kept:
            _kept[("account",)] = (0.0, await ZohoSocialAdapter._find_brand(zoho))
        portal, brand = _kept[("account",)][1]
        return await work(zoho, {"portal": portal, "brand_id": brand})

    return zoho_mcp.run(settings.zoho_mcp_url, run)


def _words(message: dict) -> str:
    if message.get("can_show") is False or message.get("is_unsupported"):
        return NOT_SHOWN
    if message.get("message"):
        return message["message"]
    if message.get("shares"):
        return "[Shared post]"
    if message.get("attachments"):
        return "[Photo or file]"
    return NOT_SHOWN


def _message(message: dict, customer_id: str) -> dict:
    theirs = (message.get("from") or {}).get("id") == customer_id
    return {"sender": "customer" if theirs else "team", "name": "", "text": _words(message),
            "at": _from_millis(message["created_time"])}


def _conversations(settings: Settings, channel: str) -> tuple[list[dict], bool]:
    def read():
        async def work(zoho, head):
            return await _pages(zoho, "getSocialConversations", head,
                                {"network": NETWORKS[channel], "limit": PAGE_SIZE[channel]},
                                LIST_PAGES)

        found, partial = _zoho(settings, work)
        chats = {}
        for item in found:
            customer = item.get("from") or {}
            if not item.get("messages"):
                continue
            last = max((_message(m, customer.get("id")) for m in item["messages"]),
                       key=lambda m: m["at"])
            chats[item["id"]] = {
                "id": item["id"], "customer_id": customer.get("id"),
                "full_name": customer.get("name") or "", "name": display_name(customer.get("name")),
                "last_at": last["at"], "last_from": last["sender"],
                "last_text": " ".join(last["text"].split())[:PREVIEW]}
        return sorted(chats.values(), key=lambda c: c["last_at"], reverse=True), partial

    return _keep(("list", channel), read)


def _threads(settings: Settings, channel: str, chats: list[dict]) -> dict[str, list[dict]]:
    """Each conversation's messages, oldest first. Those not held are read over one connection."""
    def held(chat):
        entry = _kept.get(("chat", channel, chat["id"]))
        return entry and time.monotonic() - entry[0] < KEEP_SECONDS

    with _lock:
        missing = [c for c in chats if not held(c)]

        async def work(zoho, head):
            for chat in missing:
                found, _ = await _pages(zoho, "getSocialMessages", head, {
                    "network": NETWORKS[channel], "limit": "10", "conversation_id": chat["id"],
                    "connection_id": chat["customer_id"]}, MESSAGE_PAGES)
                messages = sorted((_message(m, chat["customer_id"]) for m in found),
                                  key=lambda m: m["at"])
                _kept[("chat", channel, chat["id"])] = (time.monotonic(), messages)

        if missing:
            _zoho(settings, work)
        return {c["id"]: _kept[("chat", channel, c["id"])][1] for c in chats}


def _within(settings: Settings, channel: str, chats: list[dict], period: Period) -> list[dict]:
    """The conversations with a message in the period, each shown by its last one then."""
    # The list gives only the newest message. A conversation that went on after the period
    # has to be opened to see whether it was also active during it.
    later = [c for c in chats if c["last_at"] >= period.until]
    threads = _threads(settings, channel, later)
    found = [c for c in chats if period.holds(c["last_at"])]
    for chat in later:
        then = [m for m in threads[chat["id"]] if period.holds(m["at"])]
        if then:
            found.append({**chat, "last_at": then[-1]["at"], "last_from": then[-1]["sender"],
                          "last_text": " ".join(then[-1]["text"].split())[:PREVIEW]})
    return sorted(found, key=lambda c: c["last_at"], reverse=True)


def list_chats(settings: Settings, channel: str, limit: int, offset: int,
               period: Period | None = None) -> tuple[list[dict], int, bool]:
    """A page of conversations, how many there are, and whether Zoho held some back."""
    chats, partial = _conversations(settings, channel)
    if period:
        chats = _within(settings, channel, chats, period)
    shown = ("id", "name", "last_at", "last_from", "last_text")
    return [{k: c[k] for k in shown} for c in chats[offset:offset + limit]], len(chats), partial


def conversations_in(settings: Settings, channel: str, period: Period) -> list[dict]:
    """Every conversation that may have been active then: the customer's full name and
    the messages from the period."""
    chats, _ = _conversations(settings, channel)
    chats = [c for c in chats if c["last_at"] >= period.since]
    threads = _threads(settings, channel, chats)
    return [{"name": c["full_name"],
             "messages": [m for m in threads[c["id"]] if period.holds(m["at"])]} for c in chats]


def chat_messages(settings: Settings, channel: str, chat_id: str) -> list[dict]:
    """One conversation, oldest first. Empty if there is no such conversation."""
    chats, _ = _conversations(settings, channel)
    chat = next((c for c in chats if c["id"] == chat_id), None)
    return _threads(settings, channel, [chat])[chat_id] if chat else []
