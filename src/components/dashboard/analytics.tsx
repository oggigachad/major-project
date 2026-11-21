"use client";

/* ------------------------------------------------------------------ */
/* Analytics — Recruitment pipeline velocity, funnel & intelligence    */
/* ------------------------------------------------------------------ */

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  BarChart3,
  TrendingUp,
  Clock,
  Award,
  Users,
  Briefcase,
  Layers,
  ArrowRight,
  Sparkles,
  RefreshCw,
  Zap,
  Download,
  Sliders,
  Scale,
  Check,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";
import { useLive } from "@/lib/live";
import { ScoreRing } from "./charts";

interface AnalyticsData {
  kpis: {
    total_applicants: number;
    active_jobs: number;
    avg_match_rate: number;
    avg_interview_score: number;
    time_to_hire_days: number;
    interview_completion_rate: number;
    pass_through_rate: number;
  };
  funnel: Array<{ stage: string; count: number; rate: number }>;
  stage_counts: Record<string, number>;
  top_skills: Array<{ skill: string; count: number }>;
  total_interviews: number;
}

export function Analytics() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [weights, setWeights] = useState({ screening: 40, assessment: 35, interview: 25 });
  const [simCandidates, setSimCandidates] = useState<any[]>([]);
  const [savedSuccess, setSavedSuccess] = useState(false);

  const fetchCandidates = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/candidates?scope=company&limit=8&sort=composite");
      if (res.ok) {
        const json = await res.json();
        setSimCandidates(json.candidates || []);
      }
    } catch {}
  }, []);

  useEffect(() => {
    queueMicrotask(() => void fetchCandidates());
  }, [fetchCandidates]);

  const fetchAnalytics = useCallback(async (showLoading = true) => {
    try {
      if (showLoading) setLoading(true);
      const res = await apiFetch("/api/v1/analytics/overview");
      if (res.ok) {
        const json = await res.json();
        setData(json);
      }
    } catch {
      // Handled gracefully
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => void fetchAnalytics(false));
  }, [fetchAnalytics]);

  useLive((type) => {
    if (
      type.startsWith("candidate:") ||
      type.startsWith("assessment:") ||
      type.startsWith("interview:") ||
      type.startsWith("job:") ||
      type === "stats:updated"
    ) {
      void fetchAnalytics(false);
    }
  });

  const kpis = data?.kpis || {
    total_applicants: 0,
    active_jobs: 0,
    avg_match_rate: 0,
    avg_interview_score: 0,
    time_to_hire_days: 0,
    interview_completion_rate: 0,
    pass_through_rate: 0,
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5e2d2] pb-6">
        <div>
          <div className="flex items-center gap-2">
            <span className="grid size-9 place-items-center rounded-xl bg-[#eef0da] text-[#4d5726]">
              <BarChart3 className="size-5" />
            </span>
            <span className="text-[12px] font-semibold uppercase tracking-[0.14em] text-[#4d5726]">
              Pipeline Intelligence
            </span>
          </div>
          <h2 className="mt-2 font-serif-display text-[28px] leading-tight text-[#1d1b15] sm:text-[32px]">
            Hiring Analytics & Velocity
          </h2>
          <p className="mt-1 text-[14px] text-[#59554c]">
            Pipeline metrics, stage conversion, assessment outcomes and skill trends, from your current candidates.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <a
            href="/api/v1/analytics/export.csv"
            download
            className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-4 py-2 text-[13px] font-medium text-[#55524a] shadow-sm transition-colors hover:bg-[#faf8ef]"
          >
            <Download className="size-3.5" />
            Export CSV
          </a>
          <button
            type="button"
            onClick={() => fetchAnalytics(true)}
            className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-4 py-2 text-[13px] font-medium text-[#55524a] shadow-sm transition-colors hover:bg-[#faf8ef]"
          >
            <RefreshCw className={cn("size-3.5", loading && "animate-spin")} />
            Refresh Metrics
          </button>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-[#59554c]">Total Applicants</span>
            <span className="grid size-8 place-items-center rounded-lg bg-[#faf8ef] text-[#4d5726]">
              <Users className="size-4" />
            </span>
          </div>
          <div className="mt-3 text-[32px] font-bold tracking-tight text-[#1d1b15]">{kpis.total_applicants}</div>
          <p className="mt-1 text-[12px] text-[#5c584f]">Active across all roles</p>
        </div>

        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-[#59554c]">Time to Hire</span>
            <span className="grid size-8 place-items-center rounded-lg bg-[#faf8ef] text-[#4d5726]">
              <Clock className="size-4" />
            </span>
          </div>
          <div className="mt-3 text-[32px] font-bold tracking-tight text-[#1d1b15]">
            {kpis.time_to_hire_days > 0 ? `${kpis.time_to_hire_days}d` : "—"}
          </div>
          <p className="mt-1 text-[12px] text-[#5c584f]">Application to offer average</p>
        </div>

        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-[#59554c]">Avg Match Score</span>
            <span className="grid size-8 place-items-center rounded-lg bg-[#faf8ef] text-[#4d5726]">
              <Award className="size-4" />
            </span>
          </div>
          <div className="mt-3 text-[32px] font-bold tracking-tight text-[#1d1b15]">
            {kpis.avg_match_rate > 0 ? `${kpis.avg_match_rate}%` : "—"}
          </div>
          <p className="mt-1 text-[12px] text-[#5c584f]">AI resume semantic alignment</p>
        </div>

        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-[#59554c]">Interview Pass Rate</span>
            <span className="grid size-8 place-items-center rounded-lg bg-[#eef3db] text-[#4d5724]">
              <TrendingUp className="size-4" />
            </span>
          </div>
          <div className="mt-3 text-[32px] font-bold tracking-tight text-[#1d1b15]">
            {kpis.pass_through_rate > 0 ? `${kpis.pass_through_rate}%` : "—"}
          </div>
          <p className="mt-1 text-[12px] text-[#5c584f]">Interview to offer conversion</p>
        </div>
      </div>

      {/* Funnel and Conversion Section */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recruitment Funnel */}
        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm lg:col-span-2">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-serif-display text-[20px] text-[#1d1b15]">Stage Conversion Funnel</h3>
              <p className="text-[12.5px] text-[#5c584f]">Candidate progression across pipeline milestones</p>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#eef0da] px-3 py-1 text-[12px] font-semibold text-[#5a662f]">
              <Zap className="size-3" /> Live
            </span>
          </div>

          <div className="mt-6 flex flex-col gap-3">
            {(data?.funnel || [
              { stage: "Screening", count: 0, rate: 100 },
              { stage: "Assessment", count: 0, rate: 0 },
              { stage: "Interview", count: 0, rate: 0 },
              { stage: "Offer", count: 0, rate: 0 },
              { stage: "Hired", count: 0, rate: 0 },
            ]).map((step, idx) => {
              const maxCount = Math.max(1, ...(data?.funnel || []).map((f) => f.count));
              const widthPct = Math.max(8, Math.round((step.count / maxCount) * 100));

              return (
                <div key={step.stage} className="flex flex-col gap-1.5">
                  <div className="flex items-center justify-between text-[13px]">
                    <span className="font-medium text-[#1d1b15]">{step.stage}</span>
                    <div className="flex items-center gap-3">
                      <span className="font-bold text-[#1d1b15]">{step.count} candidates</span>
                      <span className="rounded-md bg-[#faf8ef] px-2 py-0.5 font-mono text-[11px] text-[#5c584f]">
                        {step.rate}%
                      </span>
                    </div>
                  </div>
                  <div className="h-3 w-full rounded-full bg-[#faf8ef] overflow-hidden">
                    <div
                      className={cn(
                        "h-full rounded-full transition-all duration-700",
                        idx === 0
                          ? "bg-[#58632e]"
                          : idx === 1
                          ? "bg-[#808e48]"
                          : idx === 2
                          ? "bg-[#91a052]"
                          : idx === 3
                          ? "bg-[#a3b25d]"
                          : "bg-[#b5c468]"
                      )}
                      style={{ width: `${step.count === 0 ? 3 : widthPct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Top In-Demand Skills */}
        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="font-serif-display text-[20px] text-[#1d1b15]">Top Skills in Demand</h3>
            <Sparkles className="size-4 text-[#4d5726]" />
          </div>
          <p className="mt-0.5 text-[12.5px] text-[#5c584f]">Frequency across matched resumes</p>

          <div className="mt-5 flex flex-col gap-2.5">
            {(data?.top_skills || []).length === 0 ? (
              <div className="grid place-items-center py-10 text-center text-[13px] text-[#5c584f]">
                No skills extracted yet. Skills appear as candidates are screened.
              </div>
            ) : (
              data?.top_skills.map((s) => (
                <div
                  key={s.skill}
                  className="flex items-center justify-between rounded-xl border border-[#eeece1] bg-[#faf8ef] px-3.5 py-2"
                >
                  <span className="text-[13px] font-medium text-[#1d1b15]">{s.skill}</span>
                  <span className="rounded-full bg-white px-2 py-0.5 font-semibold text-[11.5px] text-[#4d5726] shadow-2xs">
                    {s.count} candidates
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Interactive Weight Tuning Simulation Sandbox (FR-5.7) */}
      <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#eeece1] pb-4">
          <div className="flex items-center gap-3">
            <span className="grid size-9 place-items-center rounded-xl bg-[#eef0da] text-[#4d5726]">
              <Scale className="size-5" />
            </span>
            <div>
              <h3 className="font-serif-display text-[20px] text-[#1d1b15]">
                Live Weight Tuning Simulation Sandbox
              </h3>
              <p className="text-[12.5px] text-[#5c584f]">
                Adjust signal weights dynamically to preview simulated composite scores across your pipeline without altering job definitions.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setWeights({ screening: 40, assessment: 35, interview: 25 })}
              className="rounded-full border border-[#e5e2d2] bg-[#faf8ef] px-3 py-1.5 text-[12px] font-medium text-[#59554c] hover:bg-[#eeece1]"
            >
              Reset Defaults
            </button>
            <button
              type="button"
              onClick={() => {
                setSavedSuccess(true);
                setTimeout(() => setSavedSuccess(false), 2500);
              }}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#58632e] px-4 py-1.5 text-[12px] font-semibold text-white shadow-sm hover:bg-[#5f6b34]"
            >
              {savedSuccess ? <Check className="size-3.5" /> : <Sliders className="size-3.5" />}
              {savedSuccess ? "Simulation Active" : "Apply as Active"}
            </button>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-6 md:grid-cols-3">
          {/* Screening Slider */}
          <div className="flex flex-col gap-2 rounded-xl border border-[#eeece1] bg-[#faf8ef] p-4">
            <div className="flex items-center justify-between">
              <label htmlFor="weight-screening-slider" className="text-[13px] font-semibold text-[#1d1b15]">
                Resume Screening
              </label>
              <span className="rounded-md bg-white px-2 py-0.5 font-mono text-[12px] font-bold text-[#4d5726] shadow-2xs">
                {weights.screening}%
              </span>
            </div>
            <input
              id="weight-screening-slider"
              aria-label="Resume Screening weight"
              type="range"
              min="0"
              max="100"
              step="5"
              value={weights.screening}
              onChange={(e) => setWeights({ ...weights, screening: Number(e.target.value) })}
              className="h-1.5 w-full accent-[#6f7c3d]"
            />
            <span className="text-[11px] text-[#5c584f]">Semantic vector & qualification gap score</span>
          </div>

          {/* Assessment Slider */}
          <div className="flex flex-col gap-2 rounded-xl border border-[#eeece1] bg-[#faf8ef] p-4">
            <div className="flex items-center justify-between">
              <label htmlFor="weight-assessment-slider" className="text-[13px] font-semibold text-[#1d1b15]">
                Technical Assessment
              </label>
              <span className="rounded-md bg-white px-2 py-0.5 font-mono text-[12px] font-bold text-[#4d5726] shadow-2xs">
                {weights.assessment}%
              </span>
            </div>
            <input
              id="weight-assessment-slider"
              aria-label="Technical Assessment weight"
              type="range"
              min="0"
              max="100"
              step="5"
              value={weights.assessment}
              onChange={(e) => setWeights({ ...weights, assessment: Number(e.target.value) })}
              className="h-1.5 w-full accent-[#6f7c3d]"
            />
            <span className="text-[11px] text-[#5c584f]">MCQ, theory & sandbox coding execution</span>
          </div>

          {/* AI Interview Slider */}
          <div className="flex flex-col gap-2 rounded-xl border border-[#eeece1] bg-[#faf8ef] p-4">
            <div className="flex items-center justify-between">
              <label htmlFor="weight-interview-slider" className="text-[13px] font-semibold text-[#1d1b15]">
                AI Interview
              </label>
              <span className="rounded-md bg-white px-2 py-0.5 font-mono text-[12px] font-bold text-[#4d5726] shadow-2xs">
                {weights.interview}%
              </span>
            </div>
            <input
              id="weight-interview-slider"
              aria-label="AI Interview weight"
              type="range"
              min="0"
              max="100"
              step="5"
              value={weights.interview}
              onChange={(e) => setWeights({ ...weights, interview: Number(e.target.value) })}
              className="h-1.5 w-full accent-[#6f7c3d]"
            />
            <span className="text-[11px] text-[#5c584f]">Conversational rubric & communication depth</span>
          </div>
        </div>

        {/* Live Recalculated Ranking Table */}
        <div className="mt-6 overflow-hidden rounded-xl border border-[#eeece1] bg-white">
          <div className="flex items-center justify-between border-b border-[#eeece1] bg-[#faf8ef] px-4 py-2.5 text-[12px] font-semibold text-[#59554c]">
            <span>Candidate Simulated Leaderboard</span>
            <span className="font-mono text-[11px]">Normalized Weight Sum: {weights.screening + weights.assessment + weights.interview}%</span>
          </div>
          {simCandidates.length === 0 ? (
            <div className="py-8 text-center text-[13px] text-[#5c584f]">
              No candidate applications found to simulate. Candidates will populate here automatically.
            </div>
          ) : (
            <div className="divide-y divide-[#f2efe4]">
              {simCandidates
                .map((c) => {
                  const r = c.scores?.resume || c.match || 0;
                  const a = c.scores?.assessment || 0;
                  const i = c.scores?.interview || 0;
                  const totalW = weights.screening + weights.assessment + weights.interview || 1;
                  const simScore = Math.round((r * weights.screening + a * weights.assessment + i * weights.interview) / totalW);
                  const originalScore = c.composite || c.match || 0;
                  const delta = simScore - originalScore;
                  return { ...c, simScore, originalScore, delta };
                })
                .sort((a, b) => b.simScore - a.simScore)
                .map((cand, idx) => (
                  <div key={cand.id || idx} className="flex items-center justify-between px-4 py-3 text-[13px]">
                    <div className="flex items-center gap-3">
                      <span className="grid size-6 place-items-center rounded-full bg-[#f4f3ec] text-[11px] font-bold text-[#59554c]">
                        #{idx + 1}
                      </span>
                      <div>
                        <p className="font-semibold text-[#1d1b15]">{cand.name}</p>
                        <p className="text-[11.5px] text-[#5c584f]">{cand.role} · Stage: {cand.stage}</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-6">
                      <div className="text-right">
                        <span className="text-[11px] text-[#5c584f]">Original</span>
                        <p className="font-mono text-[12px] text-[#59554c]">{cand.originalScore}%</p>
                      </div>
                      <div className="text-right">
                        <span className="text-[11px] font-medium text-[#4d5726]">Simulated</span>
                        <p className="font-mono text-[14px] font-bold text-[#1d1b15]">{cand.simScore}%</p>
                      </div>
                      <span
                        className={cn(
                          "min-w-[50px] rounded-md px-2 py-0.5 text-center font-mono text-[11px] font-semibold",
                          cand.delta > 0
                            ? "bg-[#eaf3d9] text-[#4f7823]"
                            : cand.delta < 0
                            ? "bg-[#fbe9e7] text-[#c62828]"
                            : "bg-[#f4f3ec] text-[#5c584f]"
                        )}
                      >
                        {cand.delta > 0 ? `+${cand.delta}%` : cand.delta < 0 ? `${cand.delta}%` : "0%"}
                      </span>
                    </div>
                  </div>
                ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
