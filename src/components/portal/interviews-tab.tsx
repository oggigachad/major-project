"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal — Interviews Tab                                   */
/* ------------------------------------------------------------------ */

import Link from "next/link";
import {
  CalendarClock,
  Mic,
  Award,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  Volume2,
  MessageSquare,
  HelpCircle,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { PortalProfile } from "./types";

export function InterviewsTab({ profile }: { profile: PortalProfile | null }) {
  const candidate = profile?.candidate;
  const interview = profile?.interview;
  const sessionId = profile?.interview_session_id || interview?.session_id;
  const status = profile?.interview_status || interview?.status;
  const feedbackShared = profile?.interview_feedback_shared;
  const scorecard = candidate?.interviewScorecard;

  const isAssigned = Boolean(sessionId);
  const isCompleted = status === "COMPLETED";
  const isInProgress = status === "IN_PROGRESS";
  const score = candidate?.scores.interview ?? 0;

  return (
    <div className="flex flex-col gap-8">
      {/* Interview Header Card */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3.5">
            <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-[#f4f2ea] text-[#6f7c3d]">
              <CalendarClock className="size-6" />
            </span>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
                  Conversational AI Interview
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
                    ? "Ready"
                    : "Not scheduled yet"}
                </span>
              </div>
              <p className="mt-1 text-[14px] text-[#55524a]">
                Position: <strong className="font-medium text-[#1d1b15]">{candidate?.role || "Software Engineer"}</strong>
              </p>
            </div>
          </div>

          {isAssigned && !isCompleted && (
            <Link
              href={`/interview/${sessionId}`}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[13px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
            >
              {isInProgress ? "Resume Interview" : "Enter Interview Room"}
              <ArrowRight className="size-4" />
            </Link>
          )}
        </div>

        {!isAssigned && (
          <div className="mt-6 flex items-start gap-3 rounded-2xl border border-dashed border-[#d9d5c3] bg-[#faf8ef] p-4 text-[13.5px] text-[#55524a]">
            <AlertCircle className="size-5 shrink-0 text-[#6b665b]" />
            <p>
              The interview opens after successful completion of the assessment stage.
            </p>
          </div>
        )}

        {/* Status specs banner if assigned */}
        {isAssigned && (
          <div className="mt-6 grid grid-cols-2 gap-3 border-t border-[#e5e2d2] pt-6 sm:grid-cols-4">
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <Mic className="size-3.5" /> Modality
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                {interview?.modality ? interview.modality.toUpperCase() : "Voice & Text"}
              </p>
            </div>

            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <Sparkles className="size-3.5" /> Format
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                Adaptive AI
              </p>
            </div>

            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <MessageSquare className="size-3.5" /> Focus
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                Tech & Behavioral
              </p>
            </div>

            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                <Award className="size-3.5" /> Evaluation
              </span>
              <p className="mt-1 font-serif-display text-[18px] font-bold text-[#1d1b15]">
                {isCompleted ? "Submitted" : "Pending"}
              </p>
            </div>
          </div>
        )}
      </section>

      {/* Completed Scorecard (when feedback is shared) */}
      {isCompleted && (
        <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
          <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
            <CheckCircle2 className="size-4" /> AI Interview Submission
          </div>
          <h3 className="mt-2 font-serif-display text-[22px] text-[#1d1b15]">
            Interview Evaluated & Logged
          </h3>

          {scorecard && feedbackShared !== false ? (
            <div className="mt-4 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-serif-display text-[19px] font-semibold text-[#1d1b15]">
                    Verdict: {scorecard.verdict} ({scorecard.overall_score}/100)
                  </p>
                  <p className="mt-1 text-[13.5px] text-[#55524a]">
                    {scorecard.recommendation}
                  </p>
                </div>
                {sessionId && (
                  <Link
                    href={`/interview/${sessionId}`}
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#6f7c3d] bg-[#f7f9ee] px-4 text-[12.5px] font-semibold text-[#454e1e] hover:bg-[#eef0da]"
                  >
                    Open Full Scorecard <ArrowRight className="size-3.5" />
                  </Link>
                )}
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-center">
                  <p className="text-[12px] text-[#6b665b]">Technical Depth</p>
                  <p className="font-serif-display text-[24px] font-bold text-[#1d1b15]">
                    {scorecard.technical_score}/100
                  </p>
                </div>
                <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-center">
                  <p className="text-[12px] text-[#6b665b]">Problem Solving</p>
                  <p className="font-serif-display text-[24px] font-bold text-[#1d1b15]">
                    {scorecard.problem_solving_score}/100
                  </p>
                </div>
                <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-center">
                  <p className="text-[12px] text-[#6b665b]">Communication Clarity</p>
                  <p className="font-serif-display text-[24px] font-bold text-[#1d1b15]">
                    {scorecard.communication_score}/100
                  </p>
                </div>
              </div>

              {scorecard.question_evaluations && scorecard.question_evaluations.length > 0 && (
                <div className="space-y-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-5">
                  <p className="text-[12px] font-bold uppercase tracking-wider text-[#454e1e]">
                    Question-by-Question Evaluation Report
                  </p>
                  {scorecard.question_evaluations.map((qe) => (
                    <div
                      key={qe.question_index}
                      className="rounded-xl border border-[#e5e2d2] bg-white p-4 text-[13px]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[#1d1b15]">
                          Q{qe.question_index}: {qe.question}
                        </span>
                        <span className="rounded-full bg-[#eef3db] px-2.5 py-0.5 text-[11.5px] font-bold text-[#454e1e]">
                          Marks: {qe.marks}/{qe.max_marks}
                        </span>
                      </div>
                      <div className="mt-2 space-y-1.5 text-[12.5px]">
                        <p className="text-[#33312b]">
                          <strong className="text-[#1d1b15]">Your Answer:</strong> {qe.answer}
                        </p>
                        <p className="text-[#454e1e]">
                          <strong>Expected Answer:</strong> {qe.expected_answer}
                        </p>
                        {qe.feedback && (
                          <p className="text-[#716d63]">
                            <strong>AI Feedback:</strong> {qe.feedback}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {scorecard.strengths && scorecard.strengths.length > 0 && (
                  <div className="rounded-2xl border border-[#d6e0aa] bg-[#f7f9ee] p-4">
                    <p className="text-[12px] font-semibold uppercase tracking-wider text-[#454e1e]">
                      Key Strengths
                    </p>
                    <ul className="mt-2 space-y-1.5 text-[13px] text-[#3f4821]">
                      {scorecard.strengths.map((s) => (
                        <li key={s} className="flex items-start gap-2">
                          <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-[#6f7c3d]" />
                          <span>{s}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {scorecard.improvements && scorecard.improvements.length > 0 && (
                  <div className="rounded-2xl border border-[#f2e2da] bg-[#fbf6f3] p-4">
                    <p className="text-[12px] font-semibold uppercase tracking-wider text-[#932724]">
                      Areas to Grow
                    </p>
                    <ul className="mt-2 space-y-1.5 text-[13px] text-[#55524a]">
                      {scorecard.improvements.map((x) => (
                        <li key={x} className="flex items-start gap-2">
                          <Sparkles className="mt-0.5 size-3.5 shrink-0 text-[#a15b48]" />
                          <span>{x}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="mt-4 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-6 text-[13.5px] leading-relaxed text-[#55524a]">
              Your interview responses and audio transcripts have been recorded. Detailed scorecard feedback will be released once recruiter review is complete.
            </div>
          )}
        </section>
      )}

      {/* AI Interview Preparation Guidelines */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h3 className="font-serif-display text-[20px] text-[#1d1b15]">
          Interview Best Practices & Tips
        </h3>
        <p className="mt-1 text-[13.5px] text-[#6b665b]">
          Follow these strategies to perform your best with the AI interviewer.
        </p>

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <Sparkles className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">The STAR Method</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                Structure behavioral questions by describing the Situation, Task, Action you took, and measurable Result.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <Volume2 className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Clear Articulation</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                Speak directly into your microphone at a steady pace. You can also re-type answers if background noise occurs.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <MessageSquare className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Adaptive Follow-ups</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                The AI dynamically asks probing follow-ups based on the depth of your previous answers. Be specific.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <CheckCircle2 className="size-4" />
            </span>
            <div>
              <h4 className="text-[14px] font-semibold text-[#1d1b15]">Retry Mechanism</h4>
              <p className="mt-1 text-[12.5px] text-[#55524a]">
                If you stumble or lose train of thought, you can retry a question answer before confirming final delivery.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* When not scheduled yet */}
      {!isAssigned && (
        <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-8 text-center shadow-sm">
          <HelpCircle className="mx-auto size-10 text-[#6b665b]" />
          <h3 className="mt-3 font-serif-display text-[20px] text-[#1d1b15]">
            No Interview Scheduled Yet
          </h3>
          <p className="mx-auto mt-2 max-w-md text-[13.5px] text-[#55524a]">
            The AI interview round is unlocked after passing the technical assessment stage. You will receive an alert as soon as it is scheduled.
          </p>
        </section>
      )}
    </div>
  );
}

