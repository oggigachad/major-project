/* ------------------------------------------------------------------ */
/* Dashboard types and stage styling.                                  */
/*                                                                     */
/* No data lives here: every candidate, job and metric is served by    */
/* the API.                                                            */
/* ------------------------------------------------------------------ */

export type Stage =
  | "screening"
  | "assessment"
  | "interview"
  | "offer"
  | "hired"
  | "rejected";

export const STAGE_FLOW: Stage[] = [
  "screening",
  "assessment",
  "interview",
  "offer",
  "hired",
];

export const STAGE_META: Record<Stage, { label: string; chip: string }> = {
  screening: { label: "Screening", chip: "bg-[#f1ecd7] text-[#5c5120]" },
  assessment: { label: "Assessment", chip: "bg-[#e9ecd2] text-[#4d5726]" },
  interview: { label: "Interview", chip: "bg-[#dde0b8] text-[#3d451a]" },
  offer: { label: "Offer", chip: "bg-[#58632e] text-[#f4f2ea]" },
  hired: { label: "Hired", chip: "bg-[#1d1b15] text-[#f4f2ea]" },
  rejected: { label: "Rejected", chip: "bg-[#f2e2da] text-[#874332]" },
};

export interface InterviewData {
  when?: string;
  minutes?: number;
  verdict?: string;
  strengths?: string[];
  improvements?: string[];
  quote?: string;
  completed?: boolean;
  scorecard?: any;
}

export interface TaskData {
  title: string;
  passed: number;
  total: number;
  quality: string | number;
  minutes: number;
  note: string;
  sourceCode?: string | null;
  language?: string | null;
}

export interface ProctoringFlag {
  type: string;
  detail: string;
  timestamp: string;
  strike?: boolean;
}

export interface Candidate {
  id: string;
  name: string;
  email: string;
  role: string;
  jobId: string;
  companyId?: string;
  companyName?: string;
  companyLogoUrl?: string;
  location: string;
  initials: string;
  avatarClass: string;
  appliedDays: number;
  appliedAt: string;
  updated: string;
  stage: Stage;
  match: number;
  composite?: number | null;
  scores: { resume: number; assessment: number; interview: number; task: number };
  source: string;
  shortlisted: boolean;
  summary: string;
  matched: string[];
  missing: string[];
  assessmentSections: { label: string; score: number }[];
  interview?: InterviewData | null;
  interviewScorecard?: any;
  task?: TaskData | null;
  profilePhotoUrl?: string | null;
  resumeUrl?: string | null;
  proctoringFlags?: ProctoringFlag[];
  withdrawn?: boolean;
}

export interface JobWeights {
  resume: number;
  assessment: number;
  interview: number;
  coding: number;
}

export interface Job {
  id: string;
  title: string;
  dept: string;
  location: string;
  companyId?: string;
  companyName?: string;
  companyLogoUrl?: string;
  type: string;
  status: "draft" | "open" | "paused" | "closed";
  posted: string;
  pipeline: [number, number, number, number, number];
  description?: string;
  requiredSkills?: string[];
  minExperience?: number | null;
  weights?: JobWeights | null;
  cutoffs?: { resume?: number; assessment?: number; interview?: number } | null;
}

/** Ranking result from POST /api/v1/jobs/{id}/screen */
export interface ScreenResult {
  id: string;
  name: string;
  role: string;
  stage: string;
  match: number;
  score: number;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  /** ISO timestamp; the label is computed when it is shown so it never goes stale. */
  sentAt: string;
  tone?: "olive" | "amber" | "error" | "ink" | "crimson";
  action?: { label: string; tab: string };
  read?: boolean;
}

/** "just now", "5m ago", "2h ago", "3d ago" */
export function timeAgo(iso: string | undefined | null, now: number = Date.now()): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const secs = Math.max(0, Math.floor((now - then) / 1000));
  if (secs < 45) return "just now";
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${Math.max(1, mins)}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}
