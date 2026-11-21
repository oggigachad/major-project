"use client";

/* ------------------------------------------------------------------ */
/* Interviews                                                          */
/* Every interview a recruiter has issued, where the candidate is in   */
/* it, and the scorecard and transcript once it is finished.           */
/* ------------------------------------------------------------------ */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { Award, CalendarClock, CheckCircle2, ChevronRight, Clock, Copy, Eye, FileText, PlayCircle, Plus, RefreshCw, RotateCcw, Search, ShieldAlert, Users, Video, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { apiFetch, apiProblem, apiUrl } from "@/lib/api-client";
import { useLive } from "@/lib/live";
import { useDashboard } from "./context";
import { ScoreRing } from "./charts";

type Status = "READY" | "IN_PROGRESS" | "COMPLETED" | "EXPIRED";

interface QuestionEval {
  question_index: number;
  topic?: string;
  question: string;
  answer: string;
  expected_answer: string;
  marks: number;
  max_marks: number;
  feedback?: string;
}

interface ProctorViolation {
  id?: string;
  type: string;
  detail: string;
  evidence_url?: string | null;
  timestamp: string;
}

interface Session {
  session_id: string;
  candidate_id: string;
  candidate_name?: string;
  candidate_stage?: string;
  role_title?: string;
  round_type?: "technical" | "hr";
  interviewer_mode?: "ai" | "human_peerjs" | "human_jitsi";
  jitsi_room?: string;
  recording_url?: string | null;
  proctor_violations?: ProctorViolation[];
  proctor_strikes?: number;
  status: Status;
  total_questions?: number;
  current_question_index?: number;
  all_answered?: boolean;
  config?: { modality?: string; share_feedback?: boolean; round_type?: string; interviewer_mode?: string };
  transcript?: Array<{ id: string; role: "assistant" | "user"; content: string; timestamp: string }>;
  evaluation?: {
    score: number;
    recommendation: string;
    summary: string;
    rationale?: string;
    rubric?: Record<string, number>;
    strengths?: string[];
    improvements?: string[];
    question_evaluations?: QuestionEval[];
  };
  scorecard?: {
    question_evaluations?: QuestionEval[];
  };
  created_at?: string;
}

const STATUS: Record<Status, { label: string; chip: string; icon: React.ComponentType<{ className?: string }> }> = {
  COMPLETED: { label: "Completed", chip: "bg-[#eef3db] text-[#4d5724] border border-[#d6e0aa]", icon: CheckCircle2 },
  IN_PROGRESS: { label: "In progress", chip: "bg-[#fef8e7] text-[#916a12] border border-[#fae2a6]", icon: PlayCircle },
  READY: { label: "Waiting for candidate", chip: "bg-[#eaf4fd] text-[#1e5888] border border-[#c3def8]", icon: Clock },
  EXPIRED: { label: "Link expired", chip: "bg-[#eeece1] text-[#716d63] border border-[#e5e2d2]", icon: X },
};

export function Interviews() {
  const { toast, candidates } = useDashboard();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<"ALL" | Status>("ALL");
  const [open, setOpen] = useState<Session | null>(null);
  const [hrModalOpen, setHrModalOpen] = useState(false);
  const [hrCandId, setHrCandId] = useState("");
  const [hrRoundType, setHrRoundType] = useState<"hr" | "technical">("hr");
  const [hrMode, setHrMode] = useState<"ai" | "human_peerjs" | "human_jitsi">("ai");
  const [hrBusy, setHrBusy] = useState(false);
  const reloadTimer = useRef<number | null>(null);

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const res = await apiFetch("/api/v1/interviews");
      if (res.ok) setSessions((await res.json()).interviews ?? []);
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
    if (!type.startsWith("interview:") && !type.startsWith("candidate:")) return;
    if (reloadTimer.current) window.clearTimeout(reloadTimer.current);
    reloadTimer.current = window.setTimeout(() => void load(true), 30);
  });

  const copyLink = async (id: string) => {
    const url = `${window.location.origin}/interview/${id}`;
    try {
      await navigator.clipboard.writeText(url);
      toast("Link copied. It opens only for the candidate's own account.", { tone: "info" });
    } catch {
      toast(url, { tone: "info" });
    }
  };

  const retake = async (id: string) => {
    const res = await apiFetch(`/api/v1/interviews/${id}/retake`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      try {
        await navigator.clipboard.writeText(`${window.location.origin}${data.path}`);
      } catch {
        /* the link is in the list */
      }
      toast("A new interview was authorised. Its link was copied.");
      setOpen(null);
      void load(true);
    } else toast((await apiProblem(res, "The retake could not be authorised.")).message, { tone: "error" });
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sessions.filter(
      (s) =>
        (filter === "ALL" || s.status === filter) &&
        (!q || (s.candidate_name ?? "").toLowerCase().includes(q) || (s.role_title ?? "").toLowerCase().includes(q) || s.session_id.toLowerCase().includes(q))
    );
  }, [sessions, search, filter]);

  const completed = sessions.filter((s) => s.status === "COMPLETED");
  const waiting = sessions.filter((s) => s.status === "READY" || s.status === "IN_PROGRESS").length;
  const scored = completed.filter((s) => s.evaluation);
  const avg = scored.length ? Math.round(scored.reduce((n, s) => n + (s.evaluation?.score ?? 0), 0) / scored.length) : 0;

  const createRound = async () => {
    if (!hrCandId) return;
    setHrBusy(true);
    try {
      const res = await apiFetch("/api/v1/interviews/links", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          candidate_id: hrCandId,
          round_type: hrRoundType,
          interviewer_mode: hrMode,
          retake: true,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        const url = `${window.location.origin}${data.path}`;
        try {
          await navigator.clipboard.writeText(url);
        } catch {}
        toast(
          `${hrRoundType === "hr" ? "HR Round" : "Interview"} created (${
            hrMode === "ai" ? "AI Interviewer" : hrMode === "human_peerjs" ? "1-on-1 WebRTC PeerJS" : "Multi-Panel Jitsi Meet"
          }). Link copied!`
        );
        setHrModalOpen(false);
        void load(true);
      } else {
        toast((await apiProblem(res, "Could not create round.")).message, { tone: "error" });
      }
    } finally {
      setHrBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5e2d2] pb-6">
        <div>
          <span className="inline-flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.14em] text-[#6f7c3d]">
            <CalendarClock className="size-4" aria-hidden /> Interviews &amp; HR Rounds
          </span>
          <h2 className="mt-2 font-serif-display text-[28px] leading-tight text-[#1d1b15] sm:text-[32px]">Candidate interviews &amp; HR rounds</h2>
          <p className="mt-1 text-[14px] text-[#716d63]">Autonomous AI voice call interviews, 1-on-1 WebRTC (PeerJS) HR calls, and multi-panel Jitsi Meet rooms with live proctoring &amp; recording.</p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => {
              if (!hrCandId && candidates.length > 0) setHrCandId(candidates[0].id);
              setHrModalOpen(true);
            }}
            className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-4 py-2 text-[13px] font-semibold text-white shadow-sm hover:bg-[#5a662f]"
          >
            <Plus className="size-4" aria-hidden /> Schedule Interview / HR Round
          </button>
          <button type="button" onClick={() => load()} className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-4 py-2 text-[13px] font-medium text-[#55524a] shadow-sm hover:bg-[#faf8ef]">
            <RefreshCw className={cn("size-3.5", loading && "animate-spin")} aria-hidden /> Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Issued" value={String(sessions.length)} note="All interviews" icon={Video} />
        <Kpi label="Completed" value={String(completed.length)} note="Scorecards ready" icon={CheckCircle2} />
        <Kpi label="Open" value={String(waiting)} note="Waiting or under way" icon={Clock} />
        <Kpi label="Average score" value={avg > 0 ? `${avg}%` : "-"} note="Across scored interviews" icon={Award} />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-3 shadow-sm">
        <label className="flex flex-1 items-center gap-2 sm:max-w-xs">
          <Search className="size-4 text-[#8a8578]" aria-hidden />
          <span className="sr-only">Search interviews</span>
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search candidate, role or ID" className="w-full bg-transparent text-[13.5px] placeholder:text-[#8a8578] focus:outline-none" />
        </label>
        <div className="flex items-center gap-1 overflow-x-auto" role="tablist" aria-label="Filter by status">
          {(["ALL", "READY", "IN_PROGRESS", "COMPLETED", "EXPIRED"] as const).map((f) => (
            <button key={f} type="button" role="tab" aria-selected={filter === f} onClick={() => setFilter(f)} className={cn("whitespace-nowrap rounded-lg px-3 py-1.5 text-[12.5px] font-medium", filter === f ? "bg-[#2c2a20] text-[#dde0b8]" : "text-[#716d63] hover:bg-[#faf8ef]")}>
              {f === "ALL" ? "All" : STATUS[f].label}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] shadow-sm">
        {filtered.length === 0 ? (
          <div className="grid place-items-center py-16 text-center">
            <Video className="size-8 text-[#8a8578]" aria-hidden />
            <h3 className="mt-4 font-serif-display text-[20px]">{sessions.length === 0 ? "No interviews issued yet" : "Nothing matches this filter"}</h3>
            <p className="mt-1 max-w-sm text-[13.5px] text-[#716d63]">Open a candidate who has reached the interview stage and choose Create interview link.</p>
            <Link href="/dashboard/candidates" className="mt-5 inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-5 py-2.5 text-[13.5px] font-semibold text-[#f4f2ea] hover:bg-[#5a662f]">
              View candidates <ChevronRight className="size-4" aria-hidden />
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-[13.5px]">
              <thead>
                <tr className="border-b border-[#e5e2d2] bg-[#faf8ef] text-[11px] uppercase tracking-[0.08em] text-[#8a8578]">
                  <th className="px-5 py-3 font-semibold">Candidate</th>
                  <th className="px-4 py-3 font-semibold">Role</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Result</th>
                  <th className="px-5 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#eeece1]">
                {filtered.map((s) => {
                  const info = STATUS[s.status] ?? STATUS.READY;
                  const Icon = info.icon;
                  const ev = s.evaluation;
                  const live = s.status === "READY" || s.status === "IN_PROGRESS";
                  return (
                    <tr key={s.session_id} className="hover:bg-[#faf8ef]/70">
                      <td className="px-5 py-4">
                        <span className="block font-semibold">{s.candidate_name ?? "Candidate"}</span>
                        <span className="block font-mono text-[11.5px] text-[#8a8578]">{s.session_id}</span>
                      </td>
                      <td className="px-4 py-4 text-[#55524a]">
                        <div>{s.role_title}</div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] font-medium text-[#6f7c3d]">
                          <span className="rounded bg-[#eef3db] px-1.5 py-0.5 uppercase">
                            {(s.round_type || s.config?.round_type) === "hr" ? "HR Round" : "Technical"}
                          </span>
                          <span className="text-[#8a8578]">
                            · {(s.interviewer_mode || s.config?.interviewer_mode) === "human_peerjs"
                              ? "1-on-1 WebRTC (PeerJS)"
                              : (s.interviewer_mode || s.config?.interviewer_mode) === "human_jitsi"
                                ? "Multi-Panel (Jitsi Meet)"
                                : "AI Interviewer"}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-4">
                        <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11.5px] font-medium", info.chip)}>
                          <Icon className="size-3.5" /> {info.label}
                        </span>
                        {s.status === "IN_PROGRESS" && s.total_questions ? (
                          <span className="ml-2 text-[11.5px] text-[#8a8578]">
                            question {Math.min((s.current_question_index ?? 0) + 1, s.total_questions)} of {s.total_questions}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-4 py-4">
                        {ev ? (
                          <div className="flex items-center gap-2">
                            <ScoreRing value={ev.score} size={34} stroke={3} />
                            <div>
                              <span className="block text-[12.5px] font-semibold">{ev.recommendation}</span>
                              <span className="block text-[11px] text-[#8a8578]">{ev.score} of 100</span>
                            </div>
                          </div>
                        ) : (
                          <span className="text-[12px] text-[#8a8578]">{s.status === "COMPLETED" ? "Scoring" : "Not finished"}</span>
                        )}
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center justify-end gap-2">
                          {ev && (
                            <button type="button" onClick={() => setOpen(s)} className="inline-flex items-center gap-1.5 rounded-lg border border-[#e5e2d2] bg-white px-3 py-1.5 text-[12.5px] font-medium hover:bg-[#faf8ef]">
                              <FileText className="size-3.5 text-[#6f7c3d]" aria-hidden /> Report &amp; Scorecard
                            </button>
                          )}
                          {live && s.candidate_stage !== "rejected" && (
                            <>
                              <Link
                                href={`/interview/${s.session_id}`}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-[#6f7c3d] px-3 py-1.5 text-[12.5px] font-semibold text-white hover:bg-[#5a662f]"
                              >
                                <Video className="size-3.5" aria-hidden /> Join Room
                              </Link>
                              <button type="button" onClick={() => copyLink(s.session_id)} className="inline-flex items-center gap-1.5 rounded-lg border border-[#6f7c3d] bg-[#f7f9eb] px-3 py-1.5 text-[12.5px] font-medium text-[#454e1e] hover:bg-[#eef2d8]">
                                <Copy className="size-3.5" aria-hidden /> Copy link
                              </button>
                            </>
                          )}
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
        {open && <Scorecard s={open} onClose={() => setOpen(null)} onRetake={() => retake(open.session_id)} />}
        {hrModalOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-[80] grid place-items-center bg-[#1d1b15]/60 p-4"
            onClick={() => setHrModalOpen(false)}
          >
            <motion.div
              initial={{ scale: 0.97, opacity: 0, y: 12 }}
              animate={{ scale: 1, opacity: 1, y: 0 }}
              exit={{ scale: 0.97, opacity: 0, y: 12 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-lg rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-xl"
            >
              <div className="flex items-start justify-between border-b border-[#e5e2d2] pb-4">
                <div>
                  <h3 className="font-serif-display text-[22px]">Schedule Interview or HR Round</h3>
                  <p className="text-[12.5px] text-[#716d63]">
                    Choose AI Interviewer, 1-on-1 Live WebRTC (PeerJS), or Multi-Participant Panel (Jitsi Meet).
                  </p>
                </div>
                <button type="button" onClick={() => setHrModalOpen(false)} className="grid size-8 place-items-center rounded-lg text-[#8a8578] hover:bg-[#eeece1]">
                  <X className="size-4" />
                </button>
              </div>
              <div className="mt-5 space-y-4 text-[13px]">
                <div>
                  <label className="block font-semibold text-[#1d1b15]">Candidate</label>
                  <select
                    value={hrCandId}
                    onChange={(e) => setHrCandId(e.target.value)}
                    className="mt-1.5 h-10 w-full rounded-xl border border-[#e5e2d2] bg-white px-3 text-[13px]"
                  >
                    <option value="">Select a candidate…</option>
                    {candidates.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} — {c.role} ({c.stage})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-[#1d1b15]">Round Type</label>
                  <div className="mt-1.5 grid grid-cols-2 gap-2.5">
                    {([
                      ["hr", "HR & Behavioral Round", "Culture fit, leadership & HR questions"],
                      ["technical", "Domain / Technical Round", "Role-specific evaluation questions"],
                    ] as const).map(([id, title, desc]) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setHrRoundType(id)}
                        className={cn(
                          "flex flex-col items-start rounded-xl border p-3 text-left",
                          hrRoundType === id ? "border-[#6f7c3d] bg-[#eef0da]" : "border-[#e5e2d2] bg-[#faf8ef]"
                        )}
                      >
                        <span className="font-bold text-[#1d1b15]">{title}</span>
                        <span className="mt-0.5 text-[11.5px] text-[#55524a]">{desc}</span>
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="block font-semibold text-[#1d1b15]">Interviewer &amp; Video Engine</label>
                  <div className="mt-1.5 grid grid-cols-1 gap-2">
                    {([
                      ["ai", "Autonomous AI Interviewer", "AI conducts the call automatically with voice & multi-language captions"],
                      ["human_peerjs", "1-on-1 Live Recruiter / HR Call (WebRTC + PeerJS)", "Direct P2P WebRTC video call between you and the candidate"],
                      ["human_jitsi", "Multi-Participant HR Panel (Jitsi Meet)", "Live conference room where multiple interviewers & candidate join"],
                    ] as const).map(([id, title, desc]) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setHrMode(id)}
                        className={cn(
                          "flex flex-col items-start rounded-xl border p-3 text-left",
                          hrMode === id ? "border-[#6f7c3d] bg-[#eef0da]" : "border-[#e5e2d2] bg-[#faf8ef]"
                        )}
                      >
                        <span className="font-bold text-[#1d1b15]">{title}</span>
                        <span className="mt-0.5 text-[11.5px] text-[#55524a]">{desc}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              <div className="mt-6 flex justify-end gap-2.5 border-t border-[#e5e2d2] pt-4">
                <button type="button" onClick={() => setHrModalOpen(false)} className="rounded-full border border-[#e5e2d2] px-4 py-2 text-[13px] font-medium text-[#55524a]">
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={!hrCandId || hrBusy}
                  onClick={createRound}
                  className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-5 py-2 text-[13px] font-semibold text-white hover:bg-[#5a662f] disabled:opacity-50"
                >
                  Create &amp; Copy Room Link
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Kpi({ label, value, note, icon: Icon }: { label: string; value: string; note: string; icon: React.ComponentType<{ className?: string }> }) {
  return (
    <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-medium text-[#716d63]">{label}</span>
        <span className="grid size-8 place-items-center rounded-lg bg-[#faf8ef] text-[#6f7c3d]">
          <Icon className="size-4" />
        </span>
      </div>
      <div className="mt-3 text-[32px] font-bold tracking-tight">{value}</div>
      <p className="mt-1 text-[12px] text-[#8a8578]">{note}</p>
    </div>
  );
}

function Scorecard({ s, onClose, onRetake }: { s: Session; onClose: () => void; onRetake: () => void }) {
  const ev = s.evaluation;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  if (!ev) return null;
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-[80] grid place-items-center bg-[#1d1b15]/60 p-4" onClick={onClose}>
      <motion.div
        initial={{ scale: 0.97, opacity: 0, y: 12 }}
        animate={{ scale: 1, opacity: 1, y: 0 }}
        exit={{ scale: 0.97, opacity: 0, y: 12 }}
        role="dialog"
        aria-modal="true"
        aria-label="Interview scorecard"
        onClick={(e) => e.stopPropagation()}
        className="max-h-[88vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-xl"
      >
        <div className="flex items-start justify-between border-b border-[#e5e2d2] pb-4">
          <div>
            <h3 className="font-serif-display text-[22px]">
              {s.candidate_name} - {s.role_title}
            </h3>
            <p className="text-[12.5px] text-[#8a8578]">{s.config?.share_feedback ? "Feedback is shared with the candidate" : "Feedback is not shared with the candidate"}</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-[#8a8578] hover:bg-[#eeece1]">
            <X className="size-4" />
          </button>
        </div>

        <div className="mt-5 flex flex-col gap-5">
          <div className="flex items-center gap-4 rounded-xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <ScoreRing value={ev.score} size={64} stroke={5} />
            <div>
              <div className="text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">Recommendation</div>
              <div className="text-[20px] font-bold">{ev.recommendation}</div>
            </div>
          </div>

          <div>
            <h4 className="text-[13.5px] font-semibold">Summary</h4>
            <p className="mt-1 text-[13px] leading-relaxed text-[#55524a]">{ev.summary}</p>
            {ev.rationale && <p className="mt-2 text-[12.5px] leading-relaxed text-[#716d63]">{ev.rationale}</p>}
          </div>

          {ev.rubric && (
            <div className="grid grid-cols-3 gap-3">
              {Object.entries(ev.rubric).map(([k, v]) => (
                <div key={k} className="rounded-xl border border-[#e5e2d2] bg-white p-3">
                  <div className="flex items-center justify-between text-[12px]">
                    <span className="font-medium capitalize text-[#716d63]">{k.replace(/_/g, " ")}</span>
                    <span className="font-bold">{v}</span>
                  </div>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#eeece1]">
                    <div className="h-full rounded-full bg-[#6f7c3d]" style={{ width: `${Math.min(100, Math.max(0, v))}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}

          {(ev.strengths?.length ?? 0) > 0 && (
            <div>
              <h4 className="text-[13.5px] font-semibold">Strengths</h4>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-[13px] text-[#55524a]">
                {ev.strengths!.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </div>
          )}
          {(ev.improvements?.length ?? 0) > 0 && (
            <div>
              <h4 className="text-[13.5px] font-semibold">Areas to probe</h4>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-[13px] text-[#55524a]">
                {ev.improvements!.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </div>
          )}

          {(s.recording_url || (ev.question_evaluations ?? s.scorecard?.question_evaluations ?? []).length > 0) && (
            <div className="space-y-4 border-t border-[#e5e2d2] pt-4">
              {s.recording_url && (
                <div>
                  <h4 className="text-[13.5px] font-semibold">Recorded Interview Session (MinIO Storage)</h4>
                  <video
                    controls
                    src={apiUrl(s.recording_url)}
                    className="mt-2 max-h-64 w-full rounded-xl border border-[#e5e2d2] bg-black"
                  />
                </div>
              )}

              {(ev.question_evaluations ?? s.scorecard?.question_evaluations ?? []).length > 0 && (
                <div>
                  <h4 className="text-[13.5px] font-semibold">Question-by-Question Evaluation &amp; Marks</h4>
                  <div className="mt-2 space-y-2.5">
                    {(ev.question_evaluations ?? s.scorecard?.question_evaluations ?? []).map((qe) => (
                      <div key={qe.question_index} className="rounded-xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5 text-[12.5px]">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-[#1d1b15]">
                            Q{qe.question_index}: {qe.question}
                          </span>
                          <span className="shrink-0 rounded-full bg-[#eef3db] px-2.5 py-0.5 text-[11.5px] font-bold text-[#454e1e]">
                            {qe.marks}/{qe.max_marks} Marks
                          </span>
                        </div>
                        <p className="mt-1.5 text-[#33312b]">
                          <strong>Candidate Answer:</strong> {qe.answer}
                        </p>
                        <p className="mt-1 text-[#454e1e]">
                          <strong>Expected Answer:</strong> {qe.expected_answer}
                        </p>
                        {qe.feedback && (
                          <p className="mt-1 text-[#716d63]">
                            <strong>Evaluation:</strong> {qe.feedback}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {(s.proctor_violations?.length ?? 0) > 0 && (
            <div className="border-t border-[#e5e2d2] pt-4">
              <h4 className="text-[13.5px] font-semibold text-[#932724]">
                Proctoring &amp; Camera Security Violations ({s.proctor_violations!.length})
              </h4>
              <div className="mt-2 flex max-h-60 flex-col gap-2 overflow-y-auto">
                {s.proctor_violations!.map((v, idx) => (
                  <div key={v.id || idx} className="flex items-center justify-between gap-3 rounded-xl border border-[#f5c7c5] bg-[#fbeeed]/60 p-3 text-[12px]">
                    <div className="flex items-start gap-2">
                      <ShieldAlert className="mt-0.5 size-4 shrink-0 text-[#932724]" />
                      <div>
                        <span className="font-bold capitalize text-[#932724]">{v.type.replace(/_/g, " ")}</span>
                        <span className="ml-2 text-[#55524a]">{v.detail}</span>
                        <div className="text-[11px] text-[#8a8578]">{new Date(v.timestamp).toLocaleTimeString()}</div>
                      </div>
                    </div>
                    {v.evidence_url && (
                      <a href={apiUrl(v.evidence_url)} target="_blank" rel="noreferrer" className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-[#e5e2d2] bg-white p-1.5 text-[11px] font-semibold text-[#6f7c3d]">
                        <img src={apiUrl(v.evidence_url)} alt={v.type} className="h-10 w-14 rounded object-cover" />
                        <span><Eye className="inline size-3" /> Screenshot</span>
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {(s.transcript?.length ?? 0) > 0 && (
            <div className="border-t border-[#e5e2d2] pt-4">
              <h4 className="text-[13.5px] font-semibold">Transcript</h4>
              <p className="text-[11.5px] text-[#8a8578]">Contact details are removed before the transcript is stored.</p>
              <div className="mt-2 flex max-h-64 flex-col gap-2 overflow-y-auto rounded-xl bg-[#faf8ef] p-3 text-[12.5px]">
                {s.transcript!.map((t) => (
                  <div key={t.id}>
                    <span className="font-bold text-[#6f7c3d]">{t.role === "assistant" ? "Interviewer" : "Candidate"}: </span>
                    <span className="whitespace-pre-wrap text-[#33312b]">{t.content}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {s.candidate_stage !== "rejected" && (
            <div className="flex justify-end border-t border-[#e5e2d2] pt-4">
              <button type="button" onClick={onRetake} className="inline-flex items-center gap-2 rounded-full border border-[#6f7c3d] px-5 py-2 text-[13px] font-semibold text-[#454e1e] hover:bg-[#eef0da]">
                <RotateCcw className="size-4" aria-hidden /> Authorise a retake
              </button>
            </div>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}
