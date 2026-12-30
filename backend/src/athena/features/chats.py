"""WhatsApp chats, read from the Sales agent's database when the tab is opened.

Sales collects them from Zoho SalesIQ. Nothing is copied here or changed there: the connection
is read-only, and only the columns in deploy/sales_chats_readonly.sql are ever asked for, so
phone numbers and raw events stay in Sales.
"""
import re
import threading
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

PAGE = 30            # chats listed at a time
MESSAGES = 500       # of one chat, newest kept
PREVIEW = 160
_SENDERS = {"visitor": "customer", "operator": "team", "bot": "bot"}
_PHONE_LIKE = re.compile(r"^\+?[\d\s().\-]{7,}$")

# A message with nothing in it (a system event) is not shown or counted.
_SHOWN = """FROM salesiq_messages m
    WHERE m.deleted_at IS NULL AND coalesce(m.text, '') <> ''
      AND NOT EXISTS (SELECT 1 FROM salesiq_conversation_state s
                      WHERE s.conversation_id = m.conversation_id AND s.deleted_at IS NOT NULL)"""

_WITHIN = " AND m.occurred_at >= :since AND m.occurred_at < :until"
EVER = datetime(1970, 1, 1, tzinfo=timezone.utc)
FOREVER = datetime(9999, 1, 1, tzinfo=timezone.utc)

_engines: dict[str, Engine] = {}
_lock = threading.Lock()


def engine_for(url: str) -> Engine:
    with _lock:
        engine = _engines.get(url)
        if engine is None:
            # Sales writes its URL both ways; only the psycopg 3 driver is installed here.
            full = url.replace("postgresql://", "postgresql+psycopg://", 1)
            engine = _engines[url] = create_engine(full, pool_pre_ping=True, connect_args={
                "connect_timeout": 10, "options": "-c default_transaction_read_only=on"})
        return engine


def forget_engines() -> None:
    with _lock:
        for engine in _engines.values():
            engine.dispose()
        _engines.clear()


def display_name(name: str | None) -> str:
    """The customer's name. Where that is only their number, all but the end is hidden."""
    name = (name or "").strip()
    if _PHONE_LIKE.match(name):
        return "Customer ··" + re.sub(r"\D", "", name)[-4:]
    return name or "Customer"


def list_chats(url: str, limit: int = PAGE, offset: int = 0, since: datetime = EVER,
               until: datetime = FOREVER) -> tuple[list[dict], int]:
    """The chats with a message in that time, newest first, and how many there are in all."""
    when = {"since": since, "until": until}
    with engine_for(url).connect() as conn:
        total = conn.execute(text(
            f"SELECT count(DISTINCT m.conversation_id) {_SHOWN}{_WITHIN}"), when).scalar_one()
        page = conn.execute(text(
            f"SELECT m.conversation_id AS id, max(m.occurred_at) AS last_at {_SHOWN}{_WITHIN} "
            "GROUP BY m.conversation_id ORDER BY last_at DESC, id LIMIT :limit OFFSET :offset"),
            {**when, "limit": limit, "offset": offset}).all()
        ids = {"ids": [row.id for row in page]}
        last = {row.conversation_id: row for row in conn.execute(text(
            "SELECT DISTINCT ON (m.conversation_id) m.conversation_id, m.sender_type, m.text "
            f"{_SHOWN}{_WITHIN} AND m.conversation_id = ANY(:ids) "
            "ORDER BY m.conversation_id, m.occurred_at DESC, m.message_id DESC"), {**ids, **when})}
        names = dict(conn.execute(text(
            "SELECT conversation_id, visitor_name FROM salesiq_conversation_state "
            "WHERE conversation_id = ANY(:ids) AND coalesce(visitor_name, '') <> ''"), ids).all())
        unnamed = {"ids": [i for i in ids["ids"] if i not in names]}
        names.update(conn.execute(text(
            "SELECT DISTINCT ON (m.conversation_id) m.conversation_id, m.sender_name "
            f"{_SHOWN} AND m.conversation_id = ANY(:ids) AND m.sender_type = 'visitor' "
            "AND coalesce(m.sender_name, '') <> '' "
            "ORDER BY m.conversation_id, m.occurred_at DESC"), unnamed).all())
    return [{"id": row.id, "name": display_name(names.get(row.id)), "last_at": row.last_at,
             "last_from": _SENDERS.get(last[row.id].sender_type, ""),
             "last_text": " ".join(last[row.id].text.split())[:PREVIEW]} for row in page], total


def chat_messages(url: str, chat_id: str) -> list[dict]:
    """One chat, oldest first. Empty if there is no such chat."""
    with engine_for(url).connect() as conn:
        rows = conn.execute(text(
            "SELECT m.sender_type, m.sender_name, m.text, m.occurred_at "
            f"{_SHOWN} AND m.conversation_id = :id "
            "ORDER BY m.occurred_at DESC, m.message_id DESC LIMIT :cap"),
            {"id": chat_id, "cap": MESSAGES}).all()
    # Only staff are named message by message; the customer is named once, at the top.
    return [{"sender": _SENDERS.get(row.sender_type, ""), "text": row.text, "at": row.occurred_at,
             "name": (row.sender_name or "") if row.sender_type == "operator" else ""}
            for row in reversed(rows)]


def customer_messages(url: str, since: datetime, until: datetime = FOREVER) -> list[dict]:
    """What customers wrote in that time, by chat, with the names each chat goes by."""
    with engine_for(url).connect() as conn:
        rows = conn.execute(text(
            "SELECT m.conversation_id, m.sender_name, m.text, m.occurred_at "
            f"{_SHOWN}{_WITHIN} AND m.sender_type = 'visitor' "
            "ORDER BY m.occurred_at, m.message_id"), {"since": since, "until": until}).all()
        found: dict[str, dict] = {}
        for row in rows:
            chat = found.setdefault(row.conversation_id, {"names": [], "texts": []})
            chat["texts"].append(row.text)
            chat["last_at"] = row.occurred_at
            if row.sender_name and row.sender_name not in chat["names"]:
                chat["names"].append(row.sender_name)
        for chat_id, name in conn.execute(text(
                "SELECT conversation_id, visitor_name FROM salesiq_conversation_state "
                "WHERE conversation_id = ANY(:ids) AND visitor_name IS NOT NULL"),
                {"ids": list(found)}):
            found[chat_id]["names"].append(name)
    return list(found.values())
