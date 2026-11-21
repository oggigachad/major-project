"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal — Overview Tab                                     */
/* ------------------------------------------------------------------ */

import { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Award,
  CalendarClock,
  Check,
  CheckCircle2,
  Code2,
  FileText,
  Sparkles,
  XCircle,
  Briefcase,
  AlertCircle,
  Clock,
} from "lucide-react";
import { ScoreRing } from "@/components/dashboard/charts";
import { cn } from "@/lib/utils";
import type { PortalProfile, PortalTab } from "./types";

const STAGES = [
  { key: "screening", label: "Resume screening" },
  { key: "assessment", label: "Assessment" },
  { key: "interview", label: "Interview" },
  { key: "offer", label: "Final review" },
];

const stageIndex = (stage: string) => {
  switch (stage) {
    case "hired":
      return 4;
    case "offer":
      return 3;
    case "interview":
      return 2;
    case "assessment":
      return 1;
    default:
      return 0;
  }
};

export function OverviewTab({
  profile,
  onTabChange,
  onWithdraw,
  withdrawing,
}: {
  profile: PortalProfile | null;
  onTabChange: (tab: PortalTab) => void;
  onWithdraw: () => Promise<void>;
  withdrawing: boolean;
}) {
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);

  const candidate = profile?.candidate;
  const user = profile?.user;
  const assessmentId = profile?.assessment_id;
  const assessmentStatus = profile?.assessment_status;
  const interviewSessionId = profile?.interview_session_id;
  const interviewStatus = profile?.interview_status;

  const rejected = candidate?.stage === "rejected";
  const withdrawn = Boolean(candidate?.withdrawn);
  const current = candidate ? stageIndex(candidate.stage) : 0;

  const hasAssessment = Boolean(assessmentId);
  const isAssessmentPending = hasAssessment && assessmentStatus !== "COMPLETED" && !rejected;
  const hasInterview = Boolean(interviewSessionId);
  const isInterviewPending = hasInterview && interviewStatus !== "COMPLETED" && !rejected;

  if (!candidate) {
    return (
      <div className="flex flex-col gap-6">
        <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-8 shadow-sm">
          <span className="grid size-12 place-items-center rounded-2xl bg-[#f4f2ea] text-[#6f7c3d]">
            <Briefcase className="size-6" aria-hidden />
          </span>
          <h2 className="mt-4 font-serif-display text-[26px]">Welcome, {user?.name || "Applicant"}!</h2>
          <p className="mt-2 max-w-xl text-[14.5px] leading-relaxed text-[#55524a]">
            You have not submitted an active job application yet. Explore our open positions to get started with your technical evaluation.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => onTabChange("jobs")}
              className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-5 py-2.5 text-[13px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
            >
              Explore Open Roles <ArrowRight className="size-4" />
            </button>
            <button
              type="button"
              onClick={() => onTabChange("profile")}
              className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-5 py-2.5 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]"
            >
              Complete Profile & Skills
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-8">
      {/* Hero Greeting & Profile Match Card */}
      <section className="flex flex-col items-start justify-between gap-6 rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:flex-row sm:items-center sm:p-8">
        <div>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-3 py-0.5 text-[11px] font-semibold",
              rejected
                ? "border border-[#f5c7c5] bg-[#fbeeed] text-[#932724]"
                : "bg-[#dde0b8] text-[#454e1e]"
            )}
          >
            <span
              className={cn(
                "size-1.5 rounded-full",
                rejected ? "bg-[#932724]" : "bg-[#454e1e]"
              )}
            />
            {withdrawn
              ? "Withdrawn"
              : rejected
              ? "Application closed"
              : isAssessmentPending
              ? "Action Required: Assessment Ready"
              : isInterviewPending
              ? "Action Required: Interview Ready"
              : "Active Application · In Review"}
          </span>

          <h2 className="mt-3 font-serif-display text-[28px] text-[#1d1b15]">
            Hello, {candidate.name}
          </h2>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[14.5px] text-[#55524a]">
            <span>Applying for <strong className="font-semibold text-[#1d1b15]">{candidate.role}</strong></span>
            {candidate.companyName && (
              <span className="inline-flex items-center gap-1 rounded-md bg-[#eeece1] px-2.5 py-0.5 text-[11px] font-semibold text-[#454e1e]">
                {candidate.companyName}
                {candidate.companyId && (
                  <span className="font-mono text-[9.5px] text-[#6b5d21]">({candidate.companyId})</span>
                )}
              </span>
            )}
            <span>· Applied {candidate.appliedAt}</span>
          </div>
          <p className="mt-0.5 text-[12.5px] text-[#8a8578]">{candidate.email}</p>
        </div>

        {candidate.scores.resume > 0 ? (
          <div className="flex items-center gap-4 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <ScoreRing value={candidate.match || candidate.scores.resume} size={56} stroke={4.5} />
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#8a8578]">
                Role Match
              </p>
              <p className="font-serif-display text-[22px] font-bold text-[#1d1b15]">
                {candidate.match || candidate.scores.resume}%
              </p>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-3 rounded-2xl border border-dashed border-[#d9d5c3] bg-[#faf8ef] px-4 py-3">
            <span className="grid size-10 place-items-center rounded-xl bg-[#eeece1] text-[#a15b48]">
              <FileText className="size-5" />
            </span>
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wider text-[#a15b48]">Awaiting Resume</p>
              <p className="text-[12px] text-[#8a8578]">Upload in Profile tab to begin automated AI screening</p>
            </div>
          </div>
        )}
      </section>

      {/* Primary Action Card Banner (If Assessment or Interview is Pending) */}
      {isAssessmentPending && (
        <section className="rounded-3xl border-2 border-[#6f7c3d] bg-[#fffdf7] p-6 shadow-md ring-4 ring-[#dde0b8]/40 sm:p-7">
          <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3.5">
              <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-[#eeece1] text-[#6f7c3d]">
                <Code2 className="size-6" />
              </span>
              <div>
                <span className="rounded-full bg-[#dde0b8] px-2.5 py-0.5 text-[11px] font-bold text-[#454e1e]">
                  STAGE 2: TECHNICAL ASSESSMENT
                </span>
                <h3 className="mt-1 font-serif-display text-[20px] font-semibold text-[#1d1b15]">
                  Your assessment is ready to take
                </h3>
                <p className="mt-1 text-[13.5px] text-[#55524a]">
                  Proctored technical challenge for {candidate.role}. Please ensure your camera and quiet environment are prepared.
                </p>
              </div>
            </div>
            <Link
              href={`/assessment/${assessmentId}`}
              className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[13px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
            >
              {assessmentStatus === "IN_PROGRESS" ? "Resume assessment" : "Start assessment"}
              <ArrowRight className="size-4" />
            </Link>
          </div>
        </section>
      )}

      {isInterviewPending && !isAssessmentPending && (
        <section className="rounded-3xl border-2 border-[#6f7c3d] bg-[#fffdf7] p-6 shadow-md ring-4 ring-[#dde0b8]/40 sm:p-7">
          <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3.5">
              <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-[#eeece1] text-[#6f7c3d]">
                <CalendarClock className="size-6" />
              </span>
              <div>
                <span className="rounded-full bg-[#dde0b8] px-2.5 py-0.5 text-[11px] font-bold text-[#454e1e]">
                  STAGE 3: AI CONVERSATIONAL INTERVIEW
                </span>
                <h3 className="mt-1 font-serif-display text-[20px] font-semibold text-[#1d1b15]">
                  Your AI interview is ready
                </h3>
                <p className="mt-1 text-[13.5px] text-[#55524a]">
                  Interactive AI-driven interview for {candidate.role}. Speak clearly or type your structured answers.
                </p>
              </div>
            </div>
            <Link
              href={`/interview/${interviewSessionId}`}
              className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[13px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
            >
              {interviewStatus === "IN_PROGRESS" ? "Resume interview" : "Enter interview"}
              <ArrowRight className="size-4" />
            </Link>
          </div>
        </section>
      )}

      {/* Closed Notice if Rejected */}
      {rejected && !withdrawn && (
        <section className="rounded-3xl border border-[#f5c7c5] bg-[#fff5f5] p-6">
          <div className="flex items-start gap-3.5">
            <span className="grid size-10 shrink-0 place-items-center rounded-2xl bg-[#fbeeed] text-[#932724]">
              <XCircle className="size-5" aria-hidden />
            </span>
            <div>
              <h3 className="text-[16px] font-bold text-[#932724]">Application not selected</h3>
              <p className="mt-1 text-[13.5px] leading-relaxed text-[#752522]">
                Thank you for the time and effort invested in the {candidate.role} role. The recruitment team has decided not to proceed further at this time.
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Progress Pipeline Stepper */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-2 border-b border-[#e5e2d2] pb-5">
          <div>
            <h3 className="font-serif-display text-[20px]">Application Milestones</h3>
            <p className="text-[13px] text-[#8a8578]">
              Stages update automatically when your recruiter reviews your profile or issues links.
            </p>
          </div>
          <span className="rounded-full bg-[#f4f2ea] px-3.5 py-1 text-[12px] font-semibold capitalize text-[#55524a]">
            Current: {rejected ? "Closed" : candidate.stage}
          </span>
        </div>

        <ol className="mb-8 hidden justify-between md:flex" aria-label="Stages">
          {STAGES.map((s, idx) => {
            const done = current > idx || candidate.stage === "hired";
            const here = current === idx && candidate.stage !== "hired" && !rejected;
            return (
              <li key={s.key} className="flex flex-col items-center" aria-current={here ? "step" : undefined}>
                <span
                  className={cn(
                    "grid size-10 place-items-center rounded-full border-2 text-[13px] font-bold transition-all",
                    done
                      ? "border-[#6f7c3d] bg-[#6f7c3d] text-white"
                      : here
                      ? "border-[#6f7c3d] bg-[#fffdf7] text-[#6f7c3d] ring-4 ring-[#dde0b8]/60"
                      : "border-[#e5e2d2] bg-[#fffdf7] text-[#8a8578]"
                  )}
                >
                  {done ? <Check className="size-4" aria-hidden /> : idx + 1}
                </span>
                <span className="mt-2 text-[12px] font-semibold">{s.label}</span>
              </li>
            );
          })}
        </ol>

        {/* 3 Step Cards */}
        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          {/* Card 1: Resume screening */}
          <div
            className={cn(
              "flex flex-col justify-between rounded-2xl border p-5 transition-shadow",
              candidate.scores.resume > 0
                ? "border-[#e5e2d2] bg-[#faf8ef]"
                : "border-[#e5e2d2] bg-[#fffdf7]"
            )}
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="grid size-9 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
                  <FileText className="size-4" />
                </span>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                    candidate.scores.resume > 0
                      ? "bg-[#dde0b8] text-[#454e1e]"
                      : "bg-[#f4f2ea] text-[#8a8578]"
                  )}
                >
                  {candidate.scores.resume > 0 ? `${candidate.scores.resume}% Match` : "Awaiting Resume"}
                </span>
              </div>
              <h4 className="mt-3 font-serif-display text-[17px]">Resume Screening</h4>
              <p className="mt-1 text-[12.5px] leading-relaxed text-[#55524a]">
                {candidate.scores.resume > 0
                  ? candidate.summary || "Your resume has been parsed and matched against the position requirements."
                  : "No resume has been uploaded yet. Upload your resume in the Profile tab to initiate automated AI screening."}
              </p>
              {candidate.matched.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1">
                  {candidate.matched.slice(0, 5).map((m) => (
                    <span
                      key={m}
                      className="rounded-full border border-[#e5e2d2] bg-white px-2 py-0.5 text-[10.5px] font-medium text-[#454e1e]"
                    >
                      {m}
                    </span>
                  ))}
                </div>
              )}
            </div>
            {candidate.scores.resume > 0 ? (
              <div className="mt-4 flex items-center justify-between border-t border-[#e5e2d2] pt-3 text-[11.5px] font-medium text-[#6f7c3d]">
                <span>Screened</span>
                <CheckCircle2 className="size-4" />
              </div>
            ) : (
              <div className="mt-4 flex items-center justify-between border-t border-[#e5e2d2] pt-3 text-[11.5px] font-medium text-[#a15b48]">
                <button
                  type="button"
                  onClick={() => onTabChange("profile")}
                  className="inline-flex items-center gap-1 font-semibold hover:underline"
                >
                  Upload resume <ArrowRight className="size-3.5" />
                </button>
                <AlertCircle className="size-4" />
              </div>
            )}
          </div>

          {/* Card 2: Assessment */}
          <div
            className={cn(
              "flex flex-col justify-between rounded-2xl border p-5 transition-shadow",
              hasAssessment && !rejected
                ? "border-[#6f7c3d] bg-white shadow-md ring-2 ring-[#dde0b8]/50"
                : "border-[#e5e2d2] bg-[#faf8ef]"
            )}
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="grid size-9 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
                  <Code2 className="size-4" />
                </span>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                    rejected
                      ? "bg-[#fbeeed] text-[#932724]"
                      : candidate.scores.assessment > 0
                      ? "bg-[#dde0b8] text-[#454e1e]"
                      : hasAssessment
                      ? "bg-[#6f7c3d] text-white"
                      : "bg-[#eeece1] text-[#8a8578]"
                  )}
                >
                  {rejected
                    ? "Closed"
                    : candidate.scores.assessment > 0
                    ? `Score ${candidate.scores.assessment}/100`
                    : hasAssessment
                    ? "Ready to take"
                    : "Not scheduled yet"}
                </span>
              </div>
              <h4 className="mt-3 font-serif-display text-[17px]">Technical Assessment</h4>
              <p className="mt-1 text-[12.5px] leading-relaxed text-[#55524a]">
                {rejected
                  ? "This round is closed."
                  : candidate.scores.assessment > 0
                  ? "Your attempt was submitted and evaluated by the code engine."
                  : hasAssessment
                  ? "A timed technical challenge is ready. Includes coding and conceptual questions."
                  : "Your recruiter will issue this evaluation round once your resume is approved."}
              </p>
            </div>
            {hasAssessment && !rejected && (
              <div className="mt-4 border-t border-[#e5e2d2] pt-3">
                <Link
                  href={`/assessment/${assessmentId}`}
                  className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-full bg-[#6f7c3d] text-[12.5px] font-semibold text-white hover:bg-[#5a662f]"
                >
                  {assessmentStatus === "IN_PROGRESS" ? "Resume assessment" : "Open assessment"}{" "}
                  <ArrowRight className="size-3.5" />
                </Link>
              </div>
            )}
            {candidate.scores.assessment > 0 && (
              <div className="mt-4 flex items-center justify-between border-t border-[#e5e2d2] pt-3 text-[11.5px] font-medium text-[#6f7c3d]">
                <span>Completed</span>
                <CheckCircle2 className="size-4" />
              </div>
            )}
          </div>

          {/* Card 3: Interview */}
          <div
            className={cn(
              "flex flex-col justify-between rounded-2xl border p-5 transition-shadow",
              hasInterview && !rejected
                ? "border-[#6f7c3d] bg-white shadow-md ring-2 ring-[#dde0b8]/50"
                : "border-[#e5e2d2] bg-[#faf8ef]"
            )}
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="grid size-9 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
                  <CalendarClock className="size-4" />
                </span>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                    rejected
                      ? "bg-[#fbeeed] text-[#932724]"
                      : candidate.scores.interview > 0
                      ? "bg-[#dde0b8] text-[#454e1e]"
                      : hasInterview
                      ? "bg-[#6f7c3d] text-white"
                      : "bg-[#eeece1] text-[#8a8578]"
                  )}
                >
                  {rejected
                    ? "Closed"
                    : candidate.scores.interview > 0
                    ? "Completed"
                    : hasInterview
                    ? "Ready"
                    : "Not scheduled yet"}
                </span>
              </div>
              <h4 className="mt-3 font-serif-display text-[17px]">AI Interview</h4>
              <p className="mt-1 text-[12.5px] leading-relaxed text-[#55524a]">
                {rejected
                  ? "This round is closed."
                  : candidate.scores.interview > 0
                  ? "Your interview was submitted and evaluated by the interview engine."
                  : hasInterview
                  ? "Your conversational AI interview is open. You can speak or type your answers."
                  : "The interview opens after successful completion of the assessment stage."}
              </p>
            </div>
            {hasInterview && !rejected && (
              <div className="mt-4 border-t border-[#e5e2d2] pt-3">
                <Link
                  href={`/interview/${interviewSessionId}`}
                  className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-full bg-[#6f7c3d] text-[12.5px] font-semibold text-white hover:bg-[#5a662f]"
                >
                  {interviewStatus === "IN_PROGRESS" ? "Resume interview" : "Open interview"}{" "}
                  <ArrowRight className="size-3.5" />
                </Link>
              </div>
            )}
            {candidate.scores.interview > 0 && (
              <div className="mt-4 flex items-center justify-between border-t border-[#e5e2d2] pt-3 text-[11.5px] font-medium text-[#6f7c3d]">
                <span>Completed</span>
                <CheckCircle2 className="size-4" />
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Interview Feedback Scorecard (when shared) */}
      {candidate.interviewScorecard && candidate.scores.interview > 0 && (
        <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
          <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
            <Award className="size-4" /> Recruiter Verified Feedback
          </div>
          <h3 className="mt-2 font-serif-display text-[22px] text-[#1d1b15]">
            {candidate.interviewScorecard.verdict}
          </h3>
          <p className="mt-2 text-[14px] leading-relaxed text-[#55524a]">
            {candidate.interviewScorecard.recommendation}
          </p>
          <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-center">
              <p className="text-[12px] text-[#8a8578]">Technical Mastery</p>
              <p className="font-serif-display text-[24px] font-bold text-[#1d1b15]">
                {candidate.interviewScorecard.technical_score}/100
              </p>
            </div>
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-center">
              <p className="text-[12px] text-[#8a8578]">Problem Solving</p>
              <p className="font-serif-display text-[24px] font-bold text-[#1d1b15]">
                {candidate.interviewScorecard.problem_solving_score}/100
              </p>
            </div>
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-center">
              <p className="text-[12px] text-[#8a8578]">Communication</p>
              <p className="font-serif-display text-[24px] font-bold text-[#1d1b15]">
                {candidate.interviewScorecard.communication_score}/100
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Candidate Footer Actions */}
      {!rejected && !withdrawn && (
        <div className="flex justify-end pt-2">
          <button
            type="button"
            onClick={() => setConfirmWithdraw(true)}
            className="text-[12.5px] font-medium text-[#8a8578] underline underline-offset-2 hover:text-[#932724]"
          >
            Withdraw application
          </button>
        </div>
      )}

      {/* Confirm Withdraw Dialog */}
      {confirmWithdraw && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-xl">
            <h3 className="font-serif-display text-[20px]">Withdraw your application?</h3>
            <p className="mt-2 text-[13.5px] leading-relaxed text-[#55524a]">
              The recruiter will be notified, any open assessment or interview link will be deactivated, and your candidacy will be archived.
            </p>
            <div className="mt-5 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setConfirmWithdraw(false)}
                className="rounded-full border border-[#e5e2d2] px-4 py-2 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]"
              >
                Keep my application
              </button>
              <button
                type="button"
                onClick={async () => {
                  await onWithdraw();
                  setConfirmWithdraw(false);
                }}
                disabled={withdrawing}
                className="rounded-full bg-[#932724] px-5 py-2 text-[13px] font-semibold text-white hover:bg-[#7e201d] disabled:opacity-60"
              >
                {withdrawing ? "Withdrawing..." : "Confirm Withdraw"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

