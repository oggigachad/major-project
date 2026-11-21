/* ------------------------------------------------------------------ */
/* Candidate Portal Types                                              */
/* ------------------------------------------------------------------ */

export type PortalTab =
  | "overview"
  | "assessments"
  | "interviews"
  | "jobs"
  | "profile"
  | "cindy";

export interface CandidateRecord {
  id: string;
  name: string;
  role: string;
  email: string;
  companyId?: string;
  companyName?: string;
  companyLogoUrl?: string;
  stage: "screening" | "assessment" | "interview" | "offer" | "hired" | "rejected";
  match: number;
  composite?: number | null;
  scores: {
    resume: number;
    assessment: number;
    interview: number;
    task: number;
  };
  summary: string;
  matched: string[];
  missing: string[];
  appliedAt: string;
  location?: string;
  phone?: string;
  resumeUrl?: string;
  resumeLocked?: boolean;
  withdrawn?: boolean;
  interviewScorecard?: {
    overall_score: number;
    technical_score: number;
    communication_score: number;
    problem_solving_score: number;
    verdict: string;
    recommendation: string;
    rationale?: string;
    strengths?: string[];
    improvements?: string[];
    question_evaluations?: Array<{
      question_index: number;
      topic?: string;
      question: string;
      answer: string;
      expected_answer: string;
      marks: number;
      max_marks: number;
      feedback?: string;
    }>;
  } | null;
}

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  role: string;
  phone?: string;
  location?: string;
  skills?: string;
  experience?: string;
  education?: string;
  profile_photo_url?: string;
  resume_url?: string;
  company_id?: string;
  company_name?: string;
}

export interface AssessmentInfo {
  assessment_id: string;
  status: "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" | "EXPIRED";
  expires_at?: string;
  time_limit_minutes?: number;
  proctoring_enabled?: boolean;
  score?: number;
  total_score?: number;
  format?: string;
  total_questions?: number;
}

export interface InterviewInfo {
  session_id: string;
  status: "READY" | "IN_PROGRESS" | "COMPLETED" | "EXPIRED";
  modality?: "text" | "audio" | "video";
  expires_at?: string;
}

export interface PortalProfile {
  candidate: CandidateRecord | null;
  user?: UserProfile | null;
  screening?: any | null;
  assessment?: AssessmentInfo | null;
  assessment_id: string | null;
  assessment_status: string | null;
  interview?: InterviewInfo | null;
  interview_session_id: string | null;
  interview_status: string | null;
  interview_feedback_shared: boolean;
}

