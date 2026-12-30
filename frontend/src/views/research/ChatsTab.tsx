import { useEffect, useRef, useState } from "react";
import { AsyncSection } from "../../components/AsyncSection";
import { Ico } from "../../components/Ico";
import { SectionHead } from "../../components/SectionHead";
import { useApi } from "../../hooks/useApi";
import { api } from "../../lib/api";
import { fmtDate, fmtWhen } from "../../lib/fmt";
import type { ChatRow } from "../../types";

/** Chats on one page of the list, as the server sends them. */
const PAGE = 30;
const PREFIX = { customer: "", team: "You: ", bot: "Bot: ", "": "" };

/** In the list: the time for today's chats, the date for older ones. */
const listWhen = (iso: string) =>
  (fmtDate(iso) === fmtDate(new Date().toISOString()) ? fmtWhen(iso) : fmtDate(iso));

function Messages({ id }: { id: string }) {
  const q = useApi(() => api.chat(id), [id]);
  const box = useRef<HTMLDivElement>(null);
  // A chat opens at its newest message.
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [q.data]);

  return (
    <AsyncSection q={q}>
      {({ items }) => (
        <div className="chat-thread" ref={box}>
          {items.map((m, i) => (
            <div key={i} className={`chat-msg ${m.sender}`}>
              <div className="chat-bubble">{m.text}</div>
              <div className="chat-meta">
                {m.sender === "team" ? `${m.name || "Team"} · ` : m.sender === "bot" ? "Bot · " : ""}
                {fmtWhen(m.at)}
              </div>
            </div>
          ))}
        </div>
      )}
    </AsyncSection>
  );
}

function NotShown({ title, text }: { title: string; text: string }) {
  return (
    <section className="card empty-state">
      <div className="sec-ico"><Ico k="chat" /></div>
      <h2 className="sec-title">{title}</h2>
      <p>{text}</p>
    </section>
  );
}

export function ChatsTab() {
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<ChatRow>();
  const q = useApi(() => api.chats(offset), [offset]);

  if (q.data?.status === "off") {
    return <NotShown title="Customer chats are not connected"
      text="WhatsApp chats will show here once the server is given access to the Sales agent's chats." />;
  }
  if (q.data?.status === "error") return <div className="banner warn">{q.data.message}</div>;

  return (
    <div className={`chat-split${open ? " reading" : ""}`}>
      <section className="card chat-listcard">
        <SectionHead icon="chat" title="WhatsApp chats" sub="Newest first, as the Sales agent receives them" />
        <AsyncSection q={q}>
          {({ items, total }) => (
            <>
              {items.length === 0 && <p className="note">No chats yet.</p>}
              <ul className="chat-list">
                {items.map((c) => (
                  <li key={c.id}>
                    <button type="button" className={`chat-row${open?.id === c.id ? " on" : ""}`}
                      aria-pressed={open?.id === c.id} onClick={() => setOpen(c)}>
                      <span className="chat-name">{c.name}</span>
                      <span className="chat-when">{listWhen(c.last_at)}</span>
                      <span className="chat-last">{PREFIX[c.last_from]}{c.last_text}</span>
                    </button>
                  </li>
                ))}
              </ul>
              {total > PAGE && (
                <div className="chat-pager">
                  <button type="button" className="btn btn-white btn-sm" disabled={offset === 0}
                    onClick={() => setOffset(offset - PAGE)}>Newer</button>
                  <span>{offset + 1}–{offset + items.length} of {total}</span>
                  <button type="button" className="btn btn-white btn-sm" disabled={offset + PAGE >= total}
                    onClick={() => setOffset(offset + PAGE)}>Older</button>
                </div>
              )}
            </>
          )}
        </AsyncSection>
      </section>
      <section className="card chat-open" aria-live="polite">
        {open ? (
          <>
            <button type="button" className="btn btn-white btn-sm chat-back"
              onClick={() => setOpen(undefined)}>Back to chats</button>
            <h2 className="sec-title">{open.name}</h2>
            <Messages key={open.id} id={open.id} />
          </>
        ) : <p className="chat-none">Choose a chat to read it.</p>}
      </section>
    </div>
  );
}
