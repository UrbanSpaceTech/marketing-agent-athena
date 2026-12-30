import { useEffect, useRef, useState } from "react";
import { AsyncSection } from "../../components/AsyncSection";
import { DateRange } from "../../components/DateRange";
import { Ico } from "../../components/Ico";
import { SectionHead } from "../../components/SectionHead";
import { SegTabs } from "../../components/SegTabs";
import { SummaryCard } from "../../components/SummaryCard";
import { useApi } from "../../hooks/useApi";
import { api } from "../../lib/api";
import { fmtDate, fmtWhen } from "../../lib/fmt";
import type { ChatChannel, ChatInsights, ChatPeriod, ChatRow, ChatTheme } from "../../types";

/** Chats on one page of the list, as the server sends them. */
const PAGE = 30;
const PREFIX = { customer: "", team: "You: ", bot: "Bot: ", "": "" };
const CHANNELS: Array<{ id: ChatChannel; label: string }> = [
  { id: "whatsapp", label: "WhatsApp" },
  { id: "instagram", label: "Instagram" },
  { id: "facebook", label: "Facebook" },
];

type Preset = "30" | "90" | "365";
const PRESETS: Array<{ id: Preset; label: string }> = [
  { id: "30", label: "30 days" }, { id: "90", label: "3 months" }, { id: "365", label: "12 months" },
];

/** A Singapore date, `back` days before today, as the date boxes want it. */
const day = (back = 0) =>
  new Date(Date.now() - back * 86_400_000).toLocaleDateString("en-CA", { timeZone: "Asia/Singapore" });

const periodQuery = (p: ChatPeriod) =>
  ("days" in p ? `days=${p.days}` : `start=${p.start}&end=${p.end}`);

/** "in the last 3 months", or "from 1 Nov to 30 Nov". */
function periodWords({ days, start, end }: { days?: number; start?: string; end?: string }) {
  if (!days) return `from ${fmtDate(start!)} to ${fmtDate(end!)}`;
  const preset = PRESETS.find((p) => p.id === String(days));
  return `in the last ${preset?.label ?? `${days} days`}`;
}

/** In the list: the time for today's chats, the date for older ones. */
const listWhen = (iso: string) =>
  (fmtDate(iso) === fmtDate(new Date().toISOString()) ? fmtWhen(iso) : fmtDate(iso));

function Themes({ title, items }: { title: string; items: ChatTheme[] }) {
  return (
    <div>
      <h3 className="insight-title">{title}</h3>
      {items.length === 0 && <p className="note">Nothing stood out.</p>}
      <ul className="theme-list">
        {items.map((t) => (
          <li key={t.text}>
            <span>{t.text}</span>
            <span className="theme-count">{t.chats} {t.chats === 1 ? "chat" : "chats"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Insights({ summary: s, picked }: { summary: ChatInsights; picked: ChatPeriod }) {
  const from = Object.entries(s.channels).map(([name, n]) => `${name} ${n}`).join(", ");
  const missed = s.left_out.length ? ` ${s.left_out.join(" and ")} could not be read.` : "";
  const covers = s.days ? `days=${s.days}` : `start=${s.start}&end=${s.end}`;
  return (
    <>
      <p className="insight-body">{s.headline}</p>
      <div className="theme-cols">
        <Themes title="Questions they ask" items={s.questions} />
        <Themes title="What they're looking for" items={s.looking_for} />
      </div>
      <p className="note">
        {`From ${s.chats} ${s.chats === 1 ? "chat" : "chats"} ${periodWords(s)}: ${from}.${missed}`}
      </p>
      {covers !== periodQuery(picked) && (
        <p className="note">Press Summarise again to use the period you have picked.</p>
      )}
    </>
  );
}

function Messages({ channel, id }: { channel: ChatChannel; id: string }) {
  const q = useApi(() => api.chat(channel, id), [channel, id]);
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

/** One channel's chats: the list, and the one being read. */
function Channel({ channel, period }: { channel: ChatChannel; period: string }) {
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<ChatRow>();
  const q = useApi(() => api.chats(channel, offset, period), [channel, offset, period]);
  const whatsapp = channel === "whatsapp";
  const name = CHANNELS.find((c) => c.id === channel)!.label;
  const title = `${name} ${whatsapp ? "chats" : "messages"}`;

  if (q.data?.status === "off") {
    return <NotShown title={`${title} are not connected`}
      text={whatsapp
        ? "WhatsApp chats will show here once the server is given access to the Sales agent's chats."
        : `${name} messages will show here once Zoho Social is set up on the server.`} />;
  }
  if (q.data?.status === "error") return <div className="banner warn">{q.data.message}</div>;

  return (
    <div className={`chat-split${open ? " reading" : ""}`}>
      <section className="card chat-listcard">
        <SectionHead icon="chat" title={title}
          sub={whatsapp ? "Newest first, as the Sales agent receives them" : "Newest first, from Zoho Social"} />
        {!whatsapp && q.loading && <p className="note">Reading from Zoho Social. This can take a few seconds.</p>}
        <AsyncSection q={q}>
          {({ items, total, partial }) => (
            <>
              {items.length === 0 && <p className="note">No chats in this period.</p>}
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
              {partial && (
                <p className="note">Zoho only hands over the most recent conversations here, so older ones are missing.</p>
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
            <Messages key={open.id} channel={channel} id={open.id} />
          </>
        ) : <p className="chat-none">Choose a chat to read it.</p>}
      </section>
    </div>
  );
}

/** Research: what customers ask and want, with their chats underneath to read.
 *  A new `version` reads the chats again, staying on the same channel. */
export function ChatsTab({ version = 0 }: { version?: number }) {
  const [channel, setChannel] = useState<ChatChannel>("whatsapp");
  const [period, setPeriod] = useState<ChatPeriod>({ days: 30 });
  const query = periodQuery(period);
  const shown = "days" in period ? { start: day(period.days), end: day() } : period;
  return (
    <>
      <div className="period-bar">
        {/* With its own dates picked, none of these is pressed. */}
        <SegTabs label="Period" options={PRESETS}
          value={("days" in period ? String(period.days) : "") as Preset}
          onChange={(id) => setPeriod({ days: Number(id) })} />
        <DateRange key={query} start={shown.start} end={shown.end} max={day()}
          onPick={(start, end) => setPeriod({ start, end })} />
      </div>
      <SummaryCard<ChatInsights> summaryKey="chats" title="What customers are asking"
        query={query} empty="No customer messages in this period."
        sub="From their messages in the period above, on all three channels. Names and phone numbers are taken out before the AI reads them.">
        {(summary) => <Insights summary={summary} picked={period} />}
      </SummaryCard>
      <SegTabs label="Channel" options={CHANNELS} value={channel} onChange={setChannel} />
      <Channel key={`${channel}-${version}-${query}`} channel={channel} period={query} />
    </>
  );
}
