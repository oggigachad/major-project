"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal — Assessments Tab                                 */
/* ------------------------------------------------------------------ */

import Link from "next/link";
import {
  Code2,
  Clock,
  ShieldCheck,
  Camera,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  Monitor,
  HelpCircle,
  FileCheck,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { PortalProfile } from "./types";

export function AssessmentsTab({ profile }: { profile: PortalProfile | null }) {
  const candidate = profile?.candidate;
  const assessment = profile?.assessment;
  const assessmentId = profile?.assessment_id || assessment?.assessment_id;
  const status = profile?.assessment_status || assessment?.status;

  const isAssigned = Boolean(assessmentId);
  const isCompleted = status === "COMPLETED";
  const isInProgress = status === "IN_PROGRESS";
  const score = assessment?.total_score ?? assessment?.score ?? candidate?.scores.assessment ?? 0;

  return (
    <div className="flex flex-col gap-8">
      {/* Assessment Header Card */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3.5">
            <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-[#f4f2ea] text-[#6f7c3d]">
              <Code2 className="size-6" />
            </span>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
                  Technical Skill Assessment
                </h2>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase",
                    isCompleted
                      ? "bg-[#dde0b8] text-[#454e1e]"
                      : isInProgress
                      ? "bg-[#6f7c3d] text-white"
                      : isAssigned
                      ? "bg-[#fbeeed] text-[#932724]"
                      : "bg-[#eeece1] text-[#6b665b]"
                  )}
                >
                  {isCompleted
                    ? "Completed"
                    : isInProgress
                    ? "In Progress"
                    : isAssigned
                    ? "Scheduled"
                    : "Not scheduled yet"}
                </span>
              </div>
              <p className="mt-1 text-[14px] text-[#55524a]">
                Role: <strong className="font-medium text-[#1d1b15]">{candidate?.role || "Software Engineer"}</strong>
              </p>
            </div>
          </div>

          {isAssigned && !isCompleted && (
            <Link
              href={`/assessment/${assessmentId}`}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[13px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
            >
              {isInProgress ? "Resume Assessment" : "Start Assessment"}
              <ArrowRight className="size-4" />
            </Link>
          )}
        </div>

        {!isAssigned && (
          <div className="mt-6 flex items-start gap-3 rounded-2xl border border-dashed border-[#d9d5c3] bg-[#faf8ef] p-4 text-[13.5px] text-[#55524a]">
            <AlertCircle className="size-5 shrink-0 text-[#6b665b]" />
            <p>
              Your recruiter will issue this evaluation round once your resume is approved.
            </p>
          </div>
        )}

        {/* Status specs banner if assigned */}
        {isAssigned && (
          <div className="mt-6 grid grid-cols-2 gap-3 border-t border-[#e5e2d2] pt-6 sm:grid-cols-4">
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <Clock className="size-3.5" /> Duration
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                {assessment?.time_limit_minutes || 60} Minutes
              </p>
            </div>

            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <ShieldCheck className="size-3.5" /> Proctoring
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                AI Monitored
              </p>
            </div>

            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <Code2 className="size-3.5" /> Evaluation
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                {assessment?.format || "Code & MCQ"}
              </p>
            </div>

            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <FileCheck className="size-3.5" /> Result
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                {isCompleted ? `${score}/100` : "Pending"}
              </p>
            </div>
          </div>
        )}
      </section>

      {/* Completed Result Card if test was taken */}
      {isCompleted && (
        <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
          <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
            <CheckCircle2 className="size-4" /> Assessment Scorecard
          </div>
          <h3 className="mt-2 font-serif-display text-[22px] text-[#1d1b15]">
            Challenge Submitted Successfully
          </h3>
          <p className="mt-1 text-[14px] text-[#55524a]">
            Your solutions and test cases have been executed and verified in our code execution sandbox.
          </p>

          <div className="mt-6 flex flex-wrap items-center gap-6 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-6">
            <div>
              <p className="text-[12px] font-semibold uppercase tracking-wider text-[#6b665b]">
                Total Assessment Score
              </p>
              <p className="font-serif-display text-[36px] font-bold text-[#6f7c3d]">
                {score} <span className="text-[18px] font-normal text-[#6b665b]">/ 100</span>
              </p>
            </div>
            <div className="h-12 w-px bg-[#e5e2d2] hidden sm:block" />
            <div className="max-w-md text-[13px] text-[#55524a]">
              The recruitment team has received your code execution report, proctoring log, and test case pass rate.
            </div>
          </div>
        </section>
      )}

      {/* Environment Readiness Checklist */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h3 className="font-serif-display text-[20px] text-[#1d1b15]">
          Assessment Environment Checklist
        </h3>
        <p className="mt-1 text-[13.5px] text-[#6b665b]">
          Review these prerequisites before opening your evaluation round.
        </p>

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <Camera className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Webcam Verification</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                Allow browser camera permissions. AI proctoring validates face visibility periodically.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <Monitor className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Full Screen Requirement</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                The test takes place in full-screen mode. Switching tabs or windows triggers a violation counter.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <ShieldCheck className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Sandboxed Execution</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                Write, compile, and run Python, JavaScript, and Java code against hidden test fixtures.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <Clock className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Auto-Save & Timer</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                Code and answers auto-save every 30 seconds. The test auto-submits once time expires.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* When not assigned yet */}
      {!isAssigned && (
        <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-8 text-center shadow-sm">
          <HelpCircle className="mx-auto size-10 text-[#6b665b]" />
          <h3 className="mt-3 font-serif-display text-[20px] text-[#1d1b15]">
            No Assessment Assigned Yet
          </h3>
          <p className="mx-auto mt-2 max-w-md text-[13.5px] text-[#55524a]">
            Once your recruiter completes initial resume screening, an invitation link will appear here with instructions and time limit details.
          </p>
        </section>
      )}
    </div>
  );
}

