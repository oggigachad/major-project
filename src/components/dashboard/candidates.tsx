"use client";

/* ------------------------------------------------------------------ */
/* Candidates — searchable, filterable, sortable table + detail drawer  */
/* ------------------------------------------------------------------ */

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import {
  Search,
  ChevronDown,
  Eye,
  ArrowRightCircle,
  X,
  Star,
  Check,
  CircleAlert,
  AlertCircle,
  CalendarClock,
  Quote,
  Code2,
  FileText,
  Sparkles,
  RotateCcw,
  Plus,
  Copy,
  CheckCheck,
  Mail,
  Users,
} from "lucide-react";
import { EASE } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch, apiUrl } from "@/lib/api-client";
import { useDashboard } from "./context";
import { ScoreRing } from "./charts";
import { STAGE_FLOW, STAGE_META, type Candidate, type Stage } from "./data";

type SortKey = "recent" | "match" | "composite" | "name";

const FILTERS: (Stage | "all")[] = [
  "all",
  "screening",
  "assessment",
  "interview",
  "offer",
  "hired",
  "rejected",
];

/* ------------------------------------------------------------------ */
/* Detail drawer                                                        */
/* ------------------------------------------------------------------ */

const TABS = [
  { key: "overview", label: "Overview", icon: FileText },
  { key: "assessment", label: "Assessment", icon: Sparkles },
  { key: "interview", label: "Interview", icon: CalendarClock },
  { key: "task", label: "Coding", icon: Code2 },
] as const;

type TabKey = (typeof TABS)[number]["key"];

function ScoreRow({
  label,
  value,
  pending = false,
}: {
  label: string;
  value: number;
  pending?: boolean;
}) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-36 shrink-0 text-[13px] text-[#55524a]">{label}</span>
      {pending || value <= 0 ? (
        <div className="flex flex-1 items-center justify-between">
          <span className="inline-flex items-center rounded-full bg-[#faf8ef] px-2.5 py-0.5 text-[11px] font-medium text-[#5c584f] border border-[#e5e2d2]">
            Pending assessment
          </span>
          <span className="text-[12px] font-medium text-[#5c584f]">—</span>
        </div>
      ) : (
        <>
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[#e5e2d2]">
            <motion.div
              initial={{ scaleX: 0 }}
              animate={{ scaleX: 1 }}
              transition={{ duration: 0.9, ease: EASE }}
              style={{ width: `${value}%` }}
              className={cn(
                "h-full origin-left rounded-full",
                value >= 85
                  ? "bg-[#58632e]"
                  : value >= 70
                  ? "bg-[#8a9455]"
                  : value >= 50
                  ? "bg-[#c9b96a]"
                  : "bg-[#a15b48]"
              )}
            />
          </div>
          <span className="w-8 shrink-0 text-right text-[12.5px] font-semibold tabular-nums text-[#1d1b15]">
            {value}
          </span>
        </>
      )}
    </div>
  );
}

function EmptyTab({
  icon: Icon,
  title,
  body,
  action,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  body: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-3 py-10 text-center">
      <span className="grid size-12 place-items-center rounded-2xl bg-[#eeece1] text-[#5c584f]">
        <Icon className="size-5" />
      </span>
      <div>
        <p className="font-serif-display text-[17px] text-[#1d1b15]">{title}</p>
        <p className="mt-1 max-w-[300px] text-[13px] leading-relaxed text-[#5c584f]">{body}</p>
      </div>
      {action}
    </div>
  );
}

function LinkPanel({
  kind,
  issued,
  busy,
  copied,
  onIssue,
  onCopy,
  retake,
}: {
  kind: "assessment" | "interview";
  issued: { kind: string; url: string; hint: string; emailed: boolean; reused: boolean } | null;
  busy: boolean;
  copied: boolean;
  onIssue: () => void;
  onCopy: () => void;
  retake?: boolean;
}) {
  const label = kind === "assessment" ? "assessment" : "interview";
  const mine = issued && issued.kind === kind ? issued : null;
  return (
    <div className="flex w-full max-w-[360px] flex-col gap-2.5">
      <button
        type="button"
        onClick={onIssue}
        disabled={busy}
        className="inline-flex h-10 items-center justify-center gap-2 rounded-full bg-[#58632e] px-5 text-[13px] font-medium text-white transition-colors hover:bg-[#5a662f] disabled:opacity-60"
      >
        <Copy className="size-4" />
        {retake ? `Authorise ${label} retake` : mine ? `Copy ${label} link again` : `Create ${label} link`}
      </button>
      {mine && (
        <div className="rounded-xl border border-[#d3d8ae] bg-[#f7f9ee] p-3 text-left">
          <p className="text-[12px] font-semibold text-[#454e1e]">
            {mine.reused ? "Existing link" : "Link created"}
            {copied ? " and copied" : ""}
          </p>
          <input
            readOnly
            value={mine.url}
            onFocus={(e) => e.currentTarget.select()}
            aria-label={`${label} link`}
            className="mt-1.5 w-full rounded-md border border-[#e5e2d2] bg-white px-2 py-1.5 font-mono text-[11.5px] text-[#55524a]"
          />
          <p className="mt-2 text-[12px] leading-relaxed text-[#55524a]">
            Opens only for the account registered with {mine.hint || "the candidate's email"}.
            {mine.emailed ? " It was also sent to that address." : ""}
          </p>
          <button type="button" onClick={onCopy} className="mt-2 inline-flex items-center gap-1.5 text-[12px] font-medium text-[#5a662f] hover:underline">
            {copied ? <CheckCheck className="size-3.5" /> : <Copy className="size-3.5" />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      )}
    </div>
  );
}

function Drawer({
  candidate,
  onClose,
}: {
  candidate: Candidate;
  onClose: () => void;
}) {
  const { advanceStage, rejectCandidate, toggleShortlist, screenCandidate, toast } = useDashboard();
  const [tab, setTab] = useState<TabKey>("overview");
  const [copied, setCopied] = useState(false);
  const [linkBusy, setLinkBusy] = useState(false);
  const [issued, setIssued] = useState<{ kind: "assessment" | "interview"; url: string; hint: string; emailed: boolean; reused: boolean } | null>(null);
  const [isScreening, setIsScreening] = useState(false);
  const nextIdx = STAGE_FLOW.indexOf(candidate.stage);
  const nextStage = nextIdx >= 0 && nextIdx < STAGE_FLOW.length - 1 ? STAGE_FLOW[nextIdx + 1] : null;

  const issueLink = async (kind: "assessment" | "interview", retake = false): Promise<void> => {
    setLinkBusy(true);
    try {
      const response = await apiFetch(kind === "assessment" ? "/api/v1/assessments/links" : "/api/v1/interviews/links", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ candidate_id: candidate.id, retake }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (data.code === "RETAKE_REQUIRES_AUTHORIZATION" && !retake) {
          if (window.confirm(`${data.error} Authorise another attempt?`)) {
            setLinkBusy(false);
            return issueLink(kind, true);
          }
          return;
        }
        throw new Error(data.error ?? "Could not create the link");
      }
      const url = `${window.location.origin}${data.path}`;
      let copiedNow = false;
      try {
        await navigator.clipboard.writeText(url);
        copiedNow = true;
      } catch {
        /* clipboard blocked: the link stays visible below */
      }
      setIssued({ kind, url, hint: data.email_hint ?? "", emailed: Boolean(data.emailed), reused: Boolean(data.reused) });
      setCopied(copiedNow);
      window.setTimeout(() => setCopied(false), 2200);
    } catch (error) {
      toast(error instanceof Error ? error.message : "Could not create the link", { tone: "error" });
    } finally {
      setLinkBusy(false);
    }
  };

  const erase = async () => {
    if (!window.confirm(`Erase every record for ${candidate.name}? This removes their assessments, interviews, scores and stored files and cannot be undone.`)) return;
    const res = await apiFetch(`/api/v1/candidates/${candidate.id}`, { method: "DELETE" });
    if (res.ok) {
      toast(`${candidate.name}'s data was erased`);
      onClose();
    } else {
      const data = await res.json().catch(() => ({}));
      toast(data.error ?? "The data could not be erased.", { tone: "error" });
    }
  };

  const copyIssued = async () => {
    if (!issued) return;
    try {
      await navigator.clipboard.writeText(issued.url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      toast("Copy the link from the box below.", { tone: "info" });
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);

  return (
    <>
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        onClick={onClose}
        className="fixed inset-0 z-[60] bg-[#1d1b15]/45 backdrop-blur-[2px]"
      />
      <motion.aside
        initial={{ x: "100%" }}
        animate={{ x: 0 }}
        exit={{ x: "100%" }}
        transition={{ type: "spring", stiffness: 300, damping: 32 }}
        className="fixed inset-y-0 right-0 z-[61] flex w-full max-w-[540px] flex-col bg-[#fffdf7] shadow-[0_0_80px_rgba(29,27,21,0.3)]"
        role="dialog"
        aria-label={`Candidate details — ${candidate.name}`}
      >
        {/* Header */}
        <div className="shrink-0 border-b border-[#e5e2d2] p-5 pb-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-4">
              {candidate.profilePhotoUrl ? (
                <img
                  src={candidate.profilePhotoUrl}
                  alt={candidate.name}
                  className="size-14 shrink-0 rounded-2xl object-cover border border-[#d9d5c3]"
                />
              ) : (
                <span
                  className={cn(
                    "grid size-14 shrink-0 place-items-center rounded-2xl text-[16px] font-bold",
                    candidate.avatarClass
                  )}
                >
                  {candidate.initials}
                </span>
              )}
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-serif-display text-[22px] leading-tight text-[#1d1b15]">
                    {candidate.name}
                  </h3>
                  {candidate.companyName && (
                    <span className="inline-flex items-center gap-1.5 rounded-md bg-[#eeece1] px-2 py-0.5 text-[10.5px] font-semibold text-[#454e1e]">
                      {candidate.companyLogoUrl && (
                        <img
                          src={candidate.companyLogoUrl}
                          alt={candidate.companyName}
                          className="size-3.5 rounded object-contain"
                        />
                      )}
                      {candidate.companyName}
                    </span>
                  )}
                </div>
                <p className="mt-0.5 text-[13.5px] text-[#55524a]">{candidate.role}</p>
                <p className="mt-0.5 text-[12.5px] text-[#5c584f]">
                  {candidate.location} · Applied {candidate.appliedAt.toLowerCase()} · {candidate.source}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => toggleShortlist(candidate.id)}
                aria-label="Toggle shortlist"
                title={candidate.shortlisted ? "Remove from shortlist" : "Add to shortlist"}
                className={cn(
                  "grid size-9 place-items-center rounded-lg transition-colors",
                  candidate.shortlisted
                    ? "bg-[#dde0b8] text-[#454e1e]"
                    : "text-[#5c584f] hover:bg-[#eeece1] hover:text-[#1d1b15]"
                )}
              >
                <Star className={cn("size-4", candidate.shortlisted && "fill-current")} />
              </button>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close panel"
                className="grid size-9 place-items-center rounded-lg text-[#5c584f] transition-colors hover:bg-[#eeece1] hover:text-[#1d1b15]"
              >
                <X className="size-4" />
              </button>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2.5">
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-semibold",
                STAGE_META[candidate.stage].chip
              )}
            >
              {STAGE_META[candidate.stage].label}
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#f4f2ea] px-3 py-1 text-[12px] font-medium text-[#55524a]">
              <span className="size-1.5 rounded-full bg-[#58632e]" />
              {candidate.email}
            </span>
            <span className="ml-auto flex items-center gap-2">
              <ScoreRing value={candidate.composite ?? candidate.match} size={46} stroke={4} />
              <span className="text-[11px] font-semibold uppercase tracking-wide text-[#5c584f]">
                {candidate.composite != null ? "Overall" : "Match"}
              </span>
            </span>
          </div>
        </div>

        {/* Tabs */}
        <div
          className="flex shrink-0 gap-1 border-b border-[#e5e2d2] px-4"
          role="tablist"
          aria-label="Candidate details"
        >
          {TABS.map((t) => {
            const active = tab === t.key;
            return (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setTab(t.key)}
                className={cn(
                  "relative flex items-center gap-1.5 px-3.5 py-3 text-[13px] font-medium transition-colors",
                  active ? "text-[#1d1b15]" : "text-[#5c584f] hover:text-[#55524a]"
                )}
              >
                <t.icon className="size-[15px]" />
                {t.label}
                {active && (
                  <motion.span
                    layoutId="drawer-tab"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-x-2 -bottom-px h-[2.5px] rounded-full bg-[#58632e]"
                  />
                )}
              </button>
            );
          })}
        </div>

        {/* Content */}
        <div className="nota-scroll flex-1 overflow-y-auto p-5">
          <AnimatePresence mode="wait">
            <motion.div
              key={tab}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.28, ease: EASE }}
              className="flex flex-col gap-5"
            >
              {tab === "overview" && (
                <>
                  <div>
                    <div className="mb-2 flex items-center justify-between">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                        Resume screening
                      </p>
                      <button
                        type="button"
                        disabled={isScreening}
                        onClick={async () => {
                          setIsScreening(true);
                          try {
                            await screenCandidate(candidate.id);
                          } finally {
                            setIsScreening(false);
                          }
                        }}
                        className="inline-flex items-center gap-1.5 rounded-full border border-[#d9d5c3] bg-[#faf8ef] px-3 py-1 text-[11.5px] font-medium text-[#454e1e] transition-colors hover:bg-[#eeece1] disabled:opacity-50"
                      >
                        <Sparkles className={cn("size-3.5", isScreening ? "animate-spin text-[#4d5726]" : "text-[#4d5726]")} />
                        {isScreening ? "Screening..." : candidate.scores.resume > 0 ? "Screen again" : "Run screening"}
                      </button>
                    </div>
                    <p className="text-[14px] leading-relaxed text-[#55524a]">{candidate.summary}</p>
                  </div>
                  <div>
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                      Signal breakdown
                    </p>
                    <div className="flex flex-col gap-2.5">
                      <ScoreRow
                        label="Resume screen"
                        value={candidate.scores.resume}
                        pending={!candidate.resumeUrl || candidate.scores.resume <= 0}
                      />
                      <ScoreRow
                        label="Assessment"
                        value={candidate.scores.assessment}
                        pending={candidate.scores.assessment <= 0}
                      />
                      <ScoreRow
                        label="Interview"
                        value={candidate.scores.interview}
                        pending={candidate.scores.interview <= 0}
                      />
                      <ScoreRow
                        label="Coding task"
                        value={candidate.scores.task}
                        pending={candidate.scores.task <= 0}
                      />
                    </div>
                  </div>
                  <div>
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                      Matched skills
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {candidate.matched.map((s) => (
                        <span
                          key={s}
                          className="rounded-full bg-[#dde0b8] px-2.5 py-1 text-[12px] font-medium text-[#454e1e]"
                        >
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                  {candidate.missing.length > 0 && (
                    <div>
                      <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                        Gaps to probe
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {candidate.missing.map((s) => (
                          <span
                            key={s}
                            className="rounded-full border border-dashed border-[#d9d5c3] px-2.5 py-1 text-[12px] font-medium text-[#5c584f]"
                          >
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="pt-1">
                    <button type="button" onClick={erase} className="text-[12px] font-medium text-[#5c584f] underline underline-offset-2 hover:text-[#a15b48]">
                      Erase this candidate&apos;s data
                    </button>
                  </div>

                  <div className="pt-2">
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                      Resume
                    </p>
                    {candidate.resumeUrl ? (
                      <a
                        href={candidate.resumeUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-2 rounded-xl border border-[#d3d8ae] bg-[#f7f9ee] px-4 py-2.5 text-[13px] font-semibold text-[#5a662f] transition-colors hover:bg-[#eef2db]"
                      >
                        <FileText className="size-4" />
                        Open resume
                      </a>
                    ) : (
                      <div className="flex items-center gap-2 rounded-xl border border-dashed border-[#d9d5c3] bg-[#faf8ef] p-3 text-[12.5px] text-[#5c584f]">
                        <AlertCircle className="size-4 shrink-0 text-[#a15b48]" />
                        <span>Awaiting candidate resume submission. Automated AI screening will trigger once uploaded.</span>
                      </div>
                    )}
                  </div>
                </>
              )}


              {tab === "assessment" && (
                <>
                  {candidate.scores.assessment > 0 || candidate.assessmentSections.length > 0 ? (
                    <>
                      <div>
                        <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                          Section scores
                        </p>
                        <div className="flex flex-col gap-3.5">
                          {candidate.assessmentSections.map((s) => (
                            <ScoreRow key={s.label} label={s.label} value={s.score} />
                          ))}
                        </div>
                      </div>
                      {(candidate.proctoringFlags?.length ?? 0) > 0 && (
                        <div>
                          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">
                            Integrity events ({candidate.proctoringFlags!.length})
                          </p>
                          <ul className="flex max-h-44 flex-col gap-1.5 overflow-y-auto">
                            {candidate.proctoringFlags!.map((f, i) => (
                              <li key={`${f.timestamp}-${i}`} className="flex items-start gap-2 rounded-lg border border-[#eeece1] bg-[#faf8ef] px-3 py-2 text-[12.5px] text-[#55524a]">
                                <CircleAlert className={cn("mt-0.5 size-4 shrink-0", f.strike ? "text-[#c54e49]" : "text-[#c98a4b]")} />
                                <span>
                                  <span className="font-semibold capitalize text-[#1d1b15]">{f.type.replace(/_/g, " ")}</span> - {f.detail}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {candidate.stage !== "rejected" && (
                        <LinkPanel
                          kind="assessment"
                          issued={issued}
                          busy={linkBusy}
                          copied={copied}
                          onIssue={() => issueLink("assessment", true)}
                          onCopy={copyIssued}
                          retake
                        />
                      )}
                    </>
                  ) : (
                    <EmptyTab
                      icon={Code2}
                      title="Assessment not completed yet"
                      body="The candidate takes the timed assessment from their own account. Scores and integrity events appear here the moment it is submitted."
                      action={
                        candidate.stage === "rejected" ? (
                          <div className="rounded-2xl border border-[#f5c7c5] bg-[#fbeeed] px-5 py-3.5 text-center">
                            <p className="text-[13px] font-semibold text-[#932724]">Candidate rejected</p>
                            <p className="mt-0.5 text-[12px] text-[#a15b48]">Links are closed for rejected candidates.</p>
                          </div>
                        ) : (
                          <LinkPanel
                            kind="assessment"
                            issued={issued}
                            busy={linkBusy}
                            copied={copied}
                            onIssue={() => issueLink("assessment")}
                            onCopy={copyIssued}
                          />
                        )
                      }
                    />
                  )}
                </>
              )}

              {tab === "interview" &&
                (candidate.interview?.completed || candidate.interview?.scorecard ? (
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      {candidate.interview.minutes ? (
                        <span className="rounded-full bg-[#f4f2ea] px-3 py-1 text-[12.5px] font-medium text-[#55524a]">
                          {candidate.interview.minutes} min
                        </span>
                      ) : null}
                      <span
                        className={cn(
                          "rounded-full px-3 py-1 text-[12.5px] font-semibold",
                          candidate.interview.verdict === "No hire"
                            ? "bg-[#f2e2da] text-[#a15b48]"
                            : "bg-[#dde0b8] text-[#454e1e]"
                        )}
                      >
                        {candidate.interview.verdict}
                      </span>
                      <span className="rounded-full bg-[#f4f2ea] px-3 py-1 text-[12.5px] font-medium text-[#55524a]">
                        Score {candidate.scores.interview}
                      </span>
                    </div>
                    {candidate.interview.scorecard?.rationale && (
                      <p className="text-[13.5px] leading-relaxed text-[#55524a]">{candidate.interview.scorecard.rationale}</p>
                    )}
                    {(candidate.interview.strengths?.length ?? 0) > 0 && (
                      <div>
                        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">Strengths</p>
                        <ul className="flex flex-col gap-1.5">
                          {candidate.interview.strengths!.map((s) => (
                            <li key={s} className="flex items-start gap-2 text-[13.5px] text-[#55524a]">
                              <Check className="mt-0.5 size-4 shrink-0 text-[#4d5726]" />
                              {s}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {(candidate.interview.improvements?.length ?? 0) > 0 && (
                      <div>
                        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#5c584f]">Areas to probe</p>
                        <ul className="flex flex-col gap-1.5">
                          {candidate.interview.improvements!.map((s) => (
                            <li key={s} className="flex items-start gap-2 text-[13.5px] text-[#55524a]">
                              <CircleAlert className="mt-0.5 size-4 shrink-0 text-[#c98a4b]" />
                              {s}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {candidate.interview.quote && (
                      <div className="relative rounded-xl border-l-[3px] border-[#6f7c3d] bg-[#f4f2ea] p-4 pl-5">
                        <Quote className="absolute -left-0 -top-0 size-4 text-[#4d5726]" />
                        <p className="text-[14px] italic leading-relaxed text-[#1d1b15]">{candidate.interview.quote}</p>
                        <p className="mt-2 text-[12px] text-[#5c584f]">From the candidate&apos;s answers</p>
                      </div>
                    )}
                    {candidate.stage !== "rejected" && (
                      <LinkPanel
                        kind="interview"
                        issued={issued}
                        busy={linkBusy}
                        copied={copied}
                        onIssue={() => issueLink("interview", true)}
                        onCopy={copyIssued}
                        retake
                      />
                    )}
                  </>
                ) : (
                  <EmptyTab
                    icon={CalendarClock}
                    title="Interview not scheduled yet"
                    body="Create a link for the candidate. They answer by voice or text, and the scorecard with strengths, areas to probe and a verdict appears here when they finish."
                    action={
                      candidate.stage === "rejected" ? (
                        <div className="rounded-2xl border border-[#f5c7c5] bg-[#fbeeed] px-5 py-3.5 text-center">
                          <p className="text-[13px] font-semibold text-[#932724]">Candidate rejected</p>
                          <p className="mt-0.5 text-[12px] text-[#a15b48]">Links are closed for rejected candidates.</p>
                        </div>
                      ) : (
                        <div className="flex w-full max-w-[360px] flex-col gap-2">
                          <LinkPanel
                            kind="interview"
                            issued={issued}
                            busy={linkBusy}
                            copied={copied}
                            onIssue={() => issueLink("interview")}
                            onCopy={copyIssued}
                          />
                          {candidate.stage !== "interview" && candidate.stage !== "offer" && candidate.stage !== "hired" && (
                            <button
                              type="button"
                              onClick={() => advanceStage(candidate.id)}
                              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-full border border-[#e5e2d2] text-[12.5px] font-medium text-[#55524a] transition-colors hover:bg-[#eeece1]"
                            >
                              Move to the interview stage
                            </button>
                          )}
                        </div>
                      )
                    }
                  />
                ))}

              {tab === "task" &&
                (candidate.task ? (
                  <>
                    <div className="rounded-xl border border-[#e5e2d2] p-4">
                      <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-[#5c584f]">
                        Coding task
                      </p>
                      <p className="mt-1 font-serif-display text-[17px] text-[#1d1b15]">
                        {candidate.task.title}
                      </p>
                      <div className="mt-4 grid grid-cols-3 gap-3 text-center">
                        <div className="rounded-lg bg-[#f4f2ea] p-3">
                          <p className="font-serif-display text-[22px] tabular-nums text-[#1d1b15]">
                            {candidate.task.passed}/{candidate.task.total}
                          </p>
                          <p className="text-[11px] text-[#5c584f]">Tests passed</p>
                        </div>
                        <div className="rounded-lg bg-[#f4f2ea] p-3">
                          <p className="font-serif-display text-[22px] tabular-nums text-[#1d1b15]">
                            {candidate.task.quality}
                          </p>
                          <p className="text-[11px] text-[#5c584f]">Code quality</p>
                        </div>
                        <div className="rounded-lg bg-[#f4f2ea] p-3">
                          <p className="font-serif-display text-[22px] tabular-nums text-[#1d1b15]">
                            {candidate.task.minutes}m
                          </p>
                          <p className="text-[11px] text-[#5c584f]">Time spent</p>
                        </div>
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#1c1a14] p-4">
                      <p className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.1em] text-[#5c584f]">
                        <Code2 className="size-3.5" /> Result
                      </p>
                      <p className="mt-2 text-[13.5px] leading-relaxed text-[#e5e2d2]">
                        {candidate.task.note}
                      </p>
                    </div>

                    {candidate.task.sourceCode && (
                      <div className="overflow-hidden rounded-xl border border-[#e5e2d2] bg-[#1c1a14] text-[#f4f2ea]">
                        <div className="flex items-center justify-between border-b border-white/10 bg-black/30 px-4 py-2.5">
                          <span className="flex items-center gap-2 font-mono text-[12px] text-[#c9b96a]">
                            <Code2 className="size-3.5" />
                            Submitted Solution ({candidate.task.language || "python"})
                          </span>
                          <span className="font-mono text-[11px] text-[#5c584f]">
                            {candidate.task.sourceCode.split("\n").length} lines
                          </span>
                        </div>
                        <div className="max-h-[260px] overflow-auto p-4 font-mono text-[12.5px] leading-relaxed text-[#d9d5c3]">
                          <pre>{candidate.task.sourceCode}</pre>
                        </div>
                      </div>
                    )}
                  </>
                ) : (
                  <EmptyTab
                    icon={Code2}
                    title="No coding task yet"
                    body="Coding results appear here after the candidate submits an assessment that includes a coding problem."
                  />
                ))}
            </motion.div>
          </AnimatePresence>
        </div>

        {/* Footer */}
        <div className="flex shrink-0 items-center gap-2.5 border-t border-[#e5e2d2] p-4">
          {candidate.stage === "hired" ? (
            <p className="flex w-full items-center justify-center gap-2 rounded-full bg-[#dde0b8] py-3 text-[13.5px] font-semibold text-[#454e1e]">
              <Check className="size-4" /> Hired
            </p>
          ) : candidate.stage === "rejected" ? (
            <p className="flex w-full items-center justify-center gap-2 rounded-full bg-[#f2e2da] py-3 text-[13.5px] font-semibold text-[#a15b48]">
              <X className="size-4" /> Rejected
            </p>
          ) : (
            <>
              <button
                type="button"
                onClick={() => {
                  rejectCandidate(candidate.id);
                }}
                className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-full border border-[#e0c9bf] text-[13.5px] font-medium text-[#a15b48] transition-colors hover:bg-[#f9ece6]"
              >
                <X className="size-4" /> Reject
              </button>
              <motion.button
                type="button"
                whileHover={{ scale: 1.02 }}
                whileTap={{ scale: 0.98 }}
                transition={{ type: "spring", stiffness: 380, damping: 22 }}
                onClick={() => advanceStage(candidate.id)}
                className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-full bg-[#58632e] text-[13.5px] font-medium text-white transition-colors hover:bg-[#5a662f]"
              >
                {nextStage ? (
                  <>
                    Advance to {STAGE_META[nextStage].label}
                    <ArrowRightCircle className="size-4" />
                  </>
                ) : (
                  "Advance"
                )}
              </motion.button>
            </>
          )}
        </div>
      </motion.aside>
    </>
  );
}

/* ------------------------------------------------------------------ */
/* Candidates view                                                      */
/* ------------------------------------------------------------------ */

export function Candidates() {
  const { candidates, searchQuery, setSearchQuery, advanceStage, setNewCandidateOpen, toast, loading } = useDashboard();
  const [stageFilter, setStageFilter] = useState<Stage | "all">("all");
  const [sort, setSort] = useState<SortKey>("recent");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    let list = candidates;
    if (stageFilter !== "all") list = list.filter((c) => c.stage === stageFilter);
    const q = searchQuery.trim().toLowerCase();
    if (q) {
      list = list.filter(
        (c) =>
          c.name.toLowerCase().includes(q) ||
          c.role.toLowerCase().includes(q) ||
          c.email.toLowerCase().includes(q)
      );
    }
    const sorted = [...list];
    if (sort === "match") sorted.sort((a, b) => b.match - a.match);
    else if (sort === "composite") sorted.sort((a, b) => (b.composite ?? -1) - (a.composite ?? -1) || b.match - a.match);
    else if (sort === "name") sorted.sort((a, b) => a.name.localeCompare(b.name));
    else sorted.sort((a, b) => a.appliedDays - b.appliedDays);
    return sorted;
  }, [candidates, stageFilter, searchQuery, sort]);

  const counts = useMemo(() => {
    const m = new Map<Stage | "all", number>([["all", candidates.length]]);
    for (const c of candidates) m.set(c.stage, (m.get(c.stage) ?? 0) + 1);
    return m;
  }, [candidates]);

  const selected = candidates.find((c) => c.id === selectedId) ?? null;
  const [selectedSlugs, setSelectedSlugs] = useState<Set<string>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);

  const toggleSelectAll = () => {
    if (selectedSlugs.size === filtered.length && filtered.length > 0) {
      setSelectedSlugs(new Set());
    } else {
      setSelectedSlugs(new Set(filtered.map((c) => c.id)));
    }
  };

  const toggleSelect = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setSelectedSlugs((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleBulkStage = async (action: "advance" | "reject" | "restore") => {
    if (selectedSlugs.size === 0) return;
    setBulkBusy(true);
    try {
      const res = await apiFetch("/api/v1/candidates/batch-stage", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slugs: Array.from(selectedSlugs), action }),
      });
      if (res.ok) {
        const data = await res.json();
        toast(`Bulk ${action} complete: updated ${data.updated} candidate(s)`, { tone: "success" });
        setSelectedSlugs(new Set());
      }
    } catch {
      toast("Bulk action failed. Please try again.", { tone: "error" });
    } finally {
      setBulkBusy(false);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: EASE }}
      className="flex flex-col gap-4"
    >
      {/* Controls */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-[220px] flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#5c584f]" />
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            type="search"
            placeholder="Search name, role or email…"
            aria-label="Search candidates"
            className="h-11 w-full rounded-xl border border-[#e5e2d2] bg-[#fffdf7] pl-10 pr-4 text-[14px] text-[#1d1b15] placeholder:text-[#5c584f] transition-colors focus:border-[#6f7c3d] focus:outline-none focus:ring-2 focus:ring-[#dde0b8]"
          />
        </div>
        <div className="relative">
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortKey)}
            aria-label="Sort candidates"
            className="h-11 appearance-none rounded-xl border border-[#e5e2d2] bg-[#fffdf7] pl-4 pr-9 text-[13.5px] font-medium text-[#55524a] transition-colors focus:border-[#6f7c3d] focus:outline-none"
          >
            <option value="recent">Most recent</option>
            <option value="match">Match score</option>
            <option value="composite">Overall score</option>
            <option value="name">Name A–Z</option>
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-[#5c584f]" />
        </div>
        <a
          href={apiUrl("/api/v1/analytics/export.csv")}
          className="inline-flex h-11 items-center gap-1.5 rounded-xl border border-[#e5e2d2] bg-[#fffdf7] px-4 text-[13px] font-medium text-[#55524a] transition-colors hover:bg-[#faf8ef]"
        >
          <FileText className="size-4" />
          <span>Export CSV</span>
        </a>
        <button
          type="button"
          onClick={() => setNewCandidateOpen(true)}
          className="inline-flex h-11 items-center gap-1.5 rounded-xl bg-[#58632e] px-4 text-[13px] font-medium text-white shadow-sm transition-colors hover:bg-[#5a662f]"
        >
          <Plus className="size-4" />
          <span>Add candidate</span>
        </button>
        <p className="ml-auto text-[13px] text-[#5c584f]">
          Showing <span className="font-semibold text-[#1d1b15]">{filtered.length}</span> of{" "}
          {candidates.length}
        </p>
      </div>

      {/* Stage filter chips */}
      <div className="nota-scroll -mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
        {FILTERS.map((f) => {
          const active = stageFilter === f;
          const label = f === "all" ? "All" : STAGE_META[f].label;
          return (
            <button
              key={f}
              type="button"
              onClick={() => setStageFilter(f)}
              className={cn(
                "inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-[13px] font-medium transition-all",
                active
                  ? "border-[#1d1b15] bg-[#1d1b15] text-[#f4f2ea]"
                  : "border-[#e5e2d2] bg-[#fffdf7] text-[#55524a] hover:border-[#d9d5c3] hover:bg-[#faf8ef]"
              )}
            >
              {label}
              <span
                className={cn(
                  "rounded-full px-1.5 text-[11px] font-semibold tabular-nums",
                  active ? "bg-white/15 text-[#f4f2ea]" : "bg-[#eeece1] text-[#5c584f]"
                )}
              >
                {counts.get(f) ?? 0}
              </span>
            </button>
          );
        })}
      </div>

      {/* Bulk action bar */}
      {selectedSlugs.size > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-[#1d1b15] px-5 py-3 text-[#f4f2ea] shadow-lg animate-in fade-in slide-in-from-top-2">
          <span className="text-[13px] font-medium">
            <span className="font-bold text-[#c9b96a]">{selectedSlugs.size}</span> candidate(s) selected
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => handleBulkStage("advance")}
              className="rounded-full bg-[#58632e] px-3.5 py-1 text-[12px] font-semibold text-white shadow-sm transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              Advance Next Stage
            </button>
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => handleBulkStage("reject")}
              className="rounded-full bg-[#a15b48] px-3.5 py-1 text-[12px] font-semibold text-white shadow-sm transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              Reject Selected
            </button>
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => setSelectedSlugs(new Set())}
              className="rounded-full border border-white/20 px-3 py-1 text-[12px] text-white/80 transition-colors hover:text-white"
            >
              Clear Selection
            </button>
          </div>
        </div>
      )}

      {/* Table */}
      <div className="overflow-hidden rounded-2xl border border-[#e5e2d2] bg-[#fffdf7]">
        <div className="nota-scroll overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-[13.5px]">
            <thead>
              <tr className="border-b border-[#e5e2d2] bg-[#faf8ef] text-[11px] uppercase tracking-[0.08em] text-[#5c584f]">
                <th className="w-10 px-4 py-3">
                  <input
                    type="checkbox"
                    checked={selectedSlugs.size > 0 && selectedSlugs.size === filtered.length}
                    onChange={toggleSelectAll}
                    aria-label="Select all candidates"
                    className="size-4 rounded border-[#d9d5c3] text-[#4d5726] focus:ring-[#6f7c3d]"
                  />
                </th>
                <th className="px-5 py-3 font-semibold">Candidate</th>
                <th className="px-3 py-3 font-semibold">Role</th>
                <th className="px-3 py-3 font-semibold">Stage</th>
                <th className="px-3 py-3 font-semibold">Match</th>
                <th className="px-3 py-3 font-semibold">Assessment</th>
                <th className="px-3 py-3 font-semibold">Applied</th>
                <th className="px-5 py-3 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <>
                  {[0, 1, 2, 3, 4].map((i) => (
                    <tr key={`sk-${i}`} className="border-b border-[#eeece1] last:border-0">
                      <td colSpan={8} className="px-5 py-3.5">
                        <div className="h-9 animate-pulse rounded-lg bg-[#eeece1]" />
                      </td>
                    </tr>
                  ))}
                </>
              )}
              <AnimatePresence initial={false}>
                {filtered.map((c) => {
                  const done = c.stage === "hired" || c.stage === "rejected";
                  return (
                    <motion.tr
                      key={c.id}
                      layout
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ duration: 0.25 }}
                      onClick={() => setSelectedId(c.id)}
                      className="cursor-pointer border-b border-[#eeece1] transition-colors last:border-0 hover:bg-[#faf8ef]"
                    >
                      <td className="w-10 px-4 py-3" onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={selectedSlugs.has(c.id)}
                          onChange={(e) => toggleSelect(c.id, e as unknown as React.MouseEvent)}
                          aria-label={`Select ${c.name}`}
                          className="size-4 rounded border-[#d9d5c3] text-[#4d5726] focus:ring-[#6f7c3d]"
                        />
                      </td>
                      <td className="px-5 py-3">
                        <span className="flex items-center gap-3">
                          {c.profilePhotoUrl ? (
                            <img
                              src={c.profilePhotoUrl}
                              alt={c.name}
                              className="size-9 shrink-0 rounded-full object-cover border border-[#d9d5c3]"
                            />
                          ) : (
                            <span
                              className={cn(
                                "grid size-9 shrink-0 place-items-center rounded-full text-[11.5px] font-bold",
                                c.avatarClass
                              )}
                            >
                              {c.initials}
                            </span>
                          )}

                          <span>
                            <span className="flex items-center gap-1.5 font-semibold text-[#1d1b15]">
                              {c.name}
                              {c.shortlisted && (
                                <Star className="size-3 fill-[#c9b96a] text-[#c9b96a]" aria-label="Shortlisted" />
                              )}
                            </span>
                            <span className="block text-[12px] text-[#5c584f]">{c.email}</span>
                          </span>
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <span className="block text-[#55524a]">{c.role}</span>
                        <span className="block text-[12px] text-[#5c584f]">{c.source}</span>
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={cn(
                            "inline-flex rounded-full px-2.5 py-1 text-[11.5px] font-semibold",
                            STAGE_META[c.stage].chip
                          )}
                        >
                          {STAGE_META[c.stage].label}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <ScoreRing value={c.match} size={40} stroke={3.5} />
                      </td>
                      <td className="px-3 py-3 tabular-nums text-[#55524a]">
                        {c.scores.assessment ? (
                          <span className="inline-flex items-center gap-2">
                            <span className="h-1.5 w-14 overflow-hidden rounded-full bg-[#e5e2d2]">
                              <motion.span
                                initial={{ scaleX: 0 }}
                                animate={{ scaleX: 1 }}
                                transition={{ duration: 0.8, ease: EASE }}
                                style={{ width: `${c.scores.assessment}%` }}
                                className={cn(
                                  "block h-full origin-left rounded-full",
                                  c.scores.assessment >= 85
                                    ? "bg-[#58632e]"
                                    : c.scores.assessment >= 70
                                      ? "bg-[#8a9455]"
                                      : "bg-[#a15b48]"
                                )}
                              />
                            </span>
                            {c.scores.assessment}
                          </span>
                        ) : (
                          <span className="text-[#5c584f]">—</span>
                        )}
                      </td>
                      <td className="px-3 py-3 text-[12.5px] text-[#5c584f]">{c.appliedAt}</td>
                      <td className="px-5 py-3">
                        <span className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedId(c.id);
                            }}
                            aria-label={`View ${c.name}`}
                            title="View details"
                            className="grid size-8 place-items-center rounded-lg text-[#5c584f] transition-colors hover:bg-[#eeece1] hover:text-[#1d1b15]"
                          >
                            <Eye className="size-4" />
                          </button>
                          {done ? (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                toast(
                                  c.stage === "hired"
                                    ? `${c.name} is already hired — congratulations!`
                                    : `${c.name} was rejected. Undo from the notification toast.`,
                                  { tone: "info" }
                                );
                              }}
                              aria-label="Finished"
                              title="Pipeline finished"
                              className="grid size-8 cursor-default place-items-center rounded-lg text-[#c2bda9]"
                            >
                              <RotateCcw className="size-4" />
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                advanceStage(c.id);
                              }}
                              aria-label={`Advance ${c.name}`}
                              title="Advance stage"
                              className="grid size-8 place-items-center rounded-lg text-[#5c584f] transition-colors hover:bg-[#dde0b8] hover:text-[#454e1e]"
                            >
                              <ArrowRightCircle className="size-4" />
                            </button>
                          )}
                        </span>
                      </td>
                    </motion.tr>
                  );
                })}
              </AnimatePresence>
            </tbody>
          </table>
          {!loading && filtered.length === 0 && (
            <div className="flex flex-col items-center gap-3 py-14 text-center">
              <span className="grid size-12 place-items-center rounded-2xl bg-[#eeece1] text-[#5c584f]">
                {candidates.length === 0 ? <Users className="size-5 text-[#4d5726]" /> : <Search className="size-5" />}
              </span>
              <div>
                <p className="font-serif-display text-[17px] text-[#1d1b15]">
                  {candidates.length === 0 ? "No candidates in pipeline" : "No candidates found"}
                </p>
                <p className="mt-1 text-[13px] text-[#5c584f]">
                  {candidates.length === 0
                    ? "Add a candidate or upload a resume to start screening."
                    : "Try a different search or clear the stage filter."}
                </p>
              </div>
              {candidates.length === 0 ? (
                <button
                  type="button"
                  onClick={() => setNewCandidateOpen(true)}
                  className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[#58632e] px-4 text-[13px] font-medium text-white shadow-xs transition-colors hover:bg-[#5a662f]"
                >
                  <Plus className="size-3.5" />
                  <span>Add First Candidate</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    setStageFilter("all");
                    setSearchQuery("");
                  }}
                  className="h-9 rounded-full border border-[#d9d5c3] bg-[#fffdf7] px-4 text-[13px] font-medium text-[#55524a] transition-colors hover:bg-[#faf8ef]"
                >
                  Clear filters
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Drawer */}
      <AnimatePresence>
        {selected && <Drawer candidate={selected} onClose={() => setSelectedId(null)} />}
      </AnimatePresence>
    </motion.div>
  );
}
