"use client";

/* ------------------------------------------------------------------ */
/* Cindy Autonomous AI Recruiter Agent Component                      */
/* Based on Cindy Autonomous Agent architecture:                     */
/* - Self-executing pipeline triage                                   */
/* - Autonomous policy-based candidate advancement                    */
/* - Natural language assessment setup (MCQ/Theory/Question count)   */
/* - Live reasoning telemetry stream & WebSocket broadcast           */
/* ------------------------------------------------------------------ */

import { useEffect, useState, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Bot,
  Play,
  RotateCcw,
  CheckCircle2,
  Terminal,
  Activity,
  Sliders,
  Sparkles,
  ArrowRight,
  ShieldAlert,
  Clock,
  Layers,
  Check,
  Send,
  HelpCircle,
  Settings,
  Zap,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useLive } from "@/lib/live";
import { useDashboard } from "./context";
import { cn } from "@/lib/utils";

interface CindyRunRecord {
  execution_id: string;
  started_at: string;
  completed_at: string;
  actions_count: number;
  actions: {
    type: string;
    candidate_name: string;
    from?: string;
    to?: string;
    reason?: string;
    match?: number;
  }[];
  logs: string[];
  summary: string;
}

export function CindyAgentView() {
  const { toast } = useDashboard();
  const [isRunning, setIsRunning] = useState(false);
  const [autoAdvance, setAutoAdvance] = useState(true);
  const [minScreenMatch, setMinScreenMatch] = useState(75);
  const [minAssessmentScore, setMinAssessmentScore] = useState(70);
  const [logs, setLogs] = useState<string[]>([]);
  const [recentRuns, setRecentRuns] = useState<CindyRunRecord[]>([]);
  const [lastSummary, setLastSummary] = useState<string | null>(null);

  // Natural language chat with Cindy
  const [promptInput, setPromptInput] = useState("");
  const [isChatting, setIsChatting] = useState(false);

  const terminalEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    terminalEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  // Load status and recent runs
  useEffect(() => {
    let ignore = false;
    const load = async () => {
      try {
        const res = await apiFetch("/api/v1/cindy/status");
        if (!ignore && res.ok) {
          const data = await res.json();
          setIsRunning(data.is_running);
          if (data.recent_runs && data.recent_runs.length > 0) {
            setRecentRuns(data.recent_runs);
            if (data.recent_runs[0].summary) {
              setLastSummary(data.recent_runs[0].summary);
            }
            if (data.recent_runs[0].logs) {
              setLogs(data.recent_runs[0].logs);
            }
          }
        }
      } catch {}
    };
    load();
    return () => {
      ignore = true;
    };
  }, []);

  // Progress of a cycle, as the server reports it
  useLive((type, data) => {
    if (type === "cindy:trace" && data?.log) {
      setLogs((prev) => [...prev, data.log]);
    } else if (type === "cindy:completed" && data) {
      setIsRunning(false);
      if (data.summary) setLastSummary(data.summary);
      setRecentRuns((prev) => [data, ...prev.slice(0, 4)]);
    }
  });

  // Trigger autonomous cycle
  const handleTriggerCycle = async () => {
    if (isRunning) return;
    try {
      setIsRunning(true);
      setLogs((prev) => [
        ...prev,
        `[${new Date().toLocaleTimeString()}] [Cindy Agent] Manually triggered by recruiter. Starting pipeline scan...`,
      ]);

      const res = await apiFetch("/api/v1/cindy/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          auto_advance: autoAdvance,
          min_screen_match: minScreenMatch,
          min_assessment_score: minAssessmentScore,
        }),
      });

      if (res.ok) {
        const data = await res.json();
        if (data.summary) {
          setLastSummary(data.summary);
        }
        toast(`Cindy Cycle Completed: ${data.actions_count} pipeline actions autonomously executed.`, {
          tone: "success",
        });
      } else {
        toast("Cindy is currently processing an active pipeline workflow.", {
          tone: "info",
        });
      }
    } catch (e: any) {
      toast(e.message || "Could not complete autonomous cycle.", {
        tone: "error",
      });
    } finally {
      setIsRunning(false);
    }
  };

  // Chat / Command Cindy
  const handleChatSubmit = async (customPrompt?: string) => {
    const text = (customPrompt || promptInput).trim();
    if (!text || isChatting) return;

    const timestamp = new Date().toLocaleTimeString();
    setLogs((prev) => [
      ...prev,
      `[${timestamp}] [Recruiter Prompt] ${text}`,
      `[${timestamp}] [Cindy AI] Processing recruiter instruction...`,
    ]);

    setPromptInput("");
    setIsChatting(true);

    try {
      const res = await apiFetch("/api/v1/cindy/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });

      if (res.ok) {
        const data = await res.json();
        const replyTimestamp = new Date().toLocaleTimeString();
        setLogs((prev) => [
          ...prev,
          `[${replyTimestamp}] [Cindy AI] ${data.reply}`,
        ]);
        if (data.action === "assessment_configured") {
          toast(
            `Assessment Policy Updated: Configured ${data.config?.question_count} questions in ${data.config?.format} format.`,
            { tone: "success" }
          );
        }
      }
    } catch {
      setLogs((prev) => [
        ...prev,
        `[${new Date().toLocaleTimeString()}] [Cindy AI] Could not reach reasoning engine.`,
      ]);
    } finally {
      setIsChatting(false);
    }
  };

  return (
    <div className="flex flex-col gap-8 pb-12">
      {/* Top Banner */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5e2d2] pb-6">
        <div>
          <div className="flex items-center gap-2">
            <span className="grid size-9 place-items-center rounded-xl bg-[#eef0da] text-[#6f7c3d]">
              <Bot className="size-5" />
            </span>
            <span className="text-[12px] font-semibold uppercase tracking-[0.14em] text-[#6f7c3d]">
              Autonomous Agent Core (Cindy-Main Pattern)
            </span>
          </div>
          <h2 className="mt-2 font-serif-display text-[28px] leading-tight text-[#1d1b15] sm:text-[32px]">
            Cindy AI Recruiter
          </h2>
          <p className="mt-1 text-[14px] text-[#716d63]">
            Self-directing recruitment agent that autonomously screens resumes, configures questions, and advances top talent.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            disabled={isRunning}
            onClick={handleTriggerCycle}
            className={cn(
              "inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-[13.5px] font-semibold text-white shadow-sm transition-all",
              isRunning
                ? "bg-[#6f7c3d]/60 cursor-not-allowed"
                : "bg-[#6f7c3d] hover:bg-[#5a662f] active:scale-95"
            )}
          >
            {isRunning ? (
              <>
                <RotateCcw className="size-4 animate-spin" />
                Executing Pipeline Triage...
              </>
            ) : (
              <>
                <Play className="size-4" />
                Trigger Autonomous Cycle
              </>
            )}
          </button>
        </div>
      </div>

      {/* Controls on the left, activity log and chat on the right */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Left Column: Autonomous Policy Settings */}
        <div className="flex flex-col gap-6">
          <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
            <div className="flex items-center justify-between pb-4 border-b border-[#eeece1]">
              <div className="flex items-center gap-2 text-[13px] font-semibold text-[#1d1b15]">
                <Sliders className="size-4 text-[#6f7c3d]" />
                Automation rules
              </div>
              <span className="rounded-full bg-[#eef0da] px-2.5 py-0.5 text-[11px] font-semibold text-[#5a662f]">
                Active
              </span>
            </div>

            <div className="mt-5 space-y-5">
              {/* Auto-Advance Toggle */}
              <div className="flex items-start justify-between gap-4">
                <div>
                  <span className="text-[13px] font-medium text-[#1d1b15] block">
                    Automatic Stage Progression
                  </span>
                  <span className="text-[12px] text-[#8a8578] block">
                    Auto-advance candidates passing threshold without requiring manual clicks.
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setAutoAdvance(!autoAdvance)}
                  className={cn(
                    "relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none",
                    autoAdvance ? "bg-[#6f7c3d]" : "bg-[#eeece1]"
                  )}
                >
                  <span
                    className={cn(
                      "pointer-events-none inline-block size-5 transform rounded-full bg-white shadow-sm ring-0 transition duration-200 ease-in-out",
                      autoAdvance ? "translate-x-5" : "translate-x-0"
                    )}
                  />
                </button>
              </div>

              {/* Resume Match Threshold Slider */}
              <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[13px] font-medium text-[#1d1b15]">
                    Resume Screen Match Min
                  </span>
                  <span className="text-[13px] font-bold text-[#6f7c3d] font-mono">
                    {minScreenMatch}%
                  </span>
                </div>
                <input
                  type="range"
                  min={60}
                  max={95}
                  step={5}
                  value={minScreenMatch}
                  onChange={(e) => setMinScreenMatch(Number(e.target.value))}
                  className="w-full accent-[#6f7c3d]"
                />
                <span className="mt-1 block text-[11px] text-[#8a8578]">
                  Candidates at or above {minScreenMatch}% move on to the assessment stage.
                </span>
              </div>

              {/* Assessment Score Threshold Slider */}
              <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[13px] font-medium text-[#1d1b15]">
                    Assessment Score Min
                  </span>
                  <span className="text-[13px] font-bold text-[#6f7c3d] font-mono">
                    {minAssessmentScore}/100
                  </span>
                </div>
                <input
                  type="range"
                  min={50}
                  max={90}
                  step={5}
                  value={minAssessmentScore}
                  onChange={(e) => setMinAssessmentScore(Number(e.target.value))}
                  className="w-full accent-[#6f7c3d]"
                />
                <span className="mt-1 block text-[11px] text-[#8a8578]">
                  Candidates scoring ≥ {minAssessmentScore} auto-advance to AI Technical Interview.
                </span>
              </div>
            </div>
          </div>

          {/* Quick Prompts to Cindy */}
          <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
            <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
              <Sparkles className="size-4" />
              Recruiter Quick Commands
            </div>
            <p className="mt-1 text-[12.5px] text-[#716d63]">
              Click a preset or type below to configure the assessment round.
            </p>

            <div className="mt-3 flex flex-col gap-2">
              {[
                "Set 10 questions in Hybrid format (MCQ + Theory + Code)",
                "Set 5 questions in MCQ format for quick screening",
                "Set 15 questions in Theory and System Design format",
                "Set 20 questions in coding format",
              ].map((cmd, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => handleChatSubmit(cmd)}
                  className="rounded-xl border border-[#e5e2d2] bg-[#faf8ef] px-3 py-2 text-left text-[12px] text-[#55524a] hover:bg-[#eef0da]/60 hover:text-[#1d1b15] transition-colors"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <Zap className="size-3.5 text-[#6f7c3d] shrink-0" />
                    <span>{cmd}</span>
                  </span>
                </button>
              ))}
            </div>
          </div>

          {/* Last Run Summary Card */}
          {lastSummary && (
            <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
              <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                <Activity className="size-4" />
                Latest Cycle Synthesis
              </div>
              <p className="mt-3 text-[13.5px] leading-relaxed text-[#55524a]">
                {lastSummary}
              </p>
            </div>
          )}
        </div>

        {/* Activity log and chat */}
        <div className="lg:col-span-2 flex flex-col gap-6">
          <div className="flex flex-col flex-1 overflow-hidden rounded-3xl border border-[#1d1b15] bg-[#1d1b15] shadow-lg">
            {/* Terminal Header */}
            <div className="flex items-center justify-between bg-[#15130f] px-5 py-3 border-b border-white/10">
              <div className="flex items-center gap-2">
                <span className="size-3 rounded-full bg-[#ef4444]" />
                <span className="size-3 rounded-full bg-[#f59e0b]" />
                <span className="size-3 rounded-full bg-[#10b981]" />
                <span className="ml-2 font-mono text-[12px] text-[#a8a29e]">
                  cindy-agent://live-execution-trace
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className={cn(
                  "size-2 rounded-full",
                  isRunning ? "bg-[#10b981] animate-ping" : "bg-[#6f7c3d]"
                )} />
                <span className="font-mono text-[11px] text-[#dde0b8]">
                  {isRunning ? "AUTONOMOUS AGENT ACTIVE" : "IDLE / LISTENING"}
                </span>
              </div>
            </div>

            {/* Terminal Body */}
            <div className="p-5 font-mono text-[12.5px] text-[#f4f2ea] space-y-2 max-h-[460px] overflow-y-auto nota-scroll">
              {logs.length === 0 ? (
                <div className="py-12 text-center text-[#8a8578]">
                  <Terminal className="mx-auto size-8 mb-2 opacity-50" />
                  <p>No active traces yet. Tell Cindy to configure questions or click &quot;Trigger Autonomous Cycle&quot;.</p>
                </div>
              ) : (
                logs.map((logLine, idx) => (
                  <div key={idx} className="leading-relaxed">
                    <span className="text-[#dde0b8]">{logLine}</span>
                  </div>
                ))
              )}
              <div ref={terminalEndRef} />
            </div>

            {/* Terminal Prompt Bar (Talk to Cindy directly) */}
            <div className="bg-[#15130f] p-3 border-t border-white/10">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleChatSubmit();
                }}
                className="flex items-center gap-2"
              >
                <input
                  type="text"
                  value={promptInput}
                  onChange={(e) => setPromptInput(e.target.value)}
                  placeholder="Tell Cindy: 'Set 10 questions in MCQ and Theory format'..."
                  className="flex-1 bg-white/5 border border-white/15 rounded-xl px-4 py-2 font-mono text-[12.5px] text-[#f4f2ea] placeholder:text-[#8a8578] focus:outline-none focus:border-[#6f7c3d]"
                />
                <button
                  type="submit"
                  disabled={isChatting || !promptInput.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#6f7c3d] px-4 py-2 text-[12.5px] font-semibold text-white hover:bg-[#5a662f] disabled:opacity-40 transition-colors"
                >
                  <Send className="size-3.5" />
                  Send
                </button>
              </form>
            </div>
          </div>

          {/* Recent Runs History */}
          {recentRuns.length > 0 && (
            <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
              <h3 className="font-serif text-[18px] text-[#1d1b15] mb-4">Recent Autonomous Executions</h3>
              <div className="flex flex-col gap-3">
                {recentRuns.slice(0, 3).map((run) => (
                  <div
                    key={run.execution_id}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-2xl border border-[#eeece1] bg-[#faf8ef] p-4 text-[13px]"
                  >
                    <div>
                      <span className="font-semibold text-[#1d1b15] block">
                        {run.execution_id}
                      </span>
                      <span className="text-[12px] text-[#8a8578]">
                        Actions Executed: {run.actions_count} · {run.started_at ? new Date(run.started_at).toLocaleTimeString() : "Recent"}
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-1 text-[12px] font-medium text-[#6f7c3d]">
                      <CheckCircle2 className="size-3.5" /> Success
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
