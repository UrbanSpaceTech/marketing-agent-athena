"""What customers ask and what they are looking for, read from their chats.

Claude is called only when someone presses the button. It is sent customers' messages alone,
each chat under a number, with names, phone numbers, email addresses, postcodes and ID numbers
taken out. It says which chats each question or need came up in; the counting is done here.
"""
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from athena.ai.agents import resolve_agent_prompt
from athena.ai.llm import LLMClient
from athena.ai.schemas import ChatInsights, ChatTheme
from athena.config import Settings
from athena.db.models import AiSummary
from athena.features import chats, dms, summaries
from athena.features.period import Period, make_period
from athena.logging_setup import get_logger

log = get_logger("athena.chat_research")

DAYS = 30                # when no period is asked for
MESSAGE_CHARS = 300
CHAT_CHARS = 1500
TOTAL_CHARS = 60_000     # keeps one press to a few cents

_PRIVATE = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"https?://\S+"), "[link]"),
    (re.compile(r"\b[STFGM]\d{7}[A-Z]\b", re.IGNORECASE), "[id number]"),
    (re.compile(r"\+?\d(?:[ ().\-]?\d){6,}"), "[number]"),     # phone, account or card
    (re.compile(r"\b\d{6}\b"), "[postcode]"),
]


class ChatsUnreadable(RuntimeError):
    """No source could be read, so there is nothing to summarise. Safe to show."""


def _without_identity(text: str, names: list[str]) -> str:
    for pattern, mark in _PRIVATE:
        text = pattern.sub(mark, text)
    for word in {w for name in names for w in re.findall(r"[^\W\d_]{3,}", name or "")}:
        text = re.sub(rf"\b{re.escape(word)}\b", "[name]", text, flags=re.IGNORECASE)
    return " ".join(text.split())[:MESSAGE_CHARS]


def _whatsapp(settings: Settings, period: Period) -> list[dict]:
    return chats.customer_messages(settings.sales_database_url, period.since, period.until)


def _social(settings: Settings, channel: str, period: Period) -> list[dict]:
    found = []
    for chat in dms.conversations_in(settings, channel, period):
        said = [m for m in chat["messages"] if m["sender"] == "customer"
                and m["text"] != dms.NOT_SHOWN and not m["text"].startswith("[")]
        if said:
            found.append({"names": [chat["name"]], "texts": [m["text"] for m in said],
                          "last_at": max(m["at"] for m in said)})
    return found


def gather(settings: Settings, period: Period) -> tuple[list[dict], list[str]]:
    """(chats with something the customer said then, newest first; sources that failed)."""
    sources = []
    if settings.sales_database_url:
        sources.append(("WhatsApp", lambda: _whatsapp(settings, period)))
    if dms.connected(settings):
        sources += [(name, lambda c=channel: _social(settings, c, period))
                    for channel, name in (("facebook", "Facebook"), ("instagram", "Instagram"))]
    found, left_out = [], []
    for name, read in sources:
        try:
            found += [{**chat, "channel": name} for chat in read()]
        except Exception as exc:     # only the kind: the message can name a server
            log.warning("chats left out of the summary",
                        extra={"channel": name, "reason": type(exc).__name__})
            left_out.append(name)
    return sorted(found, key=lambda c: c["last_at"], reverse=True), left_out


def _prompt(found: list[dict]) -> tuple[str, list[str]]:
    """The text to send, and the channel of each chat that fitted into it."""
    blocks, channels, size = [], [], 0
    for chat in found:
        lines = list(dict.fromkeys(filter(None, (_without_identity(t, chat["names"])
                                                  for t in chat["texts"]))))
        if not lines:
            continue
        body = "\n".join(f"- {line}" for line in lines)[:CHAT_CHARS]
        block = f"Chat {len(blocks) + 1} ({chat['channel']}):\n{body}"
        if size + len(block) > TOTAL_CHARS:
            break
        blocks.append(block)
        channels.append(chat["channel"])
        size += len(block)
    return "\n\n".join(blocks), channels


def _counted(themes: list[ChatTheme], total: int) -> list[dict]:
    rows = [{"text": t.text, "chats": len({n for n in t.chats if 1 <= n <= total})} for t in themes]
    return sorted((r for r in rows if r["chats"]), key=lambda r: -r["chats"])


def make(session: Session, llm: LLMClient, settings: Settings, now: datetime | None = None,
         period: Period | None = None) -> dict:
    """Ask Claude for a new summary of the period and save it over the last one."""
    now = now or datetime.now(timezone.utc)
    period = period or make_period(DAYS, None, None, now)
    found, left_out = gather(settings, period)
    text, channels = _prompt(found)
    if not channels:
        if left_out:
            raise ChatsUnreadable(f"Could not read {', '.join(left_out)} chats.")
        return {**summaries.read(session, "chats"), "has_data": False}
    result = llm.structured(system=resolve_agent_prompt(session, "chat_summary"),
                            user=text, schema=ChatInsights)
    content = {
        "headline": result.headline,
        "questions": _counted(result.questions, len(channels)),
        "looking_for": _counted(result.looking_for, len(channels)),
        **period.label(), "chats": len(channels),
        "channels": {name: channels.count(name) for name in dict.fromkeys(channels)},
        "left_out": left_out,
    }
    session.merge(AiSummary(key="chats", content=content, created_at=now))
    session.commit()
    return {"content": content, "created_at": now}
