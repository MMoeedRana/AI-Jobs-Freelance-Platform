"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, ArrowUpRight, Bell, CheckCheck, Inbox, Send } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { EmptyState, ErrorState, PageHeader, Popover, Skeleton, toast } from "@/components/ui/kit";
import { OrgAvatar } from "@/components/market/shared";
import { timeAgo } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { ChatMessage, Conversation, Notification } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn, initials } from "@/lib/utils";

/** Poll while the tab is visible. */
export function usePoll(fn: () => void, ms: number, enabled = true) {
  const ref = useRef(fn);
  useEffect(() => {
    ref.current = fn;
  });
  useEffect(() => {
    if (!enabled) return;
    const id = window.setInterval(() => document.visibilityState === "visible" && ref.current(), ms);
    return () => window.clearInterval(id);
  }, [ms, enabled]);
}

export function MessagesPage() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const active = params.get("c");
  const list = useApi(() => marketApi.conversations(), []);
  usePoll(() => void list.reload(), 20000);

  const open = (id: string | null) => router.replace(id ? `${pathname}?c=${id}` : pathname, { scroll: false });
  const conv = list.data?.find((c) => c.id === active) ?? null;

  return (
    <div className="space-y-5">
      <div className={cn(active && "hidden md:block")}>
        <PageHeader eyebrow="Messages" title="Conversations," accent="kept in context." description="Every thread is tied to an application or proposal, so nothing gets lost." />
      </div>
      {list.error && <ErrorState message={list.error.message} onRetry={() => void list.reload()} />}
      <div className="grid gap-4 md:h-[calc(100svh-15rem)] md:min-h-[520px] md:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[360px_minmax(0,1fr)]">
        <aside className={cn("min-h-0 overflow-hidden rounded-[28px] border border-line bg-surface shadow-(--shadow-soft)", active && "hidden md:block")} aria-label="Conversations">
          <div className="h-full overflow-y-auto p-2" data-lenis-prevent>
            {!list.data ? (
              <div className="space-y-2 p-1">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>
            ) : list.data.length === 0 ? (
              <div className="p-6 text-center text-[13.5px] text-ink-3">No conversations yet. They start when you apply, propose, or receive an application.</div>
            ) : (
              <ul className="space-y-1">
                {list.data.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => open(c.id)} aria-current={c.id === active ? "true" : undefined} className={cn("relative flex w-full items-center gap-3 rounded-[20px] p-3 text-left transition-colors", c.id === active ? "bg-ink text-surface" : "hover:bg-surface-2")}>
                      <OrgAvatar org={c.organization} size="sm" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-baseline justify-between gap-2">
                          <p className="truncate text-[14px] font-medium">{c.counterpart}</p>
                          <span className={cn("shrink-0 text-[11px]", c.id === active ? "text-surface/60" : "text-ink-4")}>{timeAgo(c.last_message_at)}</span>
                        </div>
                        <p className={cn("truncate text-[12.5px]", c.id === active ? "text-surface/70" : "text-ink-3")}>{c.subject}</p>
                        <p className={cn("truncate text-[12.5px]", c.unread && c.id !== active ? "font-medium text-ink" : c.id === active ? "text-surface/60" : "text-ink-3")}>{c.last_message ?? "No messages yet — say hello."}</p>
                      </div>
                      {c.unread > 0 && c.id !== active && <span className="grid h-5 min-w-5 place-items-center rounded-full bg-ember px-1 text-[11px] font-semibold text-white">{c.unread}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
        <section className={cn("min-h-[60svh] overflow-hidden rounded-[28px] border border-line bg-surface shadow-(--shadow-soft) md:min-h-0", !active && "hidden md:block")}>
          {conv ? (
            <Thread key={conv.id} conv={conv} onBack={() => open(null)} onRead={() => list.setData((d) => d?.map((x) => (x.id === conv.id ? { ...x, unread: 0 } : x)) ?? null)} onSent={(m) => list.setData((d) => d?.map((x) => (x.id === conv.id ? { ...x, last_message: m.body, last_message_at: m.created_at } : x)) ?? null)} />
          ) : active && list.data ? (
            <ThreadById id={active} onBack={() => open(null)} />
          ) : (
            <div className="grid h-full place-items-center p-6">
              <EmptyState className="w-full max-w-md border-none bg-transparent" icon={<Inbox className="h-5 w-5" />} title="Pick a conversation" body="Select a thread on the left to read and reply." />
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

/** Org members can open a thread they aren't a participant of yet (e.g. from a pipeline card). */
function ThreadById({ id, onBack }: { id: string; onBack: () => void }) {
  const res = useApi(() => marketApi.conversation(id), [id]);
  if (res.error) return <div className="p-6"><ErrorState message={res.error.status === 404 ? "Conversation not found." : res.error.message} /></div>;
  if (!res.data) return <div className="space-y-3 p-6">{[0, 1].map((i) => <Skeleton key={i} className="h-12" />)}</div>;
  return <Thread conv={res.data} onBack={onBack} />;
}

function Thread({ conv, onBack, onRead, onSent }: { conv: Conversation; onBack: () => void; onRead?: () => void; onSent?: (m: ChatMessage) => void }) {
  const [messages, setMessages] = useState<ChatMessage[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const last = messages?.[messages.length - 1]?.created_at;

  const load = useCallback(async () => {
    try {
      const fresh = await marketApi.messages(conv.id, last);
      if (fresh.length || !messages) {
        setMessages((m) => {
          const seen = new Set((m ?? []).map((x) => x.id));
          return [...(m ?? []), ...fresh.filter((x) => !seen.has(x.id))];
        });
        await marketApi.markConversationRead(conv.id);
        onRead?.();
      }
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [conv.id, last, messages, onRead]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetching: state is set after the request resolves
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- initial load per thread
  }, [conv.id]);
  usePoll(() => void load(), 5000);
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages?.length]);

  const send = async () => {
    const body = text.trim();
    if (!body || sending) return;
    setSending(true);
    try {
      const m = await marketApi.send(conv.id, body);
      setMessages((x) => [...(x ?? []), m]);
      setText("");
      onSent?.(m);
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setSending(false);
    }
  };

  const contextHref = conv.context === "application" ? `/app/applications/${conv.context_id}` : `/app/proposals/${conv.context_id}`;
  return (
    <div className="flex h-full min-h-[60svh] flex-col md:min-h-0">
      <header className="flex items-center gap-3 border-b border-line px-4 py-3 sm:px-5">
        <button type="button" onClick={onBack} aria-label="Back to conversations" className="grid h-10 w-10 place-items-center rounded-full bg-surface-2 md:hidden"><ArrowLeft className="h-4 w-4" /></button>
        <div className="min-w-0 flex-1">
          <p className="truncate text-[15px] font-medium">{conv.counterpart}</p>
          <p className="truncate text-[12.5px] text-ink-3">{conv.subject}</p>
        </div>
        {(
          <Link href={contextHref} className="hidden items-center gap-1 rounded-full border border-line-strong px-3 py-1.5 text-[12.5px] sm:inline-flex">
            {conv.context === "application" ? "Application" : "Proposal"} <ArrowUpRight className="h-3 w-3" />
          </Link>
        )}
      </header>
      <div className="flex-1 space-y-2 overflow-y-auto bg-surface-2/40 px-4 py-5 sm:px-6" data-lenis-prevent aria-live="polite">
        {error && <ErrorState message={error} />}
        {!messages ? (
          <div className="space-y-3">{[0, 1, 2].map((i) => <Skeleton key={i} className={cn("h-12 w-2/3", i % 2 && "ml-auto")} />)}</div>
        ) : messages.length === 0 ? (
          <p className="pt-10 text-center text-[13.5px] text-ink-3">No messages yet. Keep it professional and on-platform — never share passwords or pay fees to anyone.</p>
        ) : (
          <AnimatePresence initial={false}>
            {messages.map((m, i) => {
              const showName = !m.mine && messages[i - 1]?.sender_id !== m.sender_id;
              return (
                <motion.div key={m.id} initial={{ opacity: 0, y: 8, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ type: "spring", stiffness: 420, damping: 32 }} className={cn("flex items-end gap-2", m.mine && "flex-row-reverse")}>
                  {!m.mine && <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-full bg-dusk-200 text-[10.5px] font-semibold", !showName && "invisible")}>{initials(m.sender_name ?? "?")}</span>}
                  <div className={cn("max-w-[78%] rounded-[20px] px-4 py-2.5 text-[14px] leading-relaxed", m.mine ? "rounded-br-md bg-ink text-surface" : "rounded-bl-md bg-surface shadow-(--shadow-soft)")}>
                    {showName && <p className="mb-0.5 text-[11.5px] font-medium text-ember-600">{m.sender_name}</p>}
                    <p className="whitespace-pre-wrap break-words">{m.body}</p>
                    <p className={cn("mt-1 text-right text-[10.5px]", m.mine ? "text-surface/50" : "text-ink-4")}>{timeAgo(m.created_at)}</p>
                  </div>
                </motion.div>
              );
            })}
          </AnimatePresence>
        )}
        <div ref={bottom} />
      </div>
      <form
        className="flex items-end gap-2 border-t border-line p-3 sm:p-4"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <label className="sr-only" htmlFor={`msg-${conv.id}`}>Message</label>
        <textarea
          id={`msg-${conv.id}`}
          rows={1}
          value={text}
          maxLength={5000}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder="Write a message…"
          className="max-h-40 min-h-12 flex-1 resize-none rounded-[22px] border border-line bg-surface-2 px-4 py-3 text-[14.5px] outline-none transition focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]"
          data-lenis-prevent
        />
        <button type="submit" disabled={!text.trim() || sending} aria-label="Send message" className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-ember text-white shadow-(--shadow-ember) transition-[transform,opacity] duration-300 hover:scale-105 active:scale-95 disabled:opacity-40">
          <Send className="h-4.5 w-4.5" />
        </button>
      </form>
    </div>
  );
}

/* ── Notifications bell ───────────────────────────────────────────────────── */

export function useUnreadCounts(enabled = true) {
  const res = useApi(enabled ? () => marketApi.unreadCounts() : null, [enabled]);
  usePoll(() => void res.reload(), 30000, enabled);
  return res;
}

export function NotificationsBell({ counts, onChange }: { counts: { notifications: number; messages: number } | null; onChange: () => void }) {
  const [items, setItems] = useState<Notification[] | null>(null);
  const router = useRouter();
  const load = async () => {
    try {
      setItems(await marketApi.notifications());
    } catch {
      setItems([]);
    }
  };
  const markAll = async () => {
    await marketApi.markNotificationsRead();
    setItems((x) => x?.map((n) => ({ ...n, read_at: n.read_at ?? new Date().toISOString() })) ?? null);
    onChange();
  };
  const openItem = async (n: Notification, close: () => void) => {
    close();
    if (!n.read_at) {
      await marketApi.markNotificationsRead([n.id]).catch(() => {});
      onChange();
    }
    if (n.link) router.push(n.link);
  };
  const unread = counts?.notifications ?? 0;
  return (
    <Popover
      className="w-[min(380px,calc(100vw-1.5rem))] p-0"
      trigger={({ toggle, open }) => (
        <button
          type="button"
          onClick={() => {
            if (!open) void load();
            toggle();
          }}
          aria-expanded={open}
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
          className="relative grid h-11 w-11 place-items-center rounded-full bg-surface text-ink shadow-(--shadow-soft) transition-transform duration-500 ease-(--ease-spring) hover:-translate-y-0.5"
        >
          <Bell className="h-[18px] w-[18px]" />
          {unread > 0 && (
            <motion.span key={unread} initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 600, damping: 18 }} className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-ember px-1 text-[10.5px] font-semibold text-white ring-2 ring-canvas">
              {unread > 9 ? "9+" : unread}
            </motion.span>
          )}
        </button>
      )}
    >
      {(close) => (
        <div>
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <p className="text-[14px] font-medium">Notifications</p>
            {unread > 0 && <button type="button" onClick={() => void markAll()} className="inline-flex items-center gap-1 text-[12.5px] text-ink-3 hover:text-ink"><CheckCheck className="h-3.5 w-3.5" /> Mark all read</button>}
          </div>
          <div className="max-h-[60svh] overflow-y-auto p-1.5" data-lenis-prevent>
            {!items ? (
              <div className="space-y-2 p-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>
            ) : items.length === 0 ? (
              <p className="px-4 py-8 text-center text-[13px] text-ink-3">You&apos;re all caught up.</p>
            ) : (
              <ul>
                {items.map((n) => (
                  <li key={n.id}>
                    <button type="button" onClick={() => void openItem(n, close)} className="flex w-full gap-3 rounded-2xl px-3 py-2.5 text-left transition-colors hover:bg-surface-2">
                      <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-ember")} />
                      <span className="min-w-0 flex-1">
                        <span className={cn("block text-[13.5px] leading-snug", !n.read_at && "font-medium")}>{n.title}</span>
                        {n.body && <span className="block truncate text-[12.5px] text-ink-3">{n.body}</span>}
                        <span className="block text-[11px] text-ink-4">{timeAgo(n.created_at)}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Popover>
  );
}
