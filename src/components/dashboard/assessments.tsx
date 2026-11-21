"use client";

/* ------------------------------------------------------------------ */
/* Assessments                                                         */
/* Every attempt a recruiter has issued, its live status, the grading  */
/* and the integrity record. Rules are set here and snapshotted onto   */
/* each link when it is issued. Updates arrive as they happen.         */
/* ------------------------------------------------------------------ */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Code2,
  Copy,
  Eye,
  FileCode,
  Library,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { apiFetch, apiProblem, apiUrl } from "@/lib/api-client";
import { useLive } from "@/lib/live";
import { useDashboard } from "./context";

type Status = "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" | "INVALIDATED" | "EXPIRED";

interface Violation {
  id: string;
  type: string;
  detail: string;
  evidence_url?: string | null;
  strike?: boolean;
  timestamp: string;
}

interface AssessmentRecord {
  assessment_id: string;
  candidate_id: string;
  candidate_name: string;
  candidate_stage?: string;
  role: string;
  challenge_title: string;
  status: Status;
  outcome?: "PASSED" | "FAILED" | null;
  language?: string;
  total_score?: number | null;
  raw_score?: number | null;
  section_scores?: Record<string, number> | null;
  strikes?: number;
  config?: { format: string; question_count: number; time_limit_minutes: number; pass_threshold: number; max_violations: number; tab_switch_auto_submit: boolean };
  proctoring_violations?: Violation[];
  proctoring_risk?: { risk_score: number; risk_level: "LOW" | "MEDIUM" | "HIGH"; total_violations: number };
  created_at?: string;
  started_at?: string | null;
  submitted_at?: string | null;
  submit_reason?: string | null;
  invalidation_reason?: string | null;
  seconds_left?: number | null;
  // detail only
  submitted_code?: string;
  grading?: { mcq?: Array<{ qid: string; answered: boolean; correct: boolean }>; theory?: Array<{ qid: string; answered: boolean; score: number; confidence: string; rationale: string }> };
  questions?: { mcq?: Array<{ qid: string; prompt: string }>; theory?: Array<{ qid: string; prompt: string; title?: string }> };
  answers_state?: { theory?: Record<string, string> };
  test_results?: { passed_count: number; total_test_cases: number; results: Array<{ test_case_id: number; passed: boolean; hidden?: boolean }> };
  timings?: Record<string, number>;
  answer_history?: Array<{ qid: string }>;
}

interface Config {
  format: "HYBRID" | "MCQ" | "THEORY" | "CODING";
  question_count: number;
  difficulty: string;
  domain: string;
  ai_prompt?: string;
  ai_model?: string;
  challenge_id: string | null;
  time_limit_minutes: number | null;
  pass_threshold: number;
  tab_switch_auto_submit: boolean;
  max_violations: number;
}

interface ConfigMeta {
  effective_time_limit_minutes: number;
  question_bank: { mcq: number; theory: number };
  challenges: Array<{ id: string; title: string; difficulty: string }>;
}

const STATUS_LABEL: Record<Status, string> = {
  SCHEDULED: "Not started",
  IN_PROGRESS: "In progress",
  COMPLETED: "Submitted",
  INVALIDATED: "Ended by proctoring",
  EXPIRED: "Link expired",
};

const STATUS_CHIP: Record<Status, string> = {
  SCHEDULED: "bg-[#eaf4fd] text-[#1e5888]",
  IN_PROGRESS: "bg-[#fef8e7] text-[#916a12]",
  COMPLETED: "bg-[#eef3db] text-[#4d5724]",
  INVALIDATED: "bg-[#fbeeed] text-[#932724]",
  EXPIRED: "bg-[#eeece1] text-[#716d63]",
};

const FILTERS: Array<"ALL" | Status> = ["ALL", "SCHEDULED", "IN_PROGRESS", "COMPLETED", "INVALIDATED", "EXPIRED"];

export function Assessments() {
  const { toast } = useDashboard();
  const [items, setItems] = useState<AssessmentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<"ALL" | Status>("ALL");
  const [report, setReport] = useState<AssessmentRecord | null>(null);
  const [reportBusy, setReportBusy] = useState<string | null>(null);
  const [configOpen, setConfigOpen] = useState(false);
  const [bankOpen, setBankOpen] = useState(false);
  const [config, setConfig] = useState<Config | null>(null);
  const [meta, setMeta] = useState<ConfigMeta | null>(null);
  const reloadTimer = useRef<number | null>(null);

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const [listRes, cfgRes] = await Promise.all([apiFetch("/api/v1/assessments"), apiFetch("/api/v1/assessments/config")]);
      if (listRes.ok) setItems((await listRes.json()).assessments ?? []);
      if (cfgRes.ok) {
        const data = await cfgRes.json();
        setConfig(data.config);
        setMeta({ effective_time_limit_minutes: data.effective_time_limit_minutes, question_bank: data.question_bank, challenges: data.challenges });
      }
    } catch {
      /* the next push or a manual refresh retries */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);

  useLive((type) => {
    if (!type.startsWith("assessment:") && !type.startsWith("candidate:") && type !== "proctor:alert") return;
    if (reloadTimer.current) window.clearTimeout(reloadTimer.current);
    reloadTimer.current = window.setTimeout(() => void load(true), 30);
  });

  const openReport = async (id: string) => {
    setReportBusy(id);
    try {
      const res = await apiFetch(`/api/v1/assessments/${id}/report`);
      if (res.ok) setReport((await res.json()).assessment);
      else toast((await apiProblem(res, "The report could not be opened.")).message, { tone: "error" });
    } finally {
      setReportBusy(null);
    }
  };

  const retake = async (id: string) => {
    const res = await apiFetch(`/api/v1/assessments/${id}/retake`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      try {
        await navigator.clipboard.writeText(`${window.location.origin}${data.path}`);
      } catch {
        /* the link is in the list */
      }
      toast("A new attempt was authorised. Its link was copied.");
      setReport(null);
      void load(true);
    } else toast((await apiProblem(res, "The retake could not be authorised.")).message, { tone: "error" });
  };

  const copyLink = async (id: string) => {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}/assessment/${id}`);
      toast("Link copied. It opens only for the candidate's own account.", { tone: "info" });
    } catch {
      toast(`${window.location.origin}/assessment/${id}`, { tone: "info" });
    }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter(
      (a) =>
        (filter === "ALL" || a.status === filter) &&
        (!q || a.candidate_name?.toLowerCase().includes(q) || a.challenge_title?.toLowerCase().includes(q) || a.assessment_id.toLowerCase().includes(q))
    );
  }, [items, search, filter]);

  const submitted = items.filter((a) => a.status === "COMPLETED");
  const passed = submitted.filter((a) => a.outcome === "PASSED").length;
  const active = items.filter((a) => a.status === "IN_PROGRESS").length;
  const flagged = items.filter((a) => a.status === "INVALIDATED" || a.proctoring_risk?.risk_level === "HIGH").length;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5e2d2] pb-6">
        <div>
          <span className="inline-flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.14em] text-[#6f7c3d]">
            <Code2 className="size-4" aria-hidden /> Assessments
          </span>
          <h2 className="mt-2 font-serif-display text-[28px] leading-tight text-[#1d1b15] sm:text-[32px]">Timed assessments</h2>
          <p className="mt-1 text-[14px] text-[#716d63]">
            Questions, written answers and coding with an integrity record. Each link opens only for the candidate it was issued to.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button type="button" onClick={() => setConfigOpen(true)} className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-4 py-2 text-[13px] font-semibold text-white shadow-sm hover:bg-[#5a662f]">
            <Settings2 className="size-4" aria-hidden /> Rules
          </button>
          <button type="button" onClick={() => setBankOpen(true)} className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-4 py-2 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]">
            <Library className="size-4" aria-hidden /> Question bank
          </button>
          <button type="button" onClick={() => load()} className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-4 py-2 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]">
            <RefreshCw className={cn("size-3.5", loading && "animate-spin")} aria-hidden /> Refresh
          </button>
        </div>
      </div>

      {config && meta && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#d6e0aa] bg-[#eef3db]/60 p-4 text-[13px] text-[#4d5724]">
          <p>
            <span className="font-semibold">Rules for new links: </span>
            {config.format === "HYBRID" ? "questions and coding" : config.format.toLowerCase()}
            {config.format !== "CODING" && ` - ${config.question_count} questions`} - {meta.effective_time_limit_minutes} minutes - pass mark {config.pass_threshold}% -{" "}
            {config.tab_switch_auto_submit ? "leaving the tab ends the attempt" : `${config.max_violations} violations tolerated`}
          </p>
          <button type="button" onClick={() => setConfigOpen(true)} className="text-[12px] font-bold underline hover:text-[#38401a]">
            Change
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Issued" value={items.length} note="All attempts" icon={FileCode} />
        <Kpi label="Passed" value={passed} note={`of ${submitted.length} submitted`} icon={CheckCircle2} tone="olive" />
        <Kpi label="In progress" value={active} note="Taking it now" icon={Clock} tone="amber" />
        <Kpi label="Needs review" value={flagged} note="Ended or high risk" icon={AlertTriangle} tone="red" />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-3 shadow-sm">
        <label className="flex flex-1 items-center gap-2 sm:max-w-xs">
          <Search className="size-4 text-[#8a8578]" aria-hidden />
          <span className="sr-only">Search assessments</span>
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search candidate, problem or ID" className="w-full bg-transparent text-[13.5px] placeholder:text-[#8a8578] focus:outline-none" />
        </label>
        <div className="flex items-center gap-1 overflow-x-auto" role="tablist" aria-label="Filter by status">
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              role="tab"
              aria-selected={filter === f}
              onClick={() => setFilter(f)}
              className={cn("whitespace-nowrap rounded-lg px-3 py-1.5 text-[12.5px] font-medium", filter === f ? "bg-[#2c2a20] text-[#dde0b8]" : "text-[#716d63] hover:bg-[#faf8ef]")}
            >
              {f === "ALL" ? "All" : STATUS_LABEL[f]}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] shadow-sm">
        {filtered.length === 0 ? (
          <div className="grid place-items-center py-16 text-center">
            <Code2 className="size-8 text-[#8a8578]" aria-hidden />
            <h3 className="mt-4 font-serif-display text-[18px]">{items.length === 0 ? "No assessments issued yet" : "No attempts match this filter"}</h3>
            <p className="mt-1 max-w-sm text-[13px] text-[#8a8578]">
              {items.length === 0 ? "Open a candidate and choose Create assessment link on the Assessment tab." : "Try another status or clear the search."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b border-[#e5e2d2] bg-[#faf8ef] text-[11.5px] font-semibold uppercase tracking-wider text-[#716d63]">
                <tr>
                  <th className="py-3.5 pl-6 pr-4">Candidate</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-4 py-3.5">Score</th>
                  <th className="px-4 py-3.5">Integrity</th>
                  <th className="px-4 py-3.5">Issued</th>
                  <th className="py-3.5 pl-4 pr-6 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#eeece1]">
                {filtered.map((a) => {
                  const risk = a.proctoring_risk?.risk_level ?? "LOW";
                  const open = a.status === "SCHEDULED" || a.status === "IN_PROGRESS";
                  return (
                    <tr key={a.assessment_id} className="hover:bg-[#faf8ef]/70">
                      <td className="py-4 pl-6 pr-4">
                        <div className="font-semibold">{a.candidate_name}</div>
                        <div className="text-[12px] text-[#716d63]">{a.challenge_title}</div>
                      </td>
                      <td className="px-4 py-4">
                        <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-[11.5px] font-semibold", STATUS_CHIP[a.status])}>{STATUS_LABEL[a.status]}</span>
                        {a.status === "COMPLETED" && a.outcome && (
                          <span className={cn("ml-1.5 text-[11.5px] font-semibold", a.outcome === "PASSED" ? "text-[#4d5724]" : "text-[#932724]")}>{a.outcome === "PASSED" ? "Passed" : "Below pass mark"}</span>
                        )}
                      </td>
                      <td className="px-4 py-4">
                        {a.total_score != null ? (
                          <div className="flex items-center gap-2">
                            <span className="font-semibold tabular-nums">{a.total_score}%</span>
                            <div className="h-1.5 w-14 overflow-hidden rounded-full bg-[#eeece1]">
                              <div className={cn("h-full rounded-full", a.total_score >= 80 ? "bg-[#6f7c3d]" : a.total_score >= 50 ? "bg-[#d9a45b]" : "bg-[#c54e49]")} style={{ width: `${a.total_score}%` }} />
                            </div>
                          </div>
                        ) : (
                          <span className="text-[#8a8578]">-</span>
                        )}
                      </td>
                      <td className="px-4 py-4">
                        <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold", risk === "HIGH" ? "bg-[#fbeeed] text-[#932724]" : risk === "MEDIUM" ? "bg-[#fef8e7] text-[#916a12]" : "bg-[#eef3db] text-[#4d5724]")}>
                          {risk === "HIGH" ? <ShieldAlert className="size-3" aria-hidden /> : <ShieldCheck className="size-3" aria-hidden />}
                          {a.strikes ?? 0} of {a.config?.max_violations ?? "-"} violations
                        </span>
                      </td>
                      <td className="px-4 py-4 text-[12px] text-[#716d63]">
                        {a.created_at ? new Date(a.created_at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : ""}
                      </td>
                      <td className="py-4 pl-4 pr-6">
                        <div className="flex items-center justify-end gap-2">
                          {open && a.candidate_stage !== "rejected" && (
                            <button type="button" onClick={() => copyLink(a.assessment_id)} className="inline-flex items-center gap-1 rounded-lg border border-[#e5e2d2] bg-[#fffdf7] px-2.5 py-1 text-[12px] font-medium text-[#55524a] hover:bg-[#faf8ef]">
                              <Copy className="size-3" aria-hidden /> Copy link
                            </button>
                          )}
                          <button type="button" disabled={reportBusy === a.assessment_id} onClick={() => openReport(a.assessment_id)} className="inline-flex items-center gap-1 rounded-lg bg-[#6f7c3d] px-2.5 py-1 text-[12px] font-medium text-white hover:bg-[#5a662f] disabled:opacity-60">
                            <Eye className="size-3" aria-hidden /> Report
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <AnimatePresence>
        {configOpen && config && meta && (
          <ConfigModal
            initial={config}
            meta={meta}
            onClose={() => setConfigOpen(false)}
            onSaved={() => {
              setConfigOpen(false);
              void load(true);
              toast("Assessment rules saved. They apply to links you issue from now on.");
            }}
          />
        )}
        {report && <ReportModal a={report} onClose={() => setReport(null)} onRetake={() => retake(report.assessment_id)} />}
        {bankOpen && <BankModal onClose={() => setBankOpen(false)} onChanged={() => void load(true)} />}
      </AnimatePresence>
    </div>
  );
}

/* ------------------------------ pieces ------------------------------ */

function Kpi({ label, value, note, icon: Icon, tone }: { label: string; value: number; note: string; icon: React.ComponentType<{ className?: string }>; tone?: "olive" | "amber" | "red" }) {
  const tint = tone === "olive" ? "bg-[#eef3db] text-[#4d5724]" : tone === "amber" ? "bg-[#fef8e7] text-[#916a12]" : tone === "red" ? "bg-[#fbeeed] text-[#932724]" : "bg-[#faf8ef] text-[#6f7c3d]";
  return (
    <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-medium text-[#716d63]">{label}</span>
        <span className={cn("grid size-8 place-items-center rounded-lg", tint)}>
          <Icon className="size-4" />
        </span>
      </div>
      <div className="mt-3 text-[32px] font-bold tracking-tight">{value}</div>
      <p className="mt-1 text-[12px] text-[#8a8578]">{note}</p>
    </div>
  );
}

function Modal({ title, subtitle, onClose, children, wide }: { title: string; subtitle?: string; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <motion.div
        initial={{ scale: 0.97, opacity: 0, y: 12 }}
        animate={{ scale: 1, opacity: 1, y: 0 }}
        exit={{ scale: 0.97, opacity: 0, y: 12 }}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
        className={cn("max-h-[90vh] w-full overflow-y-auto rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-7 shadow-2xl", wide ? "max-w-3xl" : "max-w-2xl")}
      >
        <div className="flex items-start justify-between border-b border-[#e5e2d2] pb-4">
          <div>
            <h3 className="font-serif-display text-[22px]">{title}</h3>
            {subtitle && <p className="text-[13px] text-[#716d63]">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-[#8a8578] hover:bg-[#eeece1]">
            <X className="size-4" />
          </button>
        </div>
        {children}
      </motion.div>
    </motion.div>
  );
}

function ConfigModal({ initial, meta, onClose, onSaved }: { initial: Config; meta: ConfigMeta; onClose: () => void; onSaved: () => void }) {
  const [cfg, setCfg] = useState<Config>(initial);
  const [auto, setAuto] = useState(initial.time_limit_minutes == null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { toast } = useDashboard();
  const set = <K extends keyof Config>(k: K, v: Config[K]) => setCfg((p) => ({ ...p, [k]: v }));
  const needsQuestions = cfg.format !== "CODING";
  const needsCoding = cfg.format === "CODING" || cfg.format === "HYBRID";

  const save = async () => {
    setBusy(true);
    setError(null);
    const res = await apiFetch("/api/v1/assessments/configure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...cfg, time_limit_minutes: auto ? null : cfg.time_limit_minutes }),
    });
    setBusy(false);
    if (res.ok) onSaved();
    else {
      const msg = (await apiProblem(res, "The rules could not be saved.")).message;
      setError(msg);
      toast(msg, { tone: "error" });
    }
  };

  return (
    <Modal title="Assessment rules" subtitle="Applied to every link you issue from now on. Links already sent keep the rules they were issued with." onClose={onClose}>
      <div className="mt-6 space-y-6">
        <div className="rounded-2xl border border-[#d6e0aa] bg-[#eef3db]/60 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="ai_prompt" className="text-[13px] font-bold text-[#3f4821]">
              AI Prompt Assessment Architect (Claude Sonnet / Haiku)
            </label>
            <select
              aria-label="AI Model"
              value={cfg.ai_model || "sonnet"}
              onChange={(e) => set("ai_model", e.target.value)}
              className="h-8 rounded-full border border-[#6f7c3d] bg-white px-3 text-[12px] font-semibold text-[#454e1e]"
            >
              <option value="sonnet">Claude Sonnet 5.5 (Deep Reasoning)</option>
              <option value="haiku">Claude Haiku 5.5 (Fast Generation)</option>
            </select>
          </div>
          <p className="mt-1 text-[12px] text-[#55524a]">
            Describe the candidate track or role (e.g., <em>&ldquo;MBA Management &amp; Strategy case analysis&rdquo;</em>, <em>&ldquo;Corporate Law &amp; Contract Compliance&rdquo;</em>, or <em>&ldquo;Backend Python Engineer&rdquo;</em>). AI automatically decides whether coding is needed or generates domain-specific MCQs &amp; written case studies.
          </p>
          <textarea
            id="ai_prompt"
            rows={3}
            value={cfg.ai_prompt ?? ""}
            onChange={(e) => set("ai_prompt", e.target.value)}
            placeholder="e.g. Evaluate a Corporate Law or MBA Management graduate with situational case studies and analytical multiple-choice questions (no coding)..."
            className="mt-2.5 w-full rounded-xl border border-[#c8d39b] bg-white p-3 text-[13px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none"
          />
        </div>

        <fieldset>
          <legend className="text-[13px] font-bold">Fallback Format (when no AI prompt is given)</legend>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {([["HYBRID", "Mixed", "Questions and coding"], ["MCQ", "Multiple choice", "Questions only"], ["THEORY", "Written", "Short answers"], ["CODING", "Coding", "One problem"]] as const).map(([id, label, sub]) => (
              <button key={id} type="button" aria-pressed={cfg.format === id} onClick={() => set("format", id)} className={cn("flex flex-col items-center rounded-2xl border p-3.5 text-center", cfg.format === id ? "border-[#6f7c3d] bg-[#eef0da]/80 ring-1 ring-[#6f7c3d]" : "border-[#e5e2d2] bg-[#faf8ef] hover:bg-[#f4f2ea]")}>
                <span className="text-[13px] font-bold">{label}</span>
                <span className="text-[11px] text-[#716d63]">{sub}</span>
              </button>
            ))}
          </div>
        </fieldset>

        {needsQuestions && (
          <div>
            <label htmlFor="qcount" className="text-[13px] font-bold">Number of questions</label>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {[5, 10, 15, 20].map((n) => (
                <button key={n} type="button" aria-pressed={cfg.question_count === n} onClick={() => set("question_count", n)} className={cn("h-9 rounded-full border px-4 text-[13px] font-semibold", cfg.question_count === n ? "border-[#6f7c3d] bg-[#eef0da]" : "border-[#e5e2d2] bg-[#faf8ef]")}>
                  {n}
                </button>
              ))}
              <input id="qcount" type="number" min={1} max={40} value={cfg.question_count} onChange={(e) => set("question_count", Math.max(1, Math.min(40, Number(e.target.value) || 1)))} className="h-9 w-20 rounded-lg border border-[#e5e2d2] px-2 text-[13px]" />
            </div>
            <p className="mt-1.5 text-[12px] text-[#8a8578]">
              The bank holds {meta.question_bank.mcq} multiple choice and {meta.question_bank.theory} written questions.
            </p>
            <div className="mt-3">
              <label htmlFor="domain" className="text-[12.5px] font-semibold">Focus topic (optional)</label>
              <input id="domain" value={cfg.domain} onChange={(e) => set("domain", e.target.value)} placeholder="For example graphs, databases or networking" className="mt-1 h-9 w-full rounded-lg border border-[#e5e2d2] px-3 text-[13px]" />
            </div>
          </div>
        )}

        {needsCoding && (
          <div>
            <label htmlFor="challenge" className="text-[13px] font-bold">Coding problem</label>
            <select id="challenge" value={cfg.challenge_id ?? ""} onChange={(e) => set("challenge_id", e.target.value || null)} className="mt-2 h-9 w-full rounded-lg border border-[#e5e2d2] bg-white px-2 text-[13px]">
              <option value="">Pick by difficulty ({cfg.difficulty})</option>
              {meta.challenges.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} - {c.difficulty}
                </option>
              ))}
            </select>
            {!cfg.challenge_id && (
              <select aria-label="Difficulty" value={cfg.difficulty} onChange={(e) => set("difficulty", e.target.value)} className="mt-2 h-9 w-full rounded-lg border border-[#e5e2d2] bg-white px-2 text-[13px]">
                {["Easy", "Medium", "Hard"].map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </select>
            )}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="pass" className="text-[13px] font-bold">Pass mark (%)</label>
            <input id="pass" type="number" min={0} max={100} value={cfg.pass_threshold} onChange={(e) => set("pass_threshold", Math.max(0, Math.min(100, Number(e.target.value) || 0)))} className="mt-2 h-9 w-full rounded-lg border border-[#e5e2d2] px-3 text-[13px]" />
            <p className="mt-1 text-[12px] text-[#8a8578]">Candidates at or above it move to the interview stage on their own.</p>
          </div>
          <div>
            <label htmlFor="time" className="text-[13px] font-bold">Time allowed</label>
            <label className="mt-2 flex items-center gap-2 text-[12.5px]">
              <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} className="accent-[#6f7c3d]" />
              Set from the number of questions ({meta.effective_time_limit_minutes} minutes)
            </label>
            {!auto && (
              <input id="time" type="number" min={5} max={240} value={cfg.time_limit_minutes ?? 30} onChange={(e) => set("time_limit_minutes", Math.max(5, Math.min(240, Number(e.target.value) || 5)))} className="mt-2 h-9 w-full rounded-lg border border-[#e5e2d2] px-3 text-[13px]" />
            )}
          </div>
        </div>

        <fieldset className="space-y-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
          <legend className="px-1 text-[13px] font-bold">Integrity rules</legend>
          <div>
            <label htmlFor="viol" className="text-[12.5px] font-semibold">Violations tolerated</label>
            <input id="viol" type="number" min={0} max={10} value={cfg.max_violations} onChange={(e) => set("max_violations", Math.max(0, Math.min(10, Number(e.target.value) || 0)))} className="ml-3 h-8 w-20 rounded-lg border border-[#e5e2d2] px-2 text-[13px]" />
            <p className="mt-1 text-[12px] text-[#716d63]">Tab switches, leaving full screen, a missing face, a second person or a covered camera each count. The next one ends the attempt and flags it for you.</p>
          </div>
          <label className="flex items-start gap-3">
            <input type="checkbox" checked={cfg.tab_switch_auto_submit} onChange={(e) => set("tab_switch_auto_submit", e.target.checked)} className="mt-1 size-4 accent-[#6f7c3d]" />
            <span className="text-[12.5px]">
              <span className="font-semibold">End the attempt on the first tab switch.</span> Use this for strict, closed-book rounds.
            </span>
          </label>
        </fieldset>
      </div>
      {error && <p role="alert" className="mt-4 text-[13px] text-[#932724]">{error}</p>}
      <div className="mt-7 flex justify-end gap-3 border-t border-[#e5e2d2] pt-4">
        <button type="button" onClick={onClose} className="rounded-full border border-[#e5e2d2] px-4 py-2 text-[13px] font-medium text-[#716d63] hover:bg-[#faf8ef]">Cancel</button>
        <button type="button" disabled={busy} onClick={save} className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-6 py-2 text-[13px] font-semibold text-white hover:bg-[#5a662f] disabled:opacity-50">
          {busy && <RefreshCw className="size-4 animate-spin" aria-hidden />} Save rules
        </button>
      </div>
    </Modal>
  );
}

function ReportModal({ a, onClose, onRetake }: { a: AssessmentRecord; onClose: () => void; onRetake: () => void }) {
  const theory = a.questions?.theory ?? [];
  const mcq = a.questions?.mcq ?? [];
  const mcqRight = (a.grading?.mcq ?? []).filter((m) => m.correct).length;
  const closed = a.status === "COMPLETED" || a.status === "INVALIDATED" || a.status === "EXPIRED";
  const violations = a.proctoring_violations ?? [];
  const spent = Object.values(a.timings ?? {}).reduce((x, y) => x + y, 0);

  return (
    <Modal title={`${a.candidate_name} - ${a.challenge_title}`} subtitle={`${STATUS_LABEL[a.status]}${a.outcome ? ` - ${a.outcome === "PASSED" ? "passed" : "below pass mark"}` : ""}`} onClose={onClose} wide>
      <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Fact label="Score" value={a.total_score != null ? `${a.total_score}%` : "-"} />
        <Fact label="Pass mark" value={a.config ? `${a.config.pass_threshold}%` : "-"} />
        <Fact label="Violations" value={`${a.strikes ?? 0}${a.config ? ` of ${a.config.max_violations}` : ""}`} />
        <Fact label="Time on questions" value={spent ? `${Math.round(spent / 60)} min` : "-"} />
      </div>
      {a.invalidation_reason && <p className="mt-4 rounded-xl border border-[#f5c7c5] bg-[#fbeeed] px-4 py-2.5 text-[13px] text-[#932724]">{a.invalidation_reason}</p>}
      {a.submit_reason && a.submit_reason !== "submitted" && a.submit_reason !== "proctoring" && (
        <p className="mt-4 rounded-xl border border-[#fae2a6] bg-[#fef8e7] px-4 py-2.5 text-[13px] text-[#916a12]">
          {a.submit_reason === "time_expired" ? "Submitted automatically when the timer ended." : "Submitted automatically after the connection was lost."}
        </p>
      )}

      {a.section_scores && Object.keys(a.section_scores).length > 0 && (
        <section className="mt-6">
          <h4 className="text-[14px] font-semibold">Sections</h4>
          <ul className="mt-2 space-y-1.5">
            {Object.entries(a.section_scores).map(([k, v]) => (
              <li key={k} className="flex items-center justify-between rounded-lg border border-[#eeece1] px-3 py-2 text-[13px]">
                <span className="capitalize">{k === "mcq" ? `Multiple choice (${mcqRight} of ${mcq.length} correct)` : k === "theory" ? "Written answers" : "Coding"}</span>
                <span className="font-semibold">{v}%</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {theory.length > 0 && (
        <section className="mt-6">
          <h4 className="text-[14px] font-semibold">Written answers</h4>
          <div className="mt-2 space-y-3">
            {theory.map((q) => {
              const g = a.grading?.theory?.find((x) => x.qid === q.qid);
              const text = a.answers_state?.theory?.[q.qid];
              return (
                <div key={q.qid} className="rounded-xl border border-[#eeece1] bg-[#faf8ef] p-3 text-[13px]">
                  <p className="font-medium">{q.title ?? q.prompt}</p>
                  <p className="mt-1.5 whitespace-pre-wrap text-[#55524a]">{text || "No answer"}</p>
                  {g && (
                    <p className="mt-2 text-[12px] text-[#716d63]">
                      Score {g.score}% ({g.confidence} confidence). {g.rationale}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {a.test_results && (
        <section className="mt-6">
          <h4 className="text-[14px] font-semibold">Coding: {a.test_results.passed_count} of {a.test_results.total_test_cases} cases passed</h4>
          <pre className="mt-2 max-h-56 overflow-auto rounded-xl bg-[#1d1b15] p-4 font-mono text-[12.5px] text-[#e5e2d2]">{a.submitted_code || "No code submitted"}</pre>
        </section>
      )}

      <section className="mt-6">
        <h4 className="text-[14px] font-semibold">Integrity record ({violations.length})</h4>
        <div className="mt-2 flex max-h-52 flex-col gap-2 overflow-y-auto">
          {violations.length === 0 ? (
            <p className="rounded-xl bg-[#eef3db] p-3 text-center text-[12.5px] font-medium text-[#4d5724]">No integrity events were recorded.</p>
          ) : (
            violations.map((v) => (
              <div key={v.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#eeece1] bg-[#faf8ef] p-3 text-[12.5px]">
                <div className="flex items-start gap-2">
                  <AlertTriangle className={cn("mt-0.5 size-4 shrink-0", v.strike ? "text-[#c54e49]" : "text-[#d9a45b]")} aria-hidden />
                  <div>
                    <span className="font-semibold capitalize">{v.type.replace(/_/g, " ")}</span>
                    <span className="ml-2 text-[#716d63]">{v.detail}</span>
                    <div className="text-[11px] text-[#8a8578]">{new Date(v.timestamp).toLocaleTimeString()}</div>
                  </div>
                </div>
                {v.evidence_url && (
                  <a href={apiUrl(v.evidence_url)} target="_blank" rel="noreferrer" className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-[#e5e2d2] bg-white p-1.5 text-[11.5px] font-medium text-[#6f7c3d] hover:bg-[#eeece1]">
                    <img src={apiUrl(v.evidence_url)} alt={v.type} className="h-10 w-14 rounded object-cover border border-[#e5e2d2]" />
                    <span className="flex items-center gap-1 pr-1"><Eye className="size-3" aria-hidden /> Snapshot</span>
                  </a>
                )}
              </div>
            ))
          )}
        </div>
      </section>

      {closed && a.candidate_stage !== "rejected" && (
        <div className="mt-6 flex justify-end border-t border-[#e5e2d2] pt-4">
          <button type="button" onClick={onRetake} className="inline-flex items-center gap-2 rounded-full border border-[#6f7c3d] px-5 py-2 text-[13px] font-semibold text-[#454e1e] hover:bg-[#eef0da]">
            <RefreshCw className="size-4" aria-hidden /> Authorise a retake
          </button>
        </div>
      )}
    </Modal>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-[#eeece1] bg-[#faf8ef] p-3">
      <div className="text-[11.5px] text-[#8a8578]">{label}</div>
      <div className="mt-0.5 text-[18px] font-semibold">{value}</div>
    </div>
  );
}

function BankModal({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const { toast } = useDashboard();
  const [rows, setRows] = useState<Array<{ qid: string; type: string; category: string; prompt: string; active?: boolean; source?: string }>>([]);
  const [type, setType] = useState<"mcq" | "theory">("mcq");
  const [category, setCategory] = useState("");
  const [prompt, setPrompt] = useState("");
  const [options, setOptions] = useState(["", "", "", ""]);
  const [correct, setCorrect] = useState(0);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const res = await apiFetch("/api/v1/assessments/question-bank");
    if (res.ok) setRows((await res.json()).questions ?? []);
  }, []);
  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);

  const add = async () => {
    setBusy(true);
    const res = await apiFetch("/api/v1/assessments/question-bank", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type, category, prompt, options: type === "mcq" ? options : undefined, correct_answer: type === "mcq" ? correct : undefined }),
    });
    setBusy(false);
    if (res.ok) {
      setPrompt("");
      setCategory("");
      setOptions(["", "", "", ""]);
      toast("Question added");
      await load();
      onChanged();
    } else toast((await apiProblem(res, "The question could not be added.")).message, { tone: "error" });
  };

  const retire = async (qid: string) => {
    const res = await apiFetch(`/api/v1/assessments/question-bank/${qid}`, { method: "DELETE" });
    if (res.ok) {
      await load();
      onChanged();
    }
  };

  const active = rows.filter((r) => r.active !== false);

  return (
    <Modal title="Question bank" subtitle={`${active.length} active questions`} onClose={onClose} wide>
      <div className="mt-5 grid gap-6 md:grid-cols-2">
        <div>
          <h4 className="text-[14px] font-semibold">Add a question</h4>
          <div className="mt-3 space-y-3 text-[13px]">
            <div className="flex gap-2">
              {(["mcq", "theory"] as const).map((t) => (
                <button key={t} type="button" aria-pressed={type === t} onClick={() => setType(t)} className={cn("h-8 rounded-full border px-4 text-[12.5px] font-semibold", type === t ? "border-[#6f7c3d] bg-[#eef0da]" : "border-[#e5e2d2]")}>
                  {t === "mcq" ? "Multiple choice" : "Written"}
                </button>
              ))}
            </div>
            <input aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Category" className="h-9 w-full rounded-lg border border-[#e5e2d2] px-3" />
            <textarea aria-label="Question" value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} placeholder="Question text" className="w-full rounded-lg border border-[#e5e2d2] p-3" />
            {type === "mcq" &&
              options.map((o, i) => (
                <label key={i} className="flex items-center gap-2">
                  <input type="radio" name="correct" checked={correct === i} onChange={() => setCorrect(i)} className="accent-[#6f7c3d]" aria-label={`Option ${i + 1} is correct`} />
                  <input value={o} onChange={(e) => setOptions((p) => p.map((x, j) => (j === i ? e.target.value : x)))} placeholder={`Option ${i + 1}`} className="h-9 flex-1 rounded-lg border border-[#e5e2d2] px-3" />
                </label>
              ))}
            <button type="button" disabled={busy || prompt.trim().length < 10 || category.trim().length < 2} onClick={add} className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-5 py-2 text-[13px] font-semibold text-white hover:bg-[#5a662f] disabled:opacity-50">
              <Plus className="size-4" aria-hidden /> Add to bank
            </button>
          </div>
        </div>
        <div>
          <h4 className="text-[14px] font-semibold">In the bank</h4>
          <ul className="mt-3 max-h-[26rem] space-y-2 overflow-y-auto pr-1">
            {active.map((r) => (
              <li key={r.qid} className="flex items-start justify-between gap-3 rounded-xl border border-[#eeece1] bg-[#faf8ef] p-3 text-[12.5px]">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-[#6f7c3d]">{r.type === "mcq" ? "Choice" : "Written"} - {r.category}</span>
                  <p className="mt-0.5 line-clamp-2 text-[#55524a]">{r.prompt}</p>
                </div>
                <button type="button" onClick={() => retire(r.qid)} aria-label="Remove question" className="grid size-7 shrink-0 place-items-center rounded-md text-[#a15b48] hover:bg-[#f9ece6]">
                  <XCircle className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Modal>
  );
}
