"use client";

/* ------------------------------------------------------------------ */
/* Dashboard context — shared state, live updates and actions          */
/*                                                                     */
/* Candidates, jobs, statistics, insights and notifications all come   */
/* from the API. Changes made elsewhere (a candidate finishing a test, */
/* another recruiter moving a stage) arrive over the shared live       */
/* connection and are merged here.                                     */
/* ------------------------------------------------------------------ */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Info, AlertTriangle, Undo2 } from "lucide-react";
import { EASE } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";
import { useLive, type LiveStatus } from "@/lib/live";
import {
  STAGE_FLOW,
  type Candidate,
  type Job,
  type NotificationItem,
  type Stage,
} from "./data";

/* ------------------------------ types ------------------------------ */

export interface DashboardStats {
  kpis: {
    activeJobs: number;
    totalCandidates: number;
    assessmentRate: number;
    avgMatch: number;
  };
  flow: { labels: string[]; applied: number[]; shortlisted: number[] };
  funnel: { label: string; value: number }[];
  insights: { tone: "olive" | "amber" | "ink"; text: string }[];
  upcoming: { id: string; name: string; role: string; when: string; readiness: number }[];
}

export interface NewJobInput {
  title: string;
  dept: string;
  location: string;
  type: string;
  description?: string;
  required_skills?: string[];
  min_experience_years?: number;
  weights?: { resume: number; assessment: number; interview: number; coding: number };
}

export interface DashUser {
  id: string;
  name: string;
  email: string;
  role: string;
  org_role?: "OWNER" | "ADMIN" | "RECRUITER" | string;
  company_membership_status?: "APPROVED" | "PENDING" | "REJECTED" | string;
  phone?: string | null;
  location?: string | null;
  skills?: string | null;
  experience?: string | null;
  education?: string | null;
  profile_photo_url?: string | null;
  resume_url?: string | null;
  company_name?: string | null;
  company_id?: string | null;
  company_domain?: string | null;
  designation?: string | null;
  company_description?: string | null;
  website?: string | null;
  company_logo_url?: string | null;
  company_docs_url?: string | null;
  lastLoginAt?: string | null;
}


interface ToastAction {
  label: string;
  run: () => void;
}

interface ToastItem {
  id: number;
  message: string;
  tone: "success" | "info" | "error";
  action?: ToastAction;
}

export interface DashboardValue {
  candidates: Candidate[];
  jobs: Job[];
  stats: DashboardStats | null;
  user: DashUser | null;
  loading: boolean;
  hydrated: boolean;
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  newJobOpen: boolean;
  setNewJobOpen: (open: boolean) => void;
  newCandidateOpen: boolean;
  setNewCandidateOpen: (open: boolean) => void;
  toast: (message: string, opts?: { tone?: ToastItem["tone"]; action?: ToastAction }) => void;
  advanceStage: (id: string) => void;
  rejectCandidate: (id: string) => void;
  toggleShortlist: (id: string) => void;
  addJob: (job: NewJobInput) => Promise<boolean>;
  addCandidate: (cand: {
    name: string;
    email: string;
    role: string;
    job_id?: string;
    location?: string;
    summary?: string;
    matched?: string[];
    missing?: string[];
  }) => Promise<boolean>;
  uploadResume: (file: File, meta?: { name?: string; email?: string; role?: string; job_id?: string }) => Promise<boolean>;
  screenCandidate: (id: string) => Promise<boolean>;
  generateInsight: () => Promise<void>;
  wsStatus: "connecting" | "connected" | "disconnected";
  notifications: NotificationItem[];
  unreadCount: number;
  markNotificationsRead: () => void;
  clearNotifications: () => void;
  updateUser: (patch: Partial<DashUser>) => void;
}

const DashboardContext = createContext<DashboardValue | null>(null);

const TONE_ICON = {
  success: CheckCircle2,
  info: Info,
  error: AlertTriangle,
} as const;

const JSON_HEADERS = { "Content-Type": "application/json" };

export function DashboardProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [user, setUser] = useState<DashUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [hydrated, setHydrated] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [newJobOpen, setNewJobOpen] = useState(false);
  const [newCandidateOpen, setNewCandidateOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const toastId = useRef(0);

  const toast = useCallback<DashboardValue["toast"]>((message, opts) => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-3), { id, message, tone: opts?.tone ?? "success", action: opts?.action }]);
    window.setTimeout(() => {
      setToasts((t) => t.filter((x) => x.id !== id));
    }, 4200);
  }, []);

  const refreshStats = useCallback(() => {
    apiFetch("/api/v1/stats")
      .then((r) => (r.ok ? r.json() : null))
      .then((s) => s && setStats(s))
      .catch(() => {});
  }, []);

  /* ------------------- live updates from the server ------------------- */
  const wsStatus: LiveStatus = useLive((type, payload) => {
    switch (type) {
      case "candidate:updated":
        if (payload?.id) {
          setCandidates((list) => list.map((c) => (c.id === payload.id ? { ...c, ...payload } : c)));
        }
        break;

      case "candidate:stage":
        if (payload && (payload.id || payload.candidate_id)) {
          const targetId = payload.id || payload.candidate_id;
          setCandidates((list) =>
            list.map((c) =>
              c.id === targetId
                ? {
                    ...c,
                    stage: String(payload.stage ?? c.stage).toLowerCase() as Stage,
                    scores: { ...c.scores, ...(payload.scores || {}) },
                  }
                : c
            )
          );
        }
        break;

      case "user:updated":
        if (payload) {
          setUser((prev) => {
            if (!prev) return prev;
            if (payload.userId === prev.id || (payload.companyId && payload.companyId === prev.company_id)) {
              return {
                ...prev,
                ...(payload.company_name ? { company_name: payload.company_name } : {}),
                ...(payload.company_logo_url !== undefined ? { company_logo_url: payload.company_logo_url } : {}),
              };
            }
            return prev;
          });
        }
        break;

      case "candidate:deleted":
        if (payload?.id) setCandidates((list) => list.filter((c) => c.id !== payload.id));
        break;

      case "candidate:created":
        if (payload?.id) {
          setCandidates((list) => [payload, ...list.filter((c) => c.id !== payload.id)]);
        }
        break;

      case "job:created":
      case "job:updated":
        if (payload?.id) {
          setJobs((list) => {
            const exists = list.some((j) => j.id === payload.id);
            return exists
              ? list.map((j) => (j.id === payload.id ? payload : j))
              : [payload, ...list];
          });
        }
        break;

      case "stats:updated":
        if (payload && (!payload.scope || payload.scope === "personal")) {
          if (payload.target_user_id) {
            setUser((currUser) => {
              if (currUser && currUser.id === payload.target_user_id) {
                setStats(payload);
              }
              return currUser;
            });
          } else {
            refreshStats();
          }
        }
        break;

      case "company:member_updated":
        if (payload?.user_id) {
          setUser((prev) => {
            if (!prev || prev.id !== payload.user_id) return prev;
            return {
              ...prev,
              ...(payload.org_role ? { org_role: payload.org_role } : {}),
              ...(payload.company_membership_status
                ? { company_membership_status: payload.company_membership_status }
                : {}),
            };
          });
        }
        break;

      case "assessment:completed":
        refreshStats();
        if (payload?.candidate_name) {
          toast(
            `Assessment completed: ${payload.candidate_name} scored ${payload.total_score ?? payload.score ?? 0}%`,
            { tone: "info" }
          );
        }
        break;

      case "interview:completed":
        refreshStats();
        if (payload?.candidate_name) {
          toast(
            `Interview completed: ${payload.candidate_name} (${payload.verdict || "Submitted"})`,
            { tone: "info" }
          );
        }
        break;

      case "proctor:alert":
        if (payload?.detail || payload?.type) {
          toast(
            `Proctor Alert: ${payload.candidate_name || "Candidate"} - ${payload.detail || payload.type}`,
            { tone: "error" }
          );
        }
        break;

      case "insight:new":
        if (payload?.text) {
          setStats((s) => (s ? { ...s, insights: [payload, ...s.insights.slice(0, 4)] } : s));
        }
        break;

      case "notification:new":
        if (payload) {
          const item: NotificationItem = {
            id: payload.id || `notif-${Date.now()}`,
            title: payload.title || "Update",
            message: payload.message || "",
            sentAt: payload.sent_at || new Date().toISOString(),
            tone: payload.tone || "olive",
            action: payload.action,
            read: false,
          };
          setNotifications((prev) => [item, ...prev.filter((n) => n.id !== item.id).slice(0, 49)]);
          setUnreadCount((c) => c + 1);
          toast(item.message || item.title, { tone: payload.tone === "crimson" || payload.tone === "error" ? "error" : "info" });
        }
        break;

      default:
        break;
    }
  });

  /* Initial load from the backend */
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const meRes = await apiFetch("/api/v1/auth/me");
        if (cancelled) return;
        if (meRes.status === 401) {
          router.replace("/login?next=/dashboard");
          return;
        }
        const me = meRes.ok ? await meRes.json().catch(() => null) : null;
        if (me?.user) {
          if (me.user.role === "CANDIDATE") {
            router.replace("/portal");
            return;
          }
          setUser(me.user);
        }

        const [cRes, jRes, sRes, nRes] = await Promise.all([
          apiFetch("/api/v1/candidates"),
          apiFetch("/api/v1/jobs"),
          apiFetch("/api/v1/stats"),
          apiFetch("/api/v1/notifications"),
        ]);
        if (cancelled) return;
        const [cData, jData, sData, nData] = await Promise.all([
          cRes.ok ? cRes.json() : null,
          jRes.ok ? jRes.json() : null,
          sRes.ok ? sRes.json() : null,
          nRes.ok ? nRes.json() : null,
        ]);
        if (cancelled) return;
        if (cData?.candidates) setCandidates(cData.candidates);
        if (jData?.jobs) setJobs(jData.jobs);
        if (sData) setStats(sData);
        if (nData?.notifications) {
          setNotifications(
            nData.notifications.map((n: any) => ({
              id: n.id,
              title: n.title,
              message: n.message,
              sentAt: n.sent_at,
              tone: n.tone,
              action: n.action,
              read: true,
            }))
          );
        }
      } catch {
        toast("The server could not be reached. Check your connection and try again.", { tone: "error" });
      } finally {
        if (!cancelled) {
          setHydrated(true);
          setLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router, toast]);

  /* -------------------------- actions -------------------------- */

  const applyServerCandidate = useCallback((c: Candidate) => {
    setCandidates((list) => list.map((x) => (x.id === c.id ? c : x)));
  }, []);

  const restoreCandidate = useCallback(
    (id: string) => {
      apiFetch(`/api/v1/candidates/${id}/stage`, {
        method: "POST",
        headers: JSON_HEADERS,
        body: JSON.stringify({ action: "restore" }),
      })
        .then(async (r) => {
          if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error ?? "Restore failed");
          return r.json();
        })
        .then((d) => {
          applyServerCandidate(d.candidate);
          refreshStats();
        })
        .catch(() => toast("Could not restore the candidate.", { tone: "error" }));
    },
    [applyServerCandidate, refreshStats, toast]
  );

  const advanceStage = useCallback(
    (id: string) => {
      let snapshot: Candidate[] = [];
      setCandidates((list) => {
        snapshot = list;
        const c = list.find((x) => x.id === id);
        if (!c) return list;
        if (c.stage === "rejected") {
          toast(`${c.name} was rejected — restore them first to move forward.`, { tone: "error" });
          return list;
        }
        const idx = STAGE_FLOW.indexOf(c.stage);
        if (idx === -1 || idx === STAGE_FLOW.length - 1) {
          toast(`${c.name} is already hired.`, { tone: "info" });
          return list;
        }
        const next = STAGE_FLOW[idx + 1];
        toast(`${c.name} moved to ${next[0].toUpperCase() + next.slice(1)}`);
        return list.map((x) =>
          x.id === id ? { ...x, stage: next as Stage, updated: "just now" } : x
        );
      });
      apiFetch(`/api/v1/candidates/${id}/stage`, {
        method: "POST",
        headers: JSON_HEADERS,
        body: JSON.stringify({ action: "advance" }),
      })
        .then(async (r) => {
          if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error ?? "Update failed");
          return r.json();
        })
        .then((d) => {
          if (d.candidate) applyServerCandidate(d.candidate);
          refreshStats();
        })
        .catch(() => {
          setCandidates(snapshot);
          toast("Could not update the stage — change reverted.", { tone: "error" });
        });
    },
    [applyServerCandidate, refreshStats, toast]
  );

  const rejectCandidate = useCallback(
    (id: string) => {
      let snapshot: Candidate[] = [];
      setCandidates((list) => {
        snapshot = list;
        const c = list.find((x) => x.id === id);
        if (!c || c.stage === "rejected") return list;
        toast(`${c.name} rejected`, {
          tone: "error",
          action: { label: "Undo", run: () => restoreCandidate(id) },
        });
        return list.map((x) =>
          x.id === id ? { ...x, stage: "rejected" as Stage, updated: "just now" } : x
        );
      });
      apiFetch(`/api/v1/candidates/${id}/stage`, {
        method: "POST",
        headers: JSON_HEADERS,
        body: JSON.stringify({ action: "reject" }),
      })
        .then(async (r) => {
          if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error ?? "Update failed");
          return r.json();
        })
        .then((d) => {
          if (d.candidate) applyServerCandidate(d.candidate);
          refreshStats();
        })
        .catch(() => {
          setCandidates(snapshot);
          toast("Could not reject the candidate — change reverted.", { tone: "error" });
        });
    },
    [applyServerCandidate, refreshStats, restoreCandidate, toast]
  );

  const toggleShortlist = useCallback(
    (id: string) => {
      const current = candidates.find((candidate) => candidate.id === id);
      if (!current) return;
      const next = !current.shortlisted;
      toast(next ? `${current.name} added to shortlist` : `${current.name} removed from shortlist`, {
        tone: "info",
      });
      setCandidates((list) => list.map((x) => (x.id === id ? { ...x, shortlisted: next } : x)));
      apiFetch(`/api/v1/candidates/${id}`, {
        method: "PATCH",
        headers: JSON_HEADERS,
        body: JSON.stringify({ shortlisted: next }),
      })
        .then(async (r) => {
          if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error ?? "Update failed");
          return r.json();
        })
        .then((d) => {
          if (d.candidate) applyServerCandidate(d.candidate);
          refreshStats();
        })
        .catch(() => toast("Could not update the shortlist.", { tone: "error" }));
    },
    [applyServerCandidate, candidates, refreshStats, toast]
  );

  const addJob = useCallback<DashboardValue["addJob"]>(
    async (job) => {
      try {
        const r = await apiFetch("/api/v1/jobs", {
          method: "POST",
          headers: JSON_HEADERS,
          body: JSON.stringify(job),
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) {
          toast(data.error ?? "Could not publish the job.", { tone: "error" });
          return false;
        }
        setJobs((list) => [data.job, ...list.filter((j) => j.id !== data.job.id)]);
        toast(`"${job.title}" is now open for applications`);
        refreshStats();
        return true;
      } catch {
        toast("Network error — could not publish the job.", { tone: "error" });
        return false;
      }
    },
    [refreshStats, toast]
  );

  const addCandidate = useCallback<DashboardValue["addCandidate"]>(
    async (cand) => {
      try {
        const r = await apiFetch("/api/v1/candidates", {
          method: "POST",
          headers: JSON_HEADERS,
          body: JSON.stringify(cand),
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) {
          toast(data.error ?? "Could not add the candidate.", { tone: "error" });
          return false;
        }
        setCandidates((list) => [data.candidate, ...list.filter((c) => c.id !== data.candidate.id)]);
        toast(`${cand.name} was added to the pipeline`);
        refreshStats();
        return true;
      } catch {
        toast("Network error — could not add candidate.", { tone: "error" });
        return false;
      }
    },
    [refreshStats, toast]
  );

  const uploadResume = useCallback<DashboardValue["uploadResume"]>(
    async (file, meta) => {
      try {
        const formData = new FormData();
        formData.append("file", file);
        if (meta?.name) formData.append("name", meta.name);
        if (meta?.email) formData.append("email", meta.email);
        if (meta?.role) formData.append("role", meta.role);
        if (meta?.job_id) formData.append("job_id", meta.job_id);

        const r = await apiFetch("/api/v1/candidates/upload", {
          method: "POST",
          body: formData,
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) {
          toast(data.error ?? "Failed to upload and screen resume.", { tone: "error" });
          return false;
        }
        if (data.candidate) {
          setCandidates((list) => [data.candidate, ...list.filter((c) => c.id !== data.candidate.id)]);
        }
        toast(`${data.candidate?.name || meta?.name || "Candidate"} was screened and added to the pipeline`);
        refreshStats();
        return true;
      } catch {
        toast("Network error while uploading resume.", { tone: "error" });
        return false;
      }
    },
    [refreshStats, toast]
  );

  const screenCandidate = useCallback(
    async (id: string) => {
      try {
        toast("Screening the resume...", { tone: "info" });
        const r = await apiFetch(`/api/v1/candidates/${id}/screen`, {
          method: "POST",
          headers: JSON_HEADERS,
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) {
          toast(data.error ?? "Failed to screen resume.", { tone: "error" });
          return false;
        }
        if (data.candidate) {
          applyServerCandidate(data.candidate);
        }
        toast(`Screening complete: ${data.candidate?.scores?.resume ?? data.screening?.overall_score ?? 0}% match`);
        refreshStats();
        return true;
      } catch {
        toast("Network error while screening candidate.", { tone: "error" });
        return false;
      }
    },
    [applyServerCandidate, refreshStats, toast]
  );

  const generateInsight = useCallback(async () => {
    try {
      const r = await apiFetch("/api/v1/stats/insights/generate", {
        method: "POST",
        headers: JSON_HEADERS,
      });
      if (r.ok) {
        const d = await r.json().catch(() => null);
        if (d?.stats) setStats(d.stats);
        toast("Insights refreshed from your pipeline", { tone: "info" });
      }
    } catch {
      toast("Could not refresh AI insights.", { tone: "error" });
    }
  }, [toast]);

  const markNotificationsRead = useCallback(() => {
    setNotifications((list) => list.map((n) => ({ ...n, read: true })));
    setUnreadCount(0);
  }, []);

  const clearNotifications = useCallback(() => {
    setNotifications([]);
    setUnreadCount(0);
  }, []);

  const updateUser = useCallback((patch: Partial<DashUser>) => {
    setUser((prev) => (prev ? { ...prev, ...patch } : null));
  }, []);

  const value = useMemo<DashboardValue>(
    () => ({
      candidates,
      jobs,
      stats,
      user,
      loading,
      hydrated,
      searchQuery,
      setSearchQuery,
      newJobOpen,
      setNewJobOpen,
      newCandidateOpen,
      setNewCandidateOpen,
      toast,
      advanceStage,
      rejectCandidate,
      toggleShortlist,
      addJob,
      addCandidate,
      uploadResume,
      screenCandidate,
      generateInsight,
      wsStatus,
      notifications,
      unreadCount,
      markNotificationsRead,
      clearNotifications,
      updateUser,
    }),
    [
      candidates,
      jobs,
      stats,
      user,
      loading,
      hydrated,
      searchQuery,
      newJobOpen,
      newCandidateOpen,
      toast,
      advanceStage,
      rejectCandidate,
      toggleShortlist,
      addJob,
      addCandidate,
      uploadResume,
      screenCandidate,
      generateInsight,
      wsStatus,
      notifications,
      unreadCount,
      markNotificationsRead,
      clearNotifications,
      updateUser,
    ]
  );

  return (
    <DashboardContext.Provider value={value}>
      {children}
      {/* Toaster */}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[90] flex w-[calc(100vw-40px)] max-w-sm flex-col gap-2">
        <AnimatePresence>
          {toasts.map((t) => {
            const Icon = (t.tone && (TONE_ICON as any)[t.tone]) ? (TONE_ICON as any)[t.tone] : Info;
            return (
              <motion.div
                key={t.id}
                initial={{ opacity: 0, y: 18, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, x: 24, scale: 0.96 }}
                transition={{ duration: 0.35, ease: EASE }}
                className="pointer-events-auto flex items-center gap-3 rounded-xl border border-[#e5e2d2] bg-[#fffdf7] px-4 py-3 shadow-[0_10px_36px_rgba(29,27,21,0.16)]"
              >
                <Icon
                  className={cn(
                    "size-[18px] shrink-0",
                    t.tone === "success" && "text-[#6f7c3d]",
                    t.tone === "info" && "text-[#6b665b]",
                    t.tone === "error" && "text-[#a15b48]"
                  )}
                />
                <p className="flex-1 text-[13.5px] leading-snug text-[#1d1b15]">{t.message}</p>
                {t.action && (
                  <button
                    type="button"
                    onClick={() => {
                      t.action?.run();
                      setToasts((list) => list.filter((x) => x.id !== t.id));
                    }}
                    className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#f4f2ea] px-2.5 py-1 text-xs font-semibold text-[#55524a] transition-colors hover:bg-[#dde0b8] hover:text-[#454e1e]"
                  >
                    <Undo2 className="size-3" />
                    {t.action.label}
                  </button>
                )}
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </DashboardContext.Provider>
  );
}

export function useDashboard(): DashboardValue {
  const ctx = useContext(DashboardContext);
  if (!ctx) throw new Error("useDashboard must be used inside <DashboardProvider>");
  return ctx;
}
