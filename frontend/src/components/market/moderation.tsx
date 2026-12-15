"use client";

import { motion } from "motion/react";
import { Check, Flag, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/field";
import { Badge, Card, Dialog, EASE, EmptyState, ErrorState, ListSkeleton, PageHeader, Segmented, TextArea, toast } from "@/components/ui/kit";
import { OrgAvatar } from "@/components/market/shared";
import { TriagePanel } from "@/components/ai/views";
import { useUser } from "@/lib/auth-context";
import { timeAgo } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Report, ReviewItem } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";

export function Moderation() {
  const user = useUser();
  const [tab, setTab] = useState<"queue" | "reports" | "triage">("queue");
  const staff = user && ["moderator", "admin"].includes(user.platform_role);
  const queue = useApi(staff ? () => marketApi.reviewQueue() : null, [staff]);
  const reports = useApi(staff ? () => marketApi.adminReports("open") : null, [staff]);
  if (!staff) return <ErrorState message="This area is for the trust & safety team." />;

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader eyebrow="Trust & safety" title="Keep the marketplace" accent="honest." description="Listings flagged by automatic checks wait here for a human decision. Every decision is audit-logged and the poster is notified." />
      <Segmented
        label="Moderation views"
        value={tab}
        onChange={setTab}
        options={[
          { value: "queue", label: "Review queue", count: queue.data?.length ?? 0 },
          { value: "reports", label: "Open reports", count: reports.data?.length ?? 0 },
          { value: "triage", label: "AI triage" },
        ]}
      />
      {tab === "triage" ? (
        <TriagePanel onOpen={(it) => setTab(it.source === "review" ? "queue" : "reports")} />
      ) : tab === "queue" ? (
        queue.error ? <ErrorState message={queue.error.message} /> : !queue.data ? <ListSkeleton /> : queue.data.length === 0 ? (
          <EmptyState icon={<ShieldCheck className="h-5 w-5" />} title="Queue is clear" body="Nothing waiting for review right now." />
        ) : (
          <ul className="space-y-3">
            {queue.data.map((item, i) => <ReviewCard key={item.id} item={item} index={i} onDone={() => queue.setData((d) => d?.filter((x) => x.id !== item.id) ?? null)} />)}
          </ul>
        )
      ) : reports.error ? <ErrorState message={reports.error.message} /> : !reports.data ? <ListSkeleton /> : reports.data.length === 0 ? (
        <EmptyState icon={<Flag className="h-5 w-5" />} title="No open reports" body="Reports from members land here." />
      ) : (
        <ul className="space-y-3">
          {reports.data.map((r, i) => <ReportCard key={r.id} report={r} index={i} onDone={() => reports.setData((d) => d?.filter((x) => x.id !== r.id) ?? null)} />)}
        </ul>
      )}
    </div>
  );
}

function ReviewCard({ item, index, onDone }: { item: ReviewItem; index: number; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const decide = async (decision: "approve" | "reject") => {
    if (decision === "reject" && !note.trim()) {
      toast("Add a note so the poster knows what to fix.", "info");
      return;
    }
    setBusy(decision);
    try {
      await marketApi.review(item.kind === "job" ? "jobs" : "projects", item.id, decision, note.trim() || undefined);
      toast(decision === "approve" ? "Approved and published." : "Sent back with your note.");
      onDone();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(null);
    }
  };
  return (
    <motion.li initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.05, ease: EASE, duration: 0.6 }}>
      <Card as="article" className="p-5">
        <div className="flex flex-wrap items-start gap-3">
          <OrgAvatar org={item.organization} size="sm" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="dusk">{item.kind}</Badge>
              <span className="text-[12px] text-ink-3">{item.organization.name} · {timeAgo(item.created_at)}</span>
            </div>
            <p className="mt-1 text-[16px] font-medium tracking-[-0.02em]">{item.title}</p>
          </div>
        </div>
        <ul className="mt-3 flex flex-wrap gap-2">
          {item.quality_flags.map((f) => (
            <li key={f.code}><Badge tone={f.severity === "block" ? "danger" : "warning"}>{f.message}</Badge></li>
          ))}
        </ul>
        <p className={expanded ? "mt-3 whitespace-pre-line text-[13.5px] leading-relaxed text-ink-2" : "mt-3 line-clamp-3 whitespace-pre-line text-[13.5px] leading-relaxed text-ink-2"}>{item.description}</p>
        <button type="button" onClick={() => setExpanded((e) => !e)} className="mt-1 text-[12.5px] text-ember-600">{expanded ? "Show less" : "Read full text"}</button>
        <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
          <TextArea label="Note to poster" optional rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="flex gap-2 sm:mb-7">
            <Button variant="secondary" loading={busy === "reject"} icon={<X className="h-4 w-4" />} onClick={() => void decide("reject")}>Reject</Button>
            <Button variant="ember" loading={busy === "approve"} icon={<Check className="h-4 w-4" />} onClick={() => void decide("approve")}>Approve</Button>
          </div>
        </div>
      </Card>
    </motion.li>
  );
}

function ReportCard({ report, index, onDone }: { report: Report; index: number; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [resolution, setResolution] = useState("");
  const [unpublish, setUnpublish] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const resolve = async (status: "actioned" | "dismissed") => {
    if (resolution.trim().length < 3) {
      toast("Write a short resolution note.", "info");
      return;
    }
    setBusy(status);
    try {
      await marketApi.resolveReport(report.id, { status, resolution: resolution.trim(), unpublish: status === "actioned" && unpublish });
      toast("Report resolved.");
      setOpen(false);
      onDone();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(null);
    }
  };
  const canUnpublish = report.target_type === "job" || report.target_type === "project";
  return (
    <motion.li initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.05, ease: EASE, duration: 0.6 }}>
      <Card as="article" className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="danger">{report.reason}</Badge>
            <Badge>{report.target_type}</Badge>
            <span className="text-[12px] text-ink-3">{timeAgo(report.created_at)}</span>
          </div>
          <p className="mt-1.5 truncate text-[15px] font-medium">{report.target_label ?? "Removed item"}</p>
          {report.details && <p className="mt-1 text-[13.5px] text-ink-2">“{report.details}”</p>}
        </div>
        <Button variant="secondary" onClick={() => setOpen(true)}>Review</Button>
      </Card>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title="Resolve report"
        description={report.target_label ?? undefined}
        footer={
          <>
            <Button variant="secondary" loading={busy === "dismissed"} onClick={() => void resolve("dismissed")}>Dismiss</Button>
            <Button variant="primary" loading={busy === "actioned"} onClick={() => void resolve("actioned")}>Take action</Button>
          </>
        }
      >
        <div className="space-y-4">
          <TextArea label="Resolution (kept in the audit log)" rows={4} maxLength={2000} value={resolution} onChange={(e) => setResolution(e.target.value)} />
          {canUnpublish && <Checkbox checked={unpublish} onChange={(e) => setUnpublish(e.target.checked)} label="Also unpublish the listing and send it back to the poster" />}
        </div>
      </Dialog>
    </motion.li>
  );
}
