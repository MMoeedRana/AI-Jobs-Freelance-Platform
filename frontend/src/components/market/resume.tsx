"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { useId, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  CircleAlert,
  Compass,
  Download,
  Eye,
  FileImage,
  FileText,
  FileType2,
  Loader2,
  MoreHorizontal,
  Pencil,
  RotateCw,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { Button, ButtonLink } from "@/components/ui/button";
import { Checkbox, TextField } from "@/components/ui/field";
import { Badge, Card, Dialog, EASE, EmptyState, ErrorState, ListSkeleton, MenuItem, PageHeader, Popover, SelectField, TextArea, toast } from "@/components/ui/kit";
import { usePoll } from "@/components/market/messages";
import { aiApi } from "@/lib/ai";
import { marketApi } from "@/lib/market";
import { plural, timeAgo } from "@/lib/format";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import type { DocumentDetail, DocumentStatus, DocumentSummary, EntityType, EntityValue, ExtractedEntity, PageInfo } from "@/lib/types";

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPT = ".pdf,.docx,.png,.jpg,.jpeg,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/png,image/jpeg";
const BUSY: DocumentStatus[] = ["uploaded", "processing"];

const statusCopy: Record<DocumentStatus, { label: string; tone: "neutral" | "ember" | "success" | "warning" | "danger" | "dusk" }> = {
  uploaded: { label: "Queued", tone: "dusk" },
  processing: { label: "Reading", tone: "ember" },
  ready: { label: "Ready to review", tone: "success" },
  quarantined: { label: "Blocked by safety scan", tone: "danger" },
  failed: { label: "Couldn't read", tone: "warning" },
};

const flagCopy: Record<string, string> = {
  deskewed: "Straightened",
  low_resolution: "Low resolution",
  blurry: "Blurry",
  low_contrast: "Faint",
  low_ocr_confidence: "Hard to read",
  rotated_90: "Rotated 90°",
  rotated_180: "Rotated 180°",
  rotated_270: "Rotated 270°",
};

function bytes(n: number) {
  return n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function FileIcon({ type, className }: { type: string; className?: string }) {
  const Icon = type.startsWith("image/") ? FileImage : type.includes("word") ? FileType2 : FileText;
  return <Icon className={className} />;
}

/* ── Resume centre (list + upload) ─────────────────────────────────────────── */

export function ResumeCentre() {
  const docs = useApi(() => marketApi.documents(), []);
  const busy = docs.data?.some((d) => BUSY.includes(d.status)) ?? false;
  usePoll(() => void docs.reload(), 2500, busy);

  const onUploaded = (doc: DocumentSummary) => {
    docs.setData((prev) => [doc, ...(prev ?? []).filter((d) => d.id !== doc.id)]);
    void docs.reload();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Resume centre"
        title="Your CV,"
        accent="read carefully."
        description="Upload a PDF, Word file or a scan. We pull out the details, show how sure we are about each one, and nothing reaches your profile until you approve it."
      />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-5">
          <UploadPanel onUploaded={onUploaded} count={docs.data?.length ?? 0} />
          {docs.loading && !docs.data ? (
            <ListSkeleton rows={2} />
          ) : docs.error && !docs.data ? (
            <ErrorState message={errorMessage(docs.error)} onRetry={() => void docs.reload()} />
          ) : docs.data && docs.data.length > 0 ? (
            <section aria-labelledby="cv-list" className="space-y-3">
              <div className="flex items-baseline justify-between">
                <h2 id="cv-list" className="text-[17px] font-medium tracking-[-0.02em]">
                  Your versions
                </h2>
                <span className="text-[12.5px] text-ink-3">{plural(docs.data.length, "file")} · up to 10</span>
              </div>
              <ul className="space-y-3">
                <AnimatePresence initial={false}>
                  {docs.data.map((d) => (
                    <DocumentRow key={d.id} doc={d} onChange={() => void docs.reload()} />
                  ))}
                </AnimatePresence>
              </ul>
            </section>
          ) : (
            <EmptyState icon={<FileText className="h-5 w-5" />} title="No CV yet" body="Your first upload becomes your primary CV. You can keep versions for different kinds of roles." />
          )}
        </div>
        <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
          <HowItWorks />
          <Card className="p-5">
            <h2 className="flex items-center gap-2 text-[14.5px] font-medium">
              <ShieldCheck className="h-4 w-4 text-success" /> Private by default
            </h2>
            <ul className="mt-3 space-y-2 text-[13px] leading-relaxed text-ink-2">
              <li>Only you can open your files. An employer sees a CV only when you attach it to an application.</li>
              <li>Every file is safety-scanned before we read it.</li>
              <li>Deleting a CV removes the file and everything we extracted from it.</li>
            </ul>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function HowItWorks() {
  const steps = [
    { icon: ShieldCheck, title: "Safety scan", body: "Files with macros, scripts or malware are blocked." },
    { icon: ScanLine, title: "Text or OCR", body: "Text PDFs are read directly. Scans are straightened and read with OCR." },
    { icon: Eye, title: "You review", body: "Each detail shows how confident we are and where it came from." },
    { icon: Sparkles, title: "Profile updated", body: "Only the details you accept are added." },
  ];
  return (
    <Card className="grain relative overflow-hidden p-5">
      <div className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-peach/30 blur-3xl" />
      <h2 className="relative text-[14.5px] font-medium">How it works</h2>
      <ol className="relative mt-4 space-y-4">
        {steps.map((s, i) => (
          <motion.li
            key={s.title}
            initial={{ opacity: 0, x: 8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.1 + i * 0.07, ease: EASE, duration: 0.6 }}
            className="flex gap-3"
          >
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-ink text-surface">
              <s.icon className="h-4 w-4" />
            </span>
            <span>
              <span className="block text-[13.5px] font-medium">{s.title}</span>
              <span className="block text-[12.5px] leading-relaxed text-ink-3">{s.body}</span>
            </span>
          </motion.li>
        ))}
      </ol>
    </Card>
  );
}

function UploadPanel({ onUploaded, count }: { onUploaded: (d: DocumentSummary) => void; count: number }) {
  const input = useRef<HTMLInputElement>(null);
  const inputId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [consent, setConsent] = useState(false);
  const [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const pick = (f: File | undefined | null) => {
    setError(null);
    if (!f) return;
    if (f.size > MAX_BYTES) return setError("Files can be up to 10 MB.");
    if (!/\.(pdf|docx|png|jpe?g)$/i.test(f.name)) return setError("Upload a PDF, Word (.docx), PNG or JPEG file.");
    setFile(f);
    if (!label) setLabel(f.name.replace(/\.[^.]+$/, "").slice(0, 80));
  };

  const submit = async () => {
    if (!file) return;
    if (!consent) return setError("Please confirm we may process this file.");
    setError(null);
    setProgress(0);
    try {
      const doc = await marketApi.uploadDocument(file, label.trim() || null, setProgress);
      toast("Uploaded. We're reading it now.");
      onUploaded(doc);
      setFile(null);
      setLabel("");
      setConsent(false);
      if (input.current) input.current.value = "";
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setProgress(null);
    }
  };

  const full = count >= 10;
  return (
    <Card className="p-5 sm:p-6">
      <input
        ref={input}
        id={inputId}
        type="file"
        accept={ACCEPT}
        className="sr-only"
        onChange={(e) => pick(e.target.files?.[0])}
        disabled={full || progress !== null}
      />
      <label
        htmlFor={inputId}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          pick(e.dataTransfer.files?.[0]);
        }}
        data-cursor-label="Choose file"
        className={cn(
          "group relative grid cursor-pointer place-items-center overflow-hidden rounded-3xl border-2 border-dashed px-4 py-10 text-center transition-[border-color,background-color,transform] duration-500 ease-(--ease-silk)",
          drag ? "scale-[1.01] border-ember bg-ember-100/50" : "border-line-strong bg-surface-2 hover:border-ember/50 hover:bg-ember-100/30",
          full && "pointer-events-none opacity-60",
        )}
      >
        <motion.span
          animate={drag ? { y: -6, rotate: -4 } : { y: 0, rotate: 0 }}
          transition={{ type: "spring", stiffness: 380, damping: 22 }}
          className="grid h-14 w-14 place-items-center rounded-2xl bg-surface shadow-(--shadow-soft) transition-transform duration-500 ease-(--ease-spring) group-hover:-translate-y-1"
        >
          <UploadCloud className="h-6 w-6 text-ink-2" />
        </motion.span>
        <span className="mt-4 text-[15px] font-medium">{full ? "You have 10 CVs. Delete one to upload another." : file ? file.name : "Drop your CV here, or choose a file"}</span>
        <span className="mt-1 text-[12.5px] text-ink-3">{file ? bytes(file.size) : "PDF, Word (.docx) or a scan (PNG/JPEG) · up to 10 MB"}</span>
      </label>

      <AnimatePresence initial={false}>
        {file && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.4, ease: EASE }} className="overflow-hidden">
            <div className="grid grid-cols-1 gap-4 pt-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
              <TextField label="Version name" value={label} maxLength={80} onChange={(e) => setLabel(e.target.value)} hint="For example “Frontend roles” or “Design CV”." />
              <Button variant="ghost" onClick={() => { setFile(null); if (input.current) input.current.value = ""; }} disabled={progress !== null}>
                Choose another
              </Button>
            </div>
            <Checkbox
              className="mt-4"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              label="I agree that Nuvra may scan and read this file to extract my details. I can delete it at any time."
            />
          </motion.div>
        )}
      </AnimatePresence>

      {error && (
        <p role="alert" className="mt-4 flex items-center gap-2 rounded-2xl bg-danger-soft px-3.5 py-2.5 text-[13px] text-danger">
          <CircleAlert className="h-4 w-4 shrink-0" /> {error}
        </p>
      )}

      {progress !== null && (
        <div className="mt-4" aria-live="polite">
          <div className="h-2 overflow-hidden rounded-full bg-surface-3">
            <motion.div className="h-full rounded-full bg-gradient-to-r from-dusk via-peach to-ember" animate={{ width: `${Math.max(4, progress * 100)}%` }} transition={{ ease: "easeOut" }} />
          </div>
          <p className="mt-1.5 text-[12.5px] text-ink-3">{progress < 1 ? `Uploading… ${Math.round(progress * 100)}%` : "Saving…"}</p>
        </div>
      )}

      {file && (
        <div className="mt-5 flex justify-end">
          <Button onClick={() => void submit()} loading={progress !== null} disabled={!consent} icon={<UploadCloud className="h-4 w-4" />}>
            Upload and read
          </Button>
        </div>
      )}
    </Card>
  );
}

function StatusBadge({ status }: { status: DocumentStatus }) {
  const s = statusCopy[status];
  return (
    <Badge tone={s.tone} dot={!BUSY.includes(status)}>
      {BUSY.includes(status) && <Loader2 className="h-3 w-3 animate-spin" />}
      {s.label}
    </Badge>
  );
}

function DocumentRow({ doc, onChange }: { doc: DocumentSummary; onChange: () => void }) {
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const busy = BUSY.includes(doc.status);
  const toReview = doc.counts.pending;

  const act = async (fn: () => Promise<unknown>, done: string) => {
    try {
      await fn();
      toast(done);
      onChange();
    } catch (err) {
      toast(errorMessage(err), "danger");
    }
  };

  return (
    <motion.li layout initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.97 }} transition={{ duration: 0.45, ease: EASE }}>
      <Card as="article" className="relative overflow-hidden p-4 sm:p-5">
        {busy && <div className="pointer-events-none absolute inset-x-0 top-0 h-0.5 animate-pulse bg-gradient-to-r from-dusk via-peach to-ember" />}
        <div className="flex items-start gap-3 sm:gap-4">
          <span className={cn("grid h-11 w-11 shrink-0 place-items-center rounded-2xl", doc.status === "quarantined" ? "bg-danger-soft text-danger" : "bg-surface-2 text-ink-2")}>
            {doc.status === "quarantined" ? <ShieldAlert className="h-5 w-5" /> : <FileIcon type={doc.content_type} className="h-5 w-5" />}
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="truncate text-[15px] font-medium">{doc.label}</h3>
              {doc.is_primary && (
                <Badge tone="ink">
                  <Star className="h-3 w-3" /> Primary
                </Badge>
              )}
              <StatusBadge status={doc.status} />
              {doc.assistant_enabled && doc.status === "ready" && (
                <Badge tone="dusk">
                  <Compass className="h-3 w-3" /> Coach can search
                </Badge>
              )}
            </div>
            <p className="mt-1 truncate text-[12.5px] text-ink-3">
              {doc.filename} · {bytes(doc.size_bytes)}
              {doc.page_count ? ` · ${plural(doc.page_count, "page")}` : ""} · {timeAgo(doc.created_at)}
            </p>
            {doc.error_message && <p className="mt-2 text-[13px] text-ink-2">{doc.error_message}</p>}
            {doc.status === "ready" && (
              <p className="mt-2 text-[13px] text-ink-2">
                {toReview > 0 ? `${plural(toReview, "detail")} waiting for your review` : doc.counts.applied > 0 ? `${plural(doc.counts.applied, "detail")} added to your profile` : "Reviewed"}
              </p>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            {doc.status === "ready" && (
              <ButtonLink href={`/app/cv/${doc.id}`} size="sm" variant={toReview > 0 ? "primary" : "secondary"} className="hidden sm:inline-flex">
                {toReview > 0 ? "Review" : "Open"}
              </ButtonLink>
            )}
            {doc.status === "failed" && (
              <Button size="sm" variant="secondary" icon={<RotateCw className="h-3.5 w-3.5" />} onClick={() => void act(() => marketApi.reprocessDocument(doc.id), "Trying again…")}>
                Retry
              </Button>
            )}
            <Popover
              trigger={({ toggle, open }) => (
                <button type="button" onClick={toggle} aria-expanded={open} aria-label={`Actions for ${doc.label}`} className="grid h-9 w-9 place-items-center rounded-full text-ink-3 transition-colors hover:bg-surface-2 hover:text-ink">
                  <MoreHorizontal className="h-4 w-4" />
                </button>
              )}
            >
              {(close) => (
                <>
                  {doc.status === "ready" && (
                    <Link href={`/app/cv/${doc.id}`} onClick={close} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-[13.5px] hover:bg-surface-2 sm:hidden">
                      <Eye className="h-4 w-4" /> Review details
                    </Link>
                  )}
                  {!doc.is_primary && (
                    <MenuItem onClick={() => { close(); void act(() => marketApi.updateDocument(doc.id, { is_primary: true }), "Set as your primary CV"); }}>
                      <Star className="h-4 w-4" /> Make primary
                    </MenuItem>
                  )}
                  {doc.status === "ready" && (
                    <MenuItem
                      onClick={() => {
                        close();
                        void act(
                          () => aiApi.setAssistant(doc.id, !doc.assistant_enabled),
                          doc.assistant_enabled ? "The career coach can no longer search this CV" : "The career coach can now search this CV",
                        );
                      }}
                    >
                      <Compass className="h-4 w-4" /> {doc.assistant_enabled ? "Turn off for the coach" : "Use with the career coach"}
                    </MenuItem>
                  )}
                  <MenuItem onClick={() => { close(); setRenaming(true); }}>
                    <Pencil className="h-4 w-4" /> Rename
                  </MenuItem>
                  {doc.status !== "quarantined" && (
                    <a href={marketApi.documentFileUrl(doc.id)} onClick={close} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-[13.5px] hover:bg-surface-2">
                      <Download className="h-4 w-4" /> Download original
                    </a>
                  )}
                  <MenuItem danger onClick={() => { close(); setDeleting(true); }}>
                    <Trash2 className="h-4 w-4" /> Delete
                  </MenuItem>
                </>
              )}
            </Popover>
          </div>
        </div>
        {doc.status === "ready" && (
          <ButtonLink href={`/app/cv/${doc.id}`} size="sm" variant={toReview > 0 ? "primary" : "secondary"} className="mt-4 w-full sm:hidden">
            {toReview > 0 ? "Review details" : "Open"}
          </ButtonLink>
        )}
      </Card>
      <RenameDialog open={renaming} onClose={() => setRenaming(false)} doc={doc} onSaved={onChange} />
      <DeleteDialog open={deleting} onClose={() => setDeleting(false)} doc={doc} onDeleted={onChange} />
    </motion.li>
  );
}

function RenameDialog({ open, onClose, doc, onSaved }: { open: boolean; onClose: () => void; doc: DocumentSummary; onSaved: () => void }) {
  const [label, setLabel] = useState(doc.label);
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      await marketApi.updateDocument(doc.id, { label: label.trim() });
      toast("Renamed");
      onSaved();
      onClose();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setSaving(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Rename this version"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={() => void save()} loading={saving} disabled={!label.trim()}>Save</Button>
        </>
      }
    >
      <TextField label="Version name" value={label} maxLength={80} onChange={(e) => setLabel(e.target.value)} autoFocus />
    </Dialog>
  );
}

function DeleteDialog({ open, onClose, doc, onDeleted }: { open: boolean; onClose: () => void; doc: DocumentSummary; onDeleted?: () => void }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      await marketApi.deleteDocument(doc.id);
      toast("Deleted the file and everything extracted from it");
      onClose();
      if (onDeleted) onDeleted();
      else router.push("/app/cv");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Delete “${doc.label}”?`}
      description="The file and everything we extracted from it are removed for good. Details you already added to your profile stay there. Applications you sent keep only this version's name."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Keep it</Button>
          <Button variant="ember" onClick={() => void remove()} loading={busy} icon={<Trash2 className="h-4 w-4" />}>Delete</Button>
        </>
      }
    >
      <p className="text-[13.5px] text-ink-2">{doc.filename}</p>
    </Dialog>
  );
}

/* ── Review screen ─────────────────────────────────────────────────────────── */

const GROUPS: { title: string; types: EntityType[]; hint?: string }[] = [
  { title: "About you", types: ["name", "headline", "location", "summary", "years_experience"] },
  { title: "Contact & links", types: ["email", "phone", "link"], hint: "Email and phone stay on your CV. Your account email doesn't change." },
  { title: "Experience", types: ["experience"] },
  { title: "Education", types: ["education"] },
];

const typeLabel: Record<EntityType, string> = {
  name: "Name",
  email: "Email",
  phone: "Phone",
  location: "Location",
  link: "Link",
  headline: "Headline",
  summary: "Summary",
  skill: "Skill",
  experience: "Role",
  education: "Education",
  years_experience: "Years of experience",
};

function effective(e: ExtractedEntity): EntityValue {
  return e.corrected_value ?? e.value;
}

function str(v: unknown) {
  return v === null || v === undefined ? "" : String(v);
}

function monthLabel(v: unknown) {
  const s = str(v);
  if (!s) return "";
  const [y, m] = s.split("-");
  if (!m) return y!;
  return new Date(Number(y), Number(m) - 1, 1).toLocaleDateString(undefined, { month: "short", year: "numeric" });
}

function describe(e: ExtractedEntity): { primary: string; secondary?: string; body?: string } {
  const v = effective(e);
  switch (e.entity_type) {
    case "experience": {
      const when = [monthLabel(v.start), v.current ? "Present" : monthLabel(v.end)].filter(Boolean).join(" – ");
      return { primary: str(v.title) || "Untitled role", secondary: [str(v.company) || "Company missing", str(v.location), when].filter(Boolean).join(" · "), body: str(v.description) };
    }
    case "education":
      return { primary: [str(v.degree), str(v.field)].filter(Boolean).join(", ") || "Degree missing", secondary: [str(v.institution) || "Institution missing", [v.start_year, v.end_year].filter(Boolean).join(" – ")].filter(Boolean).join(" · ") };
    case "link":
      return { primary: str(v.url), secondary: str(v.kind) };
    case "years_experience":
      return { primary: `${str(v.years)} years`, secondary: v.basis === "dates" ? "Worked out from your dated roles, overlaps counted once" : "As stated in your CV" };
    case "skill":
      return { primary: str(v.name) };
    default:
      return { primary: str(v[e.entity_type] ?? Object.values(v)[0]) };
  }
}

export function ResumeReview({ id }: { id: string }) {
  const doc = useApi(() => marketApi.document(id), [id]);
  const busy = doc.data ? BUSY.includes(doc.data.status) : false;
  usePoll(() => void doc.reload(), 2000, busy);
  const [applyOpen, setApplyOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [bulk, setBulk] = useState(false);

  if (doc.loading && !doc.data) return <ListSkeleton rows={4} />;
  if (doc.error && !doc.data) return <ErrorState message={errorMessage(doc.error)} onRetry={() => void doc.reload()} />;
  const d = doc.data!;

  const replace = (e: ExtractedEntity) => doc.setData((prev) => (prev ? { ...prev, entities: prev.entities.map((x) => (x.id === e.id ? e : x)) } : prev));
  const reload = () => void doc.reload();
  const entities = d.entities;
  const accepted = entities.filter((e) => e.status === "accepted" || e.status === "edited");
  const pending = entities.filter((e) => e.status === "pending");

  const acceptConfident = async () => {
    setBulk(true);
    try {
      const next = await marketApi.reviewAll(d.id, { status: "accepted", min_confidence: 0.8 });
      doc.setData(next);
      toast("Accepted the details we're confident about");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBulk(false);
    }
  };

  return (
    <div className="space-y-6">
      <Link href="/app/cv" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> Resume centre
      </Link>
      <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={d.status} />
            {d.is_primary && <Badge tone="ink"><Star className="h-3 w-3" /> Primary</Badge>}
          </div>
          <motion.h1 initial={{ opacity: 0, y: 12, filter: "blur(8px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={{ duration: 0.8, ease: EASE }} className="text-display mt-2 truncate text-[clamp(1.8rem,4vw,2.8rem)]">
            {d.label}
          </motion.h1>
          <p className="mt-1 truncate text-[13px] text-ink-3">
            {d.filename} · {bytes(d.size_bytes)}
            {d.page_count ? ` · ${plural(d.page_count, "page")}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {d.status !== "quarantined" && (
            <a href={marketApi.documentFileUrl(d.id)} className="inline-flex h-11 items-center gap-2 rounded-full border border-line bg-surface px-4 text-[13.5px] transition-colors hover:bg-surface-2">
              <Download className="h-4 w-4" /> Original
            </a>
          )}
          <Button variant="ghost" onClick={() => setDeleting(true)} icon={<Trash2 className="h-4 w-4" />}>Delete</Button>
          {d.status === "ready" && (
            <Button onClick={() => setApplyOpen(true)} disabled={accepted.length === 0} icon={<Sparkles className="h-4 w-4" />}>
              Add {accepted.length > 0 ? plural(accepted.length, "detail") : "details"} to profile
            </Button>
          )}
        </div>
      </header>

      {busy && <Processing />}
      {d.status === "failed" && <Failed doc={d} onRetry={reload} />}
      {d.status === "quarantined" && <Quarantined doc={d} />}

      {d.status === "ready" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="min-w-0 space-y-5">
            <Card className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
              <div>
                <p className="text-[14.5px] font-medium">{pending.length > 0 ? `${plural(pending.length, "detail")} to check` : "All details reviewed"}</p>
                <p className="text-[12.5px] text-ink-3">Accept, fix or reject each one. Only accepted details are added to your profile.</p>
              </div>
              {pending.length > 0 && (
                <Button variant="secondary" size="sm" onClick={() => void acceptConfident()} loading={bulk} icon={<Check className="h-4 w-4" />}>
                  Accept all ≥ 80%
                </Button>
              )}
            </Card>

            {GROUPS.map((g) => {
              const items = entities.filter((e) => g.types.includes(e.entity_type));
              if (items.length === 0) return null;
              return (
                <section key={g.title} aria-label={g.title} className="space-y-3">
                  <div>
                    <h2 className="text-[17px] font-medium tracking-[-0.02em]">{g.title}</h2>
                    {g.hint && <p className="text-[12.5px] text-ink-3">{g.hint}</p>}
                  </div>
                  <ul className="space-y-3">
                    {items.map((e, i) => (
                      <EntityCard key={e.id} docId={d.id} entity={e} index={i} onChange={replace} />
                    ))}
                  </ul>
                </section>
              );
            })}
            <SkillsReview docId={d.id} entities={entities.filter((e) => e.entity_type === "skill")} onChange={replace} onBulk={(next) => doc.setData(next)} />
            {entities.length === 0 && (
              <EmptyState icon={<FileText className="h-5 w-5" />} title="We couldn't pick out any details" body="The text is below. You can still fill in your profile by hand." action={<ButtonLink href="/app/profile" size="sm">Open profile</ButtonLink>} />
            )}
          </div>
          <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
            <ReadQuality doc={d} />
            <ExtractedText doc={d} />
          </aside>
        </div>
      )}

      <ApplyDialog open={applyOpen} onClose={() => setApplyOpen(false)} doc={d} accepted={accepted} onApplied={reload} />
      <DeleteDialog open={deleting} onClose={() => setDeleting(false)} doc={d} />
    </div>
  );
}

function Processing() {
  const steps = ["Safety scan", "Reading text", "Finding details"];
  return (
    <Card className="grain relative overflow-hidden p-6 sm:p-8" aria-live="polite">
      <div className="pointer-events-none absolute -left-10 -top-16 h-56 w-56 animate-pulse rounded-full bg-peach/30 blur-3xl" />
      <div className="relative flex items-center gap-3">
        <Loader2 className="h-5 w-5 animate-spin text-ember" />
        <p className="text-[16px] font-medium">Reading your CV…</p>
      </div>
      <p className="relative mt-1 text-[13.5px] text-ink-2">Scans take a little longer: each page is straightened and read with OCR. This page updates by itself.</p>
      <ol className="relative mt-5 grid grid-cols-1 gap-2 sm:grid-cols-3">
        {steps.map((s, i) => (
          <motion.li key={s} initial={{ opacity: 0.3 }} animate={{ opacity: [0.35, 1, 0.35] }} transition={{ duration: 2.4, repeat: Infinity, delay: i * 0.8 }} className="rounded-2xl bg-surface-2 px-4 py-3 text-[13px]">
            {s}
          </motion.li>
        ))}
      </ol>
    </Card>
  );
}

function Failed({ doc, onRetry }: { doc: DocumentDetail; onRetry: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Card className="p-6">
      <div className="flex items-start gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-warning-soft text-warning"><CircleAlert className="h-5 w-5" /></span>
        <div className="min-w-0">
          <h2 className="text-[16px] font-medium">We couldn&apos;t read this file</h2>
          <p className="mt-1 text-[13.5px] text-ink-2">{doc.error_message ?? "Something went wrong while reading it."}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="secondary"
              loading={busy}
              icon={<RotateCw className="h-3.5 w-3.5" />}
              onClick={async () => {
                setBusy(true);
                try {
                  await marketApi.reprocessDocument(doc.id);
                  onRetry();
                } catch (err) {
                  toast(errorMessage(err), "danger");
                } finally {
                  setBusy(false);
                }
              }}
            >
              Try again
            </Button>
            <ButtonLink href="/app/cv" size="sm" variant="ghost">Upload a different file</ButtonLink>
          </div>
        </div>
      </div>
    </Card>
  );
}

function Quarantined({ doc }: { doc: DocumentDetail }) {
  return (
    <Card className="border-danger/30 p-6">
      <div className="flex items-start gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-danger-soft text-danger"><ShieldAlert className="h-5 w-5" /></span>
        <div className="min-w-0">
          <h2 className="text-[16px] font-medium">This file was blocked by our safety scan</h2>
          <p className="mt-1 text-[13.5px] leading-relaxed text-ink-2">
            It contains active content (such as macros, scripts or embedded files) that a CV never needs, so we didn&apos;t open it and it can&apos;t be downloaded. Export your CV again as a plain PDF or Word file and upload that copy.
          </p>
          {doc.scan_findings.length > 0 && (
            <p className="mt-3 font-mono text-[11.5px] text-ink-3">Findings: {doc.scan_findings.join(", ")}</p>
          )}
        </div>
      </div>
    </Card>
  );
}

function Confidence({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone = value >= 0.8 ? "bg-success" : value >= 0.6 ? "bg-warning" : "bg-danger";
  const label = value >= 0.8 ? "Confident" : value >= 0.6 ? "Please check" : "Unsure";
  return (
    <span className="inline-flex items-center gap-2" title={`${pct}% confidence`}>
      <span className="h-1.5 w-14 overflow-hidden rounded-full bg-surface-3" aria-hidden>
        <motion.span className={cn("block h-full rounded-full", tone)} initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 0.8, ease: EASE }} />
      </span>
      <span className="text-[11.5px] tabular-nums text-ink-3">
        {label} · {pct}%
      </span>
    </span>
  );
}

function EntityStatusMark({ status }: { status: ExtractedEntity["status"] }) {
  if (status === "applied") return <Badge tone="dusk">On profile</Badge>;
  if (status === "edited") return <Badge tone="success" dot>Accepted · edited</Badge>;
  if (status === "accepted") return <Badge tone="success" dot>Accepted</Badge>;
  if (status === "rejected") return <Badge tone="neutral">Rejected</Badge>;
  return null;
}

function useReview(docId: string, onChange: (e: ExtractedEntity) => void) {
  const [busy, setBusy] = useState<string | null>(null);
  const set = async (e: ExtractedEntity, status: "accepted" | "rejected" | "pending") => {
    setBusy(e.id);
    try {
      onChange(await marketApi.reviewEntity(docId, e.id, { status }));
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(null);
    }
  };
  return { busy, set };
}

function EntityCard({ docId, entity: e, index, onChange }: { docId: string; entity: ExtractedEntity; index: number; onChange: (e: ExtractedEntity) => void }) {
  const [editing, setEditing] = useState(false);
  const [showSource, setShowSource] = useState(false);
  const { busy, set } = useReview(docId, onChange);
  const view = describe(e);
  const locked = e.status === "applied";
  const isAccepted = e.status === "accepted" || e.status === "edited";

  return (
    <motion.li initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 6) * 0.04, duration: 0.5, ease: EASE }}>
      <Card as="article" className={cn("p-4 transition-[opacity,border-color] duration-300 sm:p-5", e.status === "rejected" && "opacity-55", isAccepted && "border-success/30")}>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="eyebrow text-ink-3">{typeLabel[e.entity_type]}</span>
              <EntityStatusMark status={e.status} />
            </div>
            <p className={cn("mt-1.5 break-words text-[15px] font-medium", e.status === "rejected" && "line-through decoration-ink-4")}>{view.primary || "—"}</p>
            {view.secondary && <p className="mt-0.5 break-words text-[13px] text-ink-2">{view.secondary}</p>}
            {view.body && <p className="mt-2 line-clamp-4 whitespace-pre-line text-[13px] leading-relaxed text-ink-3">{view.body}</p>}
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
              <Confidence value={e.confidence} />
              {e.evidence && (
                <button type="button" onClick={() => setShowSource((s) => !s)} aria-expanded={showSource} className="text-[12px] text-ink-3 underline decoration-ink/20 underline-offset-4 hover:text-ink">
                  {showSource ? "Hide source" : `Where we found this${e.page ? ` · page ${e.page}` : ""}`}
                </button>
              )}
            </div>
            <AnimatePresence initial={false}>
              {showSource && e.evidence && (
                <motion.pre initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="mt-2 overflow-hidden whitespace-pre-wrap break-words rounded-xl bg-surface-2 px-3 py-2 font-mono text-[11.5px] leading-relaxed text-ink-2">
                  {e.evidence}
                </motion.pre>
              )}
            </AnimatePresence>
          </div>
          {!locked && (
            <div className="flex shrink-0 gap-1.5">
              <IconAction label={isAccepted ? "Undo accept" : "Accept"} active={isAccepted} tone="success" onClick={() => void set(e, isAccepted ? "pending" : "accepted")} busy={busy === e.id}>
                <Check className="h-4 w-4" />
              </IconAction>
              <IconAction label="Edit" onClick={() => setEditing(true)}>
                <Pencil className="h-4 w-4" />
              </IconAction>
              <IconAction label={e.status === "rejected" ? "Undo reject" : "Reject"} active={e.status === "rejected"} tone="danger" onClick={() => void set(e, e.status === "rejected" ? "pending" : "rejected")}>
                <X className="h-4 w-4" />
              </IconAction>
            </div>
          )}
        </div>
      </Card>
      <EditEntityDialog open={editing} onClose={() => setEditing(false)} docId={docId} entity={e} onSaved={onChange} />
    </motion.li>
  );
}

function IconAction({ label, onClick, children, active, tone, busy }: { label: string; onClick: () => void; children: React.ReactNode; active?: boolean; tone?: "success" | "danger"; busy?: boolean }) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.88 }}
      onClick={onClick}
      aria-label={label}
      aria-pressed={active}
      title={label}
      disabled={busy}
      className={cn(
        "grid h-10 w-10 place-items-center rounded-full border transition-colors duration-300",
        active && tone === "success" && "border-success bg-success text-surface",
        active && tone === "danger" && "border-ink bg-ink text-surface",
        !active && "border-line bg-surface text-ink-2 hover:border-ink/30 hover:text-ink",
      )}
    >
      {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : children}
    </motion.button>
  );
}

function SkillsReview({ docId, entities, onChange, onBulk }: { docId: string; entities: ExtractedEntity[]; onChange: (e: ExtractedEntity) => void; onBulk: (d: DocumentDetail) => void }) {
  const { busy, set } = useReview(docId, onChange);
  const [editing, setEditing] = useState<ExtractedEntity | null>(null);
  const [all, setAll] = useState(false);
  if (entities.length === 0) return null;
  const open = entities.filter((e) => e.status !== "applied");

  return (
    <section aria-label="Skills" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-medium tracking-[-0.02em]">Skills</h2>
          <p className="text-[12.5px] text-ink-3">Tap a skill to accept it. Skills marked “new” aren&apos;t in our list yet; they&apos;re added when you accept them.</p>
        </div>
        {open.some((e) => e.status === "pending") && (
          <Button
            size="sm"
            variant="ghost"
            loading={all}
            onClick={async () => {
              setAll(true);
              try {
                onBulk(await marketApi.reviewAll(docId, { status: "accepted", entity_types: ["skill"], min_confidence: 0.6 }));
              } catch (err) {
                toast(errorMessage(err), "danger");
              } finally {
                setAll(false);
              }
            }}
          >
            Accept listed skills
          </Button>
        )}
      </div>
      <Card className="p-4 sm:p-5">
        <ul className="flex flex-wrap gap-2">
          {entities.map((e) => {
            const v = effective(e);
            const on = e.status === "accepted" || e.status === "edited" || e.status === "applied";
            const isNew = !v.skill_id;
            return (
              <li key={e.id}>
                <motion.button
                  type="button"
                  layout
                  whileTap={{ scale: 0.94 }}
                  disabled={e.status === "applied" || busy === e.id}
                  onClick={() => void set(e, on ? "rejected" : "accepted")}
                  onContextMenu={(ev) => {
                    ev.preventDefault();
                    setEditing(e);
                  }}
                  aria-pressed={on}
                  title={`${Math.round(e.confidence * 100)}% confidence${e.evidence ? ` · “${e.evidence}”` : ""}`}
                  className={cn(
                    "inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[13px] transition-colors duration-300",
                    on ? "border-ink bg-ink text-surface" : e.status === "rejected" ? "border-line bg-surface-2 text-ink-4 line-through" : "border-line bg-surface text-ink-2 hover:border-ink/30",
                  )}
                >
                  {on ? <Check className="h-3.5 w-3.5" /> : <span className={cn("h-1.5 w-1.5 rounded-full", e.confidence >= 0.8 ? "bg-success" : e.confidence >= 0.6 ? "bg-warning" : "bg-danger")} />}
                  {str(v.name)}
                  {isNew && <span className={cn("rounded-full px-1.5 font-mono text-[9.5px] uppercase", on ? "bg-surface/15" : "bg-dusk-200/70 text-tide")}>new</span>}
                </motion.button>
              </li>
            );
          })}
        </ul>
        <p className="mt-3 text-[11.5px] text-ink-4">Dot colour shows confidence: green ≥ 80%, amber ≥ 60%. On a computer, right-click a skill to rename it.</p>
      </Card>
      {editing && <EditEntityDialog open onClose={() => setEditing(null)} docId={docId} entity={editing} onSaved={onChange} />}
    </section>
  );
}

function ReadQuality({ doc }: { doc: DocumentDetail }) {
  return (
    <Card className="p-5">
      <h2 className="text-[14.5px] font-medium">How we read it</h2>
      <p className="mt-1 flex items-center gap-1.5 text-[12.5px] text-ink-3">
        <ShieldCheck className="h-3.5 w-3.5 text-success" /> Safety scan passed{doc.scan_engine ? ` (${doc.scan_engine.replace("+", " + ")} checks)` : ""}
      </p>
      <ul className="mt-4 space-y-2.5">
        {doc.pages.map((p) => (
          <PageRow key={p.page} page={p} />
        ))}
      </ul>
    </Card>
  );
}

function PageRow({ page: p }: { page: PageInfo }) {
  const method = p.method === "ocr" ? "OCR (scanned)" : p.method === "docx" ? "Word text" : "Text layer";
  return (
    <li className="rounded-2xl bg-surface-2 px-3.5 py-3">
      <div className="flex items-center justify-between gap-2 text-[13px]">
        <span className="font-medium">Page {p.page}</span>
        <span className="text-ink-3">{method}</span>
      </div>
      {p.ocr_confidence !== null && (
        <div className="mt-2">
          <Confidence value={p.ocr_confidence} />
        </div>
      )}
      {p.flags.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {p.flags.map((f) => (
            <Badge key={f} tone={f === "deskewed" || f.startsWith("rotated") ? "dusk" : "warning"}>
              {flagCopy[f] ?? f}
            </Badge>
          ))}
        </div>
      )}
    </li>
  );
}

function ExtractedText({ doc }: { doc: DocumentDetail }) {
  const [open, setOpen] = useState(false);
  return (
    <Card className="p-5">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full items-center justify-between text-left">
        <span className="text-[14.5px] font-medium">Text we extracted</span>
        <span className="text-[12.5px] text-ink-3">{open ? "Hide" : "Show"}</span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
            <div className="mt-3 max-h-[28rem] space-y-4 overflow-y-auto pr-1" data-lenis-prevent>
              {doc.sections.map((s) => (
                <div key={s.id}>
                  <p className="eyebrow text-ink-3">{s.heading ?? (s.kind === "header" ? "Top of the page" : s.kind)}</p>
                  <p className="mt-1 whitespace-pre-wrap break-words text-[12.5px] leading-relaxed text-ink-2">{s.content}</p>
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  );
}

/* ── Edit dialog: one form per detail type ─────────────────────────────────── */

type Draft = Record<string, string | boolean>;

function toDraft(e: ExtractedEntity): Draft {
  const v = effective(e);
  const out: Draft = {};
  for (const [k, val] of Object.entries(v)) out[k] = typeof val === "boolean" ? val : val === null || val === undefined ? "" : String(val);
  if (e.entity_type === "experience") out.current = Boolean(v.current);
  if (e.entity_type === "link" && !out.kind) out.kind = "portfolio";
  return out;
}

function fromDraft(type: EntityType, d: Draft): EntityValue {
  const s = (k: string) => (typeof d[k] === "string" ? (d[k] as string).trim() : "");
  const opt = (k: string) => s(k) || null;
  const num = (k: string) => (s(k) ? Number(s(k)) : null);
  switch (type) {
    case "experience":
      return { title: s("title"), company: s("company"), location: opt("location"), start: s("start"), end: d.current ? null : opt("end"), current: Boolean(d.current), description: opt("description") };
    case "education":
      return { institution: s("institution"), degree: s("degree"), field: opt("field"), start_year: num("start_year"), end_year: num("end_year") };
    case "link":
      return { kind: s("kind") || "portfolio", url: s("url") };
    case "skill":
      return { name: s("name"), skill_id: null };
    case "years_experience":
      return { years: num("years") ?? 0, basis: "stated" };
    default:
      return { [type]: s(type) };
  }
}

function EditEntityDialog({ open, onClose, docId, entity, onSaved }: { open: boolean; onClose: () => void; docId: string; entity: ExtractedEntity; onSaved: (e: ExtractedEntity) => void }) {
  const [draft, setDraft] = useState<Draft>(() => toDraft(entity));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const t = entity.entity_type;
  const field = (k: string) => ({
    value: typeof draft[k] === "string" ? (draft[k] as string) : "",
    onChange: (ev: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setDraft((p) => ({ ...p, [k]: ev.target.value })),
  });

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      onSaved(await marketApi.reviewEntity(docId, entity.id, { status: "accepted", value: fromDraft(t, draft) }));
      toast("Saved and accepted");
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Edit ${typeLabel[t].toLowerCase()}`}
      description="Your correction is saved and accepted. It goes on your profile when you add the accepted details."
      wide={t === "experience"}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={() => void save()} loading={saving}>Save & accept</Button>
        </>
      }
    >
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {t === "experience" && (
          <>
            <TextField label="Job title" {...field("title")} maxLength={120} />
            <TextField label="Company" {...field("company")} maxLength={160} />
            <TextField label="Location" {...field("location")} maxLength={120} className="sm:col-span-2" />
            <TextField label="Start" type="month" {...field("start")} />
            <TextField label="End" type="month" {...field("end")} disabled={Boolean(draft.current)} />
            <Checkbox className="sm:col-span-2" label="I currently work here" checked={Boolean(draft.current)} onChange={(ev) => setDraft((p) => ({ ...p, current: ev.target.checked }))} />
            <TextArea label="Description" {...field("description")} maxLength={4000} optional className="sm:col-span-2" />
          </>
        )}
        {t === "education" && (
          <>
            <TextField label="Institution" {...field("institution")} maxLength={160} className="sm:col-span-2" />
            <TextField label="Degree" {...field("degree")} maxLength={120} />
            <TextField label="Field of study" {...field("field")} maxLength={120} />
            <TextField label="Start year" type="number" inputMode="numeric" {...field("start_year")} />
            <TextField label="End year" type="number" inputMode="numeric" {...field("end_year")} />
          </>
        )}
        {t === "link" && (
          <>
            <SelectField
              label="Type"
              {...field("kind")}
              options={[
                { value: "linkedin", label: "LinkedIn" },
                { value: "github", label: "GitHub / GitLab" },
                { value: "portfolio", label: "Portfolio" },
                { value: "other", label: "Other" },
              ]}
            />
            <TextField label="Web address" type="url" {...field("url")} maxLength={300} />
          </>
        )}
        {t === "summary" && <TextArea label="Summary" {...field("summary")} maxLength={2000} count className="sm:col-span-2" />}
        {t === "skill" && <TextField label="Skill" {...field("name")} maxLength={80} className="sm:col-span-2" />}
        {t === "years_experience" && <TextField label="Years of experience" type="number" min={0} max={60} step={0.5} {...field("years")} />}
        {(["name", "email", "phone", "location", "headline"] as EntityType[]).includes(t) && (
          <TextField label={typeLabel[t]} type={t === "email" ? "email" : t === "phone" ? "tel" : "text"} {...field(t)} maxLength={160} className="sm:col-span-2" />
        )}
      </div>
      {error && (
        <p role="alert" className="mt-4 rounded-2xl bg-danger-soft px-3.5 py-2.5 text-[13px] text-danger">
          {error}
        </p>
      )}
    </Dialog>
  );
}

function ApplyDialog({ open, onClose, doc, accepted, onApplied }: { open: boolean; onClose: () => void; doc: DocumentDetail; accepted: ExtractedEntity[]; onApplied: () => void }) {
  const [busy, setBusy] = useState(false);
  const counts = accepted.reduce<Record<string, number>>((acc, e) => ({ ...acc, [e.entity_type]: (acc[e.entity_type] ?? 0) + 1 }), {});
  const lines = Object.entries(counts).map(([t, n]) => `${typeLabel[t as EntityType]}${n > 1 ? ` × ${n}` : ""}`);
  const apply = async () => {
    setBusy(true);
    try {
      const res = await marketApi.applyDocument(doc.id);
      const total = Object.values(res.applied).reduce((a, b) => a + (b ?? 0), 0);
      toast(total > 0 ? `Added ${plural(total, "detail")} to your profile` : "Your profile already had these details");
      onClose();
      onApplied();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Add these details to your profile?"
      description="Headline, summary, location and links replace what's on your profile now. Skills, roles and education are added, and anything already there isn't duplicated. Email and phone stay on your CV."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Not yet</Button>
          <Button onClick={() => void apply()} loading={busy} icon={<Sparkles className="h-4 w-4" />}>Add to profile</Button>
        </>
      }
    >
      <ul className="flex flex-wrap gap-2">
        {lines.map((l) => (
          <li key={l}>
            <Badge tone="success" dot>{l}</Badge>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

/** Ready CVs for the apply dialog, with the primary one as the default choice. */
export function useReadyResumes() {
  const docs = useApi(() => marketApi.documents(), []);
  const ready = (docs.data ?? []).filter((d) => d.status === "ready");
  return { loading: docs.loading && !docs.data, ready, primaryId: ready.find((d) => d.is_primary)?.id ?? ready[0]?.id ?? null };
}

export function ResumePicker({ resumes, value, onChange }: { resumes: ReturnType<typeof useReadyResumes>; value: string | null; onChange: (id: string | null) => void }) {
  if (resumes.loading) return <div className="h-12 animate-pulse rounded-2xl bg-surface-2" />;
  if (resumes.ready.length === 0)
    return (
      <p className="rounded-2xl bg-surface-2 px-3.5 py-3 text-[13px] text-ink-2">
        No CV attached.{" "}
        <Link href="/app/cv" className="underline underline-offset-4 hover:text-ink">
          Upload one
        </Link>{" "}
        to send it with your applications.
      </p>
    );
  return (
    <SelectField
      label="CV to send"
      optional
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value || null)}
      options={[...resumes.ready.map((d) => ({ value: d.id, label: `${d.label}${d.is_primary ? " (primary)" : ""}` })), { value: "", label: "Don't attach a CV" }]}
    />
  );
}
