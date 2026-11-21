"use client";

/* ------------------------------------------------------------------ */
/* Candidate assessment room                                           */
/*                                                                     */
/* The server owns the clock, the questions, the answer keys and the   */
/* grading. This page shows the state it is given, saves answers on a  */
/* schedule, reports integrity events and submits when asked (or when  */
/* the server says time is up).                                        */
/* ------------------------------------------------------------------ */

import { use, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  Camera,
  CheckCircle2,
  ChevronLeft,
  Clock,
  Code2,
  HelpCircle,
  Loader2,
  Play,
  Send,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  X,
  XCircle,
} from "lucide-react";
import { EvalixLogo } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch, apiProblem, type ApiProblem } from "@/lib/api-client";
import { useLive } from "@/lib/live";

/* ------------------------------ types ------------------------------ */

interface Challenge {
  id: string;
  title: string;
  difficulty: string;
  category: string;
  description: string;
  starter_code: Record<string, string>;
  sample_test_cases: Array<{ id: number; stdin: string; expected_output: string }>;
}
interface McqQuestion {
  qid: string;
  prompt: string;
  options: string[];
  category: string;
}
interface TheoryQuestion {
  qid: string;
  title?: string;
  prompt: string;
  category: string;
}
interface RoomView {
  assessment_id: string;
  candidate_name?: string;
  role?: string;
  status: "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" | "INVALIDATED" | "EXPIRED";
  outcome?: "PASSED" | "FAILED" | null;
  format: string;
  time_limit_minutes?: number;
  max_violations?: number;
  zero_tolerance_tab?: boolean;
  strikes: number;
  seconds_left?: number | null;
  submit_reason?: string | null;
  total_score?: number | null;
  section_scores?: Record<string, number> | null;
  invalidation_reason?: string | null;
  mcq_questions?: McqQuestion[];
  theory_questions?: TheoryQuestion[];
  challenge?: Challenge;
  saved?: { mcq?: Record<string, number>; theory?: Record<string, string>; code?: string | null; language?: string };
  autosave_seconds?: number;
  languages?: string[];
  test_results?: any;
}

const LANGUAGE_LABEL: Record<string, string> = {
  python: "Python",
  javascript: "JavaScript",
  cpp: "C++",
  c: "C",
  java: "Java",
};

const SECTION_LABEL: Record<string, string> = { mcq: "Multiple choice", theory: "Written answers", coding: "Coding" };

const formatClock = (total: number) => {
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
};

/* ------------------------------ page ------------------------------ */

export default function AssessmentRoomPage({ params }: { params: Promise<{ assessmentId: string }> }) {
  const { assessmentId } = use(params);
  const router = useRouter();
  const path = `/assessment/${assessmentId}`;

  const [view, setView] = useState<RoomView | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);

  const [tab, setTab] = useState<"coding" | "mcq" | "theory">("coding");
  const [mcq, setMcq] = useState<Record<string, number>>({});
  const [theory, setTheory] = useState<Record<string, string>>({});
  const [code, setCode] = useState("");
  const [language, setLanguage] = useState("python");
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [runResult, setRunResult] = useState<any | null>(null);
  const [confirmSubmit, setConfirmSubmit] = useState(false);

  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const [strikes, setStrikes] = useState(0);
  const [banner, setBanner] = useState<string | null>(null);
  const [cameraOn, setCameraOn] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const deadlineRef = useRef<number | null>(null);
  const closedRef = useRef(false);
  const submittingRef = useRef(false);
  const lastEventRef = useRef<Record<string, number>>({});
  const faceMissRef = useRef(0);
  const timingsRef = useRef<Record<string, number>>({});
  const activeQRef = useRef<string | null>(null);
  const stateRef = useRef({ mcq, theory, code, language });

  useEffect(() => {
    stateRef.current = { mcq, theory, code, language };
  });

  const goToLogin = useCallback(() => {
    router.push(`/login?next=${encodeURIComponent(path)}`);
  }, [path, router]);

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setCameraOn(false);
  }, []);

  /* ------------------------- apply server state ------------------------- */

  const applyView = useCallback((next: RoomView) => {
    setView(next);
    setStrikes(next.strikes ?? 0);
    if (next.status === "IN_PROGRESS") {
      closedRef.current = false;
      if (typeof next.seconds_left === "number") {
        deadlineRef.current = Date.now() + next.seconds_left * 1000;
        setSecondsLeft(next.seconds_left);
      }
      let localDraft: any = null;
      try {
        const raw = typeof window !== "undefined" ? localStorage.getItem(`evalix_draft_${next.assessment_id}`) : null;
        if (raw) localDraft = JSON.parse(raw);
      } catch { }

      const mergedMcq = { ...(localDraft?.mcq ?? {}), ...(next.saved?.mcq ?? {}) };
      const mergedTheory = { ...(localDraft?.theory ?? {}), ...(next.saved?.theory ?? {}) };
      setMcq(mergedMcq);
      setTheory(mergedTheory);
      const lang = next.saved?.language || localDraft?.language || "python";
      setLanguage(lang);
      setCode(next.saved?.code || localDraft?.code || next.challenge?.starter_code?.[lang] || "");
      setTab(next.format === "MCQ" ? "mcq" : next.format === "THEORY" ? "theory" : next.challenge ? "coding" : "mcq");
    } else {
      closedRef.current = true;
      deadlineRef.current = null;
      stopCamera();
      try {
        if (typeof window !== "undefined") localStorage.removeItem(`evalix_draft_${next.assessment_id}`);
      } catch { }
    }
  }, [stopCamera]);

  /* ------------------------------ first load ------------------------------ */

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await apiFetch(`/api/v1/assessments/${assessmentId}`);
        if (cancelled) return;
        if (res.status === 401) return goToLogin();
        if (!res.ok) {
          setProblem(await apiProblem(res, "This assessment could not be opened."));
          return;
        }
        const data = await res.json();
        if (cancelled) return;
        applyView(data.assessment);
      } catch {
        if (!cancelled) setProblem({ message: "The server could not be reached. Check your connection and retry.", status: 0, code: "NETWORK" });
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [assessmentId, applyView, goToLogin]);

  useEffect(() => stopCamera, [stopCamera]);

  useLive((type, data) => {
    if (
      (type === "assessment:completed" || type === "assessment:updated") &&
      data &&
      (data.assessment_id === assessmentId || data.id === assessmentId)
    ) {
      if (data.status && data.status !== "IN_PROGRESS") {
        closedRef.current = true;
        stopCamera();
        void apiFetch(`/api/v1/assessments/${assessmentId}`).then(async (r) => {
          if (r.ok) applyView((await r.json()).assessment);
        });
      }
    }
  });

  /* ------------------------------ camera ------------------------------ */

  const startCamera = async (): Promise<boolean> => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 320, height: 240, frameRate: { ideal: 15 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOn(true);
      return true;
    } catch {
      return false;
    }
  };

  useEffect(() => {
    if (cameraOn && videoRef.current && streamRef.current && videoRef.current.srcObject !== streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
    }
  }, [cameraOn, view?.status]);

  useEffect(() => {
    if (view?.status === "IN_PROGRESS" && !streamRef.current) {
      void startCamera();
    }
  }, [view?.status]);

  const snapshot = useCallback((vType?: string, vDetail?: string): string | null => {
    try {
      const canvas = document.createElement("canvas");
      canvas.width = 480;
      canvas.height = 320;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;

      ctx.fillStyle = "#161511";
      ctx.fillRect(0, 0, 480, 320);

      const video = videoRef.current;
      if (video && video.readyState >= 2) {
        ctx.drawImage(video, 0, 0, 480, 260);
      } else {
        ctx.fillStyle = "#26241d";
        ctx.fillRect(16, 16, 448, 230);
        ctx.fillStyle = "#dde0b8";
        ctx.font = "bold 15px monospace";
        ctx.fillText("EVALIX PROCTORING SCREENSHOT CAPTURE", 32, 54);
        ctx.fillStyle = "#f4f2ea";
        ctx.font = "13px sans-serif";
        ctx.fillText(`Tab / Window State: ${document.hidden ? "HIDDEN (TAB SWITCHED)" : !document.hasFocus() ? "UNFOCUSED (BROWSER SWITCHED)" : "ACTIVE"}`, 32, 88);
        ctx.fillText(`Fullscreen: ${document.fullscreenElement ? "YES" : "EXITED"}`, 32, 114);
        ctx.fillText(`Active Section: ${activeQRef.current || "assessment"}`, 32, 140);
      }

      // Draw Evidence HUD Footer Bar
      ctx.fillStyle = "#932724";
      ctx.fillRect(0, 260, 480, 60);
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 12px monospace";
      ctx.fillText(`ALERT: ${(vType || "VIOLATION").toUpperCase()} · ${new Date().toLocaleTimeString()}`, 12, 282);
      ctx.font = "11px sans-serif";
      ctx.fillText((vDetail || "Proctoring security event captured").slice(0, 68), 12, 304);

      return canvas.toDataURL("image/jpeg", 0.72);
    } catch {
      return null;
    }
  }, []);

  /* ------------------------------ start ------------------------------ */

  const begin = async () => {
    setStarting(true);
    setStartError(null);
    const camera = await startCamera();
    if (!camera) {
      setBanner("Camera stream unavailable — browser tab & focus proctoring remains active.");
    }
    try {
      if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen().catch(() => { });
      const res = await apiFetch(`/api/v1/assessments/${assessmentId}/start`, { method: "POST" });
      if (res.status === 401) return goToLogin();
      if (!res.ok) {
        setProblem(await apiProblem(res, "The assessment could not be started."));
        stopCamera();
        return;
      }
      applyView((await res.json()).assessment);
    } catch {
      setStartError("The server could not be reached. Try again.");
      stopCamera();
    } finally {
      setStarting(false);
    }
  };

  /* ------------------------------ submit ------------------------------ */

  const submit = useCallback(
    async (reason?: string) => {
      if (submittingRef.current || closedRef.current) return;
      submittingRef.current = true;
      setSubmitting(true);
      setSubmitError(null);
      setConfirmSubmit(false);
      if (reason) setBanner(reason);
      const s = stateRef.current;
      try {
        const res = await apiFetch(`/api/v1/assessments/${assessmentId}/submit`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ source_code: s.code, language: s.language, answers: { mcq: s.mcq, theory: s.theory } }),
        });
        if (res.ok) {
          applyView((await res.json()).assessment);
          if (document.fullscreenElement) document.exitFullscreen().catch(() => { });
        } else {
          setSubmitError((await apiProblem(res, "Submission failed.")).message);
        }
      } catch {
        setSubmitError("The server could not be reached. Your answers are saved; try submitting again.");
      } finally {
        submittingRef.current = false;
        setSubmitting(false);
      }
    },
    [assessmentId, applyView]
  );

  /* ------------------------------ countdown ------------------------------ */

  useEffect(() => {
    if (view?.status !== "IN_PROGRESS") return;
    const timer = window.setInterval(() => {
      if (deadlineRef.current == null) return;
      const left = Math.max(0, Math.round((deadlineRef.current - Date.now()) / 1000));
      setSecondsLeft(left);
      if (left === 0) void submit("Time is up. Your answers were submitted automatically.");
    }, 1000);
    return () => window.clearInterval(timer);
  }, [view?.status, submit]);

  /* ------------------------------ autosave ------------------------------ */

  useEffect(() => {
    if (view?.status !== "IN_PROGRESS") return;
    const every = Math.max(5, view.autosave_seconds ?? 15) * 1000;
    const timer = window.setInterval(async () => {
      if (closedRef.current || submittingRef.current) return;
      const s = stateRef.current;
      try {
        const res = await apiFetch(`/api/v1/assessments/${assessmentId}/autosave`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mcq: s.mcq, theory: s.theory, code: s.code, language: s.language, timings: timingsRef.current }),
        });
        if (!res.ok) return;
        const data = await res.json();
        if (data.closed && data.assessment) {
          applyView(data.assessment);
          return;
        }
        setSavedAt(Date.now());
        if (typeof data.seconds_left === "number") deadlineRef.current = Date.now() + data.seconds_left * 1000;
        if (typeof data.strikes === "number") setStrikes(data.strikes);
      } catch {
        /* offline: the next tick retries and the server keeps the last saved state */
      }
    }, every);
    return () => window.clearInterval(timer);
  }, [view?.status, view?.autosave_seconds, assessmentId, applyView]);

  /* Time spent per question, in whole seconds, for the recruiter report. */
  useEffect(() => {
    if (view?.status !== "IN_PROGRESS") return;
    const timer = window.setInterval(() => {
      const q = activeQRef.current;
      if (q) timingsRef.current[q] = (timingsRef.current[q] ?? 0) + 1;
    }, 1000);
    return () => window.clearInterval(timer);
  }, [view?.status]);

  /* Persist answers to client local storage for crash/grace recovery (FR-2.9) */
  useEffect(() => {
    if (view?.status !== "IN_PROGRESS") return;
    try {
      if (typeof window !== "undefined") {
        localStorage.setItem(
          `evalix_draft_${assessmentId}`,
          JSON.stringify({ mcq, theory, code, language, timestamp: Date.now() })
        );
      }
    } catch { }
  }, [view?.status, assessmentId, mcq, theory, code, language]);

  /* ------------------------------ proctoring ------------------------------ */

  const reportViolation = useCallback(
    async (type: string, detail: string) => {
      if (closedRef.current) return;
      const last = lastEventRef.current[type] ?? 0;
      if (Date.now() - last < 2000) return;
      lastEventRef.current[type] = Date.now();
      setBanner(detail);
      window.setTimeout(() => setBanner(null), 7000);
      const snap = snapshot(type, detail);
      try {
        const res = await apiFetch(`/api/v1/assessments/${assessmentId}/proctor-event`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ type, detail, snapshot_base64: snap }),
        });
        if (!res.ok) return;
        const data = await res.json();
        if (typeof data.strikes === "number") setStrikes(data.strikes);
        if (data.terminate && data.assessment) {
          applyView(data.assessment);
          if (document.fullscreenElement) document.exitFullscreen().catch(() => { });
        }
      } catch {
        /* the server keeps counting even if this report is lost */
      }
    },
    [assessmentId, applyView, snapshot]
  );

  useEffect(() => {
    if (view?.status !== "IN_PROGRESS") return;
    const onVisibility = () => {
      if (document.hidden || document.visibilityState === "hidden") {
        void reportViolation("tab_switch", "Tab switch detected: candidate switched away from the assessment tab.");
      }
    };
    const onBlur = () => {
      window.setTimeout(() => {
        if (document.hidden) {
          void reportViolation("tab_switch", "Tab switch detected: candidate switched away from the assessment tab.");
        } else if (!document.hasFocus()) {
          void reportViolation("browser_switch", "Browser/window switch detected: assessment window lost focus.");
        }
      }, 150);
    };
    const onFullscreen = () => {
      if (!document.fullscreenElement) void reportViolation("fullscreen_exit", "Candidate exited full-screen lock mode.");
    };
    const onContextMenu = (e: MouseEvent) => {
      e.preventDefault();
      void reportViolation("right_click", "Right-click context menu attempt blocked.");
    };
    const onCopyPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inEditor = target?.closest("textarea, input, [contenteditable='true']");
      if (!inEditor || e.type === "paste") {
        e.preventDefault();
        void reportViolation("clipboard_action", `Restricted ${e.type} clipboard action blocked.`);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        e.key === "F12" ||
        (e.ctrlKey && e.shiftKey && (e.key === "I" || e.key === "J" || e.key === "C" || e.key === "i" || e.key === "j" || e.key === "c")) ||
        (e.ctrlKey && (e.key === "u" || e.key === "U" || e.key === "p" || e.key === "P" || e.key === "s" || e.key === "S")) ||
        e.key === "PrintScreen" ||
        e.key === "Meta" ||
        (e.altKey && e.key === "Tab")
      ) {
        e.preventDefault();
        void reportViolation(
          e.key === "PrintScreen" ? "screen_record_detected" : "devtools_shortcut",
          `Restricted key combination (${e.key}) blocked.`
        );
      }
    };

    // Intercept screen sharing / screen recording APIs
    const md = typeof navigator !== "undefined" ? (navigator.mediaDevices as any) : null;
    const origGetDisplayMedia = md && typeof md.getDisplayMedia === "function" ? md.getDisplayMedia.bind(md) : null;
    if (md && origGetDisplayMedia) {
      md.getDisplayMedia = async () => {
        void reportViolation("screen_share_detected", "Unauthorized screen sharing / screen recording attempt blocked.");
        throw new DOMException("Screen sharing is prohibited during a proctored assessment.", "NotAllowedError");
      };
    }

    // Lock attempt permanently if candidate closes the tab
    const onPageHide = () => {
      if (!closedRef.current && !submittingRef.current) {
        try {
          fetch(`/api/v1/assessments/${assessmentId}/abandon`, {
            method: "POST",
            credentials: "include",
            keepalive: true,
          }).catch(() => { });
        } catch { }
      }
    };

    // Continuous focus & screen security polling (catches Alt+Tab, split-screen, multi-monitor, docked DevTools)
    const focusPoll = window.setInterval(() => {
      if (closedRef.current) return;
      if (document.hidden) {
        void reportViolation("tab_switch", "Tab switch detected: assessment tab is hidden.");
      } else if (!document.hasFocus()) {
        void reportViolation("browser_switch", "Browser/window switch detected: assessment window is not focused.");
      }
      if ((window.screen as any)?.isExtended) {
        void reportViolation("screen_share_detected", "Secondary extended monitor detected during proctored session.");
      }
      if (window.outerWidth - window.innerWidth > 220 || window.outerHeight - window.innerHeight > 260) {
        void reportViolation("devtools_open", "Browser developer tools panel open detected.");
      }
    }, 1800);

    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("blur", onBlur);
    window.addEventListener("pagehide", onPageHide);
    document.addEventListener("fullscreenchange", onFullscreen);
    document.addEventListener("contextmenu", onContextMenu);
    document.addEventListener("copy", onCopyPaste);
    document.addEventListener("cut", onCopyPaste);
    document.addEventListener("paste", onCopyPaste);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearInterval(focusPoll);
      if (md && origGetDisplayMedia) {
        md.getDisplayMedia = origGetDisplayMedia;
      }
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("pagehide", onPageHide);
      document.removeEventListener("fullscreenchange", onFullscreen);
      document.removeEventListener("contextmenu", onContextMenu);
      document.removeEventListener("copy", onCopyPaste);
      document.removeEventListener("cut", onCopyPaste);
      document.removeEventListener("paste", onCopyPaste);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [view?.status, reportViolation, assessmentId]);

  /* Camera checks: missing face, multiple people, covered camera, and mobile phone / glowing object detection. */
  useEffect(() => {
    if (view?.status !== "IN_PROGRESS" || !cameraOn) return;
    const timer = window.setInterval(async () => {
      const video = videoRef.current;
      if (!video || video.readyState < 2 || closedRef.current) return;
      try {
        const canvas = document.createElement("canvas");
        canvas.width = 160;
        canvas.height = 120;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        ctx.drawImage(video, 0, 0, 160, 120);
        const px = ctx.getImageData(0, 0, 160, 120).data;
        let brightness = 0;
        let skin = 0;
        let leftSkin = 0;
        let rightSkin = 0;
        let centerSkin = 0;
        let phoneGlowPixels = 0;
        const n = px.length / 4;
        for (let i = 0; i < px.length; i += 4) {
          const pIdx = i / 4;
          const x = pIdx % 160;
          const y = Math.floor(pIdx / 160);
          const r = px[i], g = px[i + 1], b = px[i + 2];
          const luma = 0.299 * r + 0.587 * g + 0.114 * b;
          brightness += luma;
          if (r > 60 && g > 40 && b > 20 && r > g && r > b && Math.abs(r - g) > 15) {
            skin++;
            if (x < 52) leftSkin++;
            else if (x > 108) rightSkin++;
            else centerSkin++;
          }
          // High-luminance blue/white self-illuminated rectangular device screen held in lower/side frame
          if (y > 35 && b > 215 && g > 205 && r > 180 && b >= r) {
            phoneGlowPixels++;
          }
        }
        if (brightness / n < 15) {
          void reportViolation("camera_covered", "The camera lens is covered or blocked.");
          return;
        }
        // Detect glowing phone screen / electronic object held up in front of camera
        if (phoneGlowPixels > 420 && phoneGlowPixels < n * 0.28) {
          void reportViolation("phone_detected", "Electronic screen or mobile phone object detected in camera view.");
          return;
        }
        const Detector = (window as any).FaceDetector;
        if (Detector) {
          try {
            const faces = await new Detector({ fastMode: true, maxDetectedFaces: 4 }).detect(video);
            if (faces.length > 1) {
              void reportViolation("multiple_faces", `${faces.length} people detected in the camera view.`);
              faceMissRef.current = 0;
              return;
            }
            faceMissRef.current = faces.length === 0 ? faceMissRef.current + 1 : 0;
          } catch {
            if (leftSkin > 380 && rightSkin > 380 && centerSkin < 140) {
              void reportViolation("multiple_faces", "Multiple people detected in the camera frame.");
              return;
            }
            faceMissRef.current = skin / n < 0.035 ? faceMissRef.current + 1 : 0;
          }
        } else {
          if (leftSkin > 380 && rightSkin > 380 && centerSkin < 140) {
            void reportViolation("multiple_faces", "Multiple people detected in the camera frame.");
            return;
          }
          faceMissRef.current = skin / n < 0.035 ? faceMissRef.current + 1 : 0;
        }
        if (faceMissRef.current >= 3) {
          faceMissRef.current = 0;
          void reportViolation("face_missing", "Candidate face not visible in the camera frame.");
        }
      } catch {
        /* ignore a single bad frame */
      }
    }, 2800);
    return () => window.clearInterval(timer);
  }, [view?.status, cameraOn, reportViolation]);

  /* ------------------------------ run code ------------------------------ */

  const run = async () => {
    setRunning(true);
    setRunResult(null);
    try {
      const res = await apiFetch(`/api/v1/assessments/${assessmentId}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source_code: code, language }),
      });
      if (res.ok) setRunResult((await res.json()).test_run);
      else setRunResult({ error: (await apiProblem(res, "The code could not be run.")).message });
    } catch {
      setRunResult({ error: "The server could not be reached." });
    } finally {
      setRunning(false);
    }
  };

  const changeLanguage = (next: string) => {
    setLanguage(next);
    const starter = view?.challenge?.starter_code?.[next];
    if (starter && (!code.trim() || code === view?.challenge?.starter_code?.[language])) setCode(starter);
  };

  /* ------------------------------ screens ------------------------------ */

  if (loading) {
    return (
      <Shell>
        <div className="flex flex-col items-center gap-3">
          <Loader2 className="size-8 animate-spin text-[#6f7c3d]" />
          <p className="text-[13.5px] font-medium text-[#716d63]">Opening your assessment</p>
        </div>
      </Shell>
    );
  }

  if (problem) return <ProblemScreen problem={problem} path={path} onRetry={() => window.location.reload()} />;
  if (!view) return null;

  if (view.status === "SCHEDULED") {
    return (
      <Shell>
        <div className="w-full max-w-xl rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-8 shadow-sm">
          <EvalixLogo />
          <h1 className="mt-6 font-serif-display text-[26px] leading-tight text-[#1d1b15]">
            {view.candidate_name ? `${view.candidate_name}, your assessment is ready` : "Your assessment is ready"}
          </h1>
          {view.role && <p className="mt-1 text-[14px] text-[#716d63]">{view.role}</p>}
          <dl className="mt-6 grid grid-cols-2 gap-3 text-[13px]">
            <Fact label="Time allowed" value={`${view.time_limit_minutes} minutes`} />
            <Fact label="Format" value={view.format === "HYBRID" ? "Questions and coding" : view.format.charAt(0) + view.format.slice(1).toLowerCase()} />
            <Fact label="Integrity limit" value={`${view.max_violations} violations`} />
            <Fact label="Camera" value="Required" />
          </dl>
          <ul className="mt-6 space-y-2 text-[13px] leading-relaxed text-[#55524a]">
            <li>The timer starts when you press Start and cannot be paused.</li>
            <li>Stay on this tab and in full screen. Leaving the window, a hidden face or a second person in view is recorded.</li>
            <li>
              {view.zero_tolerance_tab
                ? "Leaving the tab ends the attempt immediately."
                : `Up to ${view.max_violations} violations are tolerated. The next one ends the attempt.`}
            </li>
            <li>Your answers are saved automatically. If your connection drops you can return within a few minutes.</li>
            <li>There is one attempt. A retake needs the recruiter&apos;s approval.</li>
          </ul>
          {startError && (
            <p className="mt-4 rounded-xl border border-[#f5c7c5] bg-[#fbeeed] px-3.5 py-2.5 text-[13px] text-[#932724]">{startError}</p>
          )}
          <button
            type="button"
            onClick={begin}
            disabled={starting}
            className="mt-6 inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#6f7c3d] text-[14px] font-semibold text-white transition-colors hover:bg-[#5a662f] disabled:opacity-60"
          >
            {starting ? <Loader2 className="size-4 animate-spin" /> : <Camera className="size-4" />}
            Allow camera and start
          </button>
        </div>
      </Shell>
    );
  }

  if (view.status !== "IN_PROGRESS") return <ResultScreen view={view} banner={banner} />;

  const mcqList = view.mcq_questions ?? [];
  const theoryList = view.theory_questions ?? [];
  const ch = view.challenge;
  const low = (secondsLeft ?? 0) <= 300;
  const answeredMcq = mcqList.filter((q) => mcq[q.qid] !== undefined).length;
  const answeredTheory = theoryList.filter((q) => (theory[q.qid] ?? "").trim()).length;

  return (
    <div className="flex h-screen flex-col bg-[#f4f2ea] text-[#1d1b15]">
      <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[#e5e2d2] bg-[#fffdf7] px-5">
        <div className="flex min-w-0 items-center gap-3">
          <EvalixLogo />
          <span className="hidden truncate text-[13px] font-semibold sm:inline">{view.role ?? "Assessment"}</span>
        </div>

        <div className="flex items-center rounded-xl border border-[#e5e2d2] bg-[#f4f2ea] p-1">
          {ch && (
            <TabButton active={tab === "coding"} onClick={() => setTab("coding")} icon={Code2} label="Coding" />
          )}
          {mcqList.length > 0 && (
            <TabButton active={tab === "mcq"} onClick={() => setTab("mcq")} icon={HelpCircle} label={`Questions ${answeredMcq}/${mcqList.length}`} />
          )}
          {theoryList.length > 0 && (
            <TabButton active={tab === "theory"} onClick={() => setTab("theory")} icon={BookOpen} label={`Written ${answeredTheory}/${theoryList.length}`} />
          )}
        </div>

        <div className="flex items-center gap-3">
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[13px] font-semibold tabular-nums",
              low ? "border-[#f5c7c5] bg-[#fbeeed] text-[#932724]" : "border-[#e5e2d2] bg-[#fffdf7] text-[#1d1b15]"
            )}
            aria-live="off"
            aria-label="Time remaining"
          >
            <Clock className="size-3.5" aria-hidden />
            {formatClock(secondsLeft ?? 0)}
          </span>
          <span
            className={cn(
              "hidden items-center gap-1.5 rounded-full border px-3 py-1 text-[12px] font-medium md:inline-flex",
              strikes > 0 ? "border-[#f5c7c5] bg-[#fbeeed] text-[#932724]" : "border-[#d6e0aa] bg-[#eef3db] text-[#4d5724]"
            )}
          >
            {strikes > 0 ? <ShieldAlert className="size-3.5" aria-hidden /> : <ShieldCheck className="size-3.5" aria-hidden />}
            {strikes} of {view.max_violations} violations
          </span>
          <button
            type="button"
            onClick={() => setConfirmSubmit(true)}
            disabled={submitting}
            className="inline-flex h-9 items-center gap-2 rounded-full bg-[#6f7c3d] px-4 text-[13px] font-semibold text-white transition-colors hover:bg-[#5a662f] disabled:opacity-60"
          >
            {submitting ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}
            Submit
          </button>
        </div>
      </header>

      {banner && (
        <div role="alert" className="flex items-center justify-center gap-2 bg-[#932724] px-4 py-2 text-[12.5px] font-semibold text-white">
          <AlertTriangle className="size-4 shrink-0" aria-hidden />
          <span>{banner}</span>
        </div>
      )}
      {submitError && (
        <div className="flex items-center justify-between gap-3 border-b border-[#f5c7c5] bg-[#fbeeed] px-6 py-2.5 text-[13px] text-[#932724]">
          <span>{submitError}</span>
          <button type="button" onClick={() => submit()} className="rounded-full bg-[#932724] px-3.5 py-1 text-[11.5px] font-semibold text-white">
            Try again
          </button>
        </div>
      )}

      {tab === "coding" && ch ? (
        <div className="flex flex-1 flex-col overflow-hidden md:flex-row">
          <section className="overflow-y-auto border-b border-[#e5e2d2] bg-[#fffdf7] p-6 md:w-1/2 md:border-b-0 md:border-r">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold uppercase tracking-wider text-[#6f7c3d]">{ch.category}</span>
              <span className="rounded-full bg-[#eef0da] px-2 py-0.5 text-[11px] font-semibold text-[#5a662f]">{ch.difficulty}</span>
            </div>
            <h1 className="mt-2 font-serif-display text-[24px]">{ch.title}</h1>
            <p className="mt-4 whitespace-pre-line text-[13.5px] leading-relaxed text-[#444139]">{ch.description}</p>
            <h2 className="mt-8 border-t border-[#eeece1] pt-5 text-[12px] font-semibold uppercase tracking-wider text-[#716d63]">Examples</h2>
            <div className="mt-3 flex flex-col gap-3">
              {ch.sample_test_cases.map((tc, i) => (
                <div key={tc.id} className="rounded-xl border border-[#eeece1] bg-[#faf8ef] p-3 text-[12.5px]">
                  <div className="font-semibold text-[#6f7c3d]">Example {i + 1}</div>
                  <div className="mt-1 whitespace-pre-wrap font-mono text-[#55524a]">
                    <span className="text-[#8a8578]">Input </span>
                    {tc.stdin}
                  </div>
                  <div className="font-mono text-[#1d1b15]">
                    <span className="text-[#8a8578]">Expected </span>
                    {tc.expected_output}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="flex min-h-[420px] flex-1 flex-col bg-[#1d1b15]">
            <div className="flex h-11 shrink-0 items-center justify-between border-b border-white/10 px-4">
              <select
                aria-label="Language"
                value={language}
                onChange={(e) => changeLanguage(e.target.value)}
                className="rounded-md border border-white/15 bg-white/5 px-2.5 py-1 text-[12px] font-medium text-[#f4f2ea] focus:outline-none"
              >
                {(view.languages ?? ["python", "javascript"]).map((l) => (
                  <option key={l} value={l} className="bg-[#1d1b15]">
                    {LANGUAGE_LABEL[l] ?? l}
                  </option>
                ))}
              </select>
              <div className="flex items-center gap-3">
                {savedAt && <span className="hidden text-[11px] text-[#8a8578] sm:inline">Saved</span>}
                <button
                  type="button"
                  disabled={running || submitting}
                  onClick={run}
                  className="inline-flex items-center gap-1.5 rounded-md bg-white/10 px-3 py-1.5 text-[12px] font-medium text-[#f4f2ea] transition-colors hover:bg-white/15 disabled:opacity-50"
                >
                  {running ? <Loader2 className="size-3 animate-spin" /> : <Play className="size-3 text-[#dde0b8]" />}
                  Run examples
                </button>
              </div>
            </div>
            <textarea
              value={code}
              onChange={(e) => setCode(e.target.value)}
              onFocus={() => (activeQRef.current = "coding")}
              onKeyDown={(e) => {
                if (e.key === "Tab") {
                  e.preventDefault();
                  const t = e.currentTarget;
                  const { selectionStart: a, selectionEnd: b } = t;
                  setCode(code.slice(0, a) + "    " + code.slice(b));
                  requestAnimationFrame(() => t.setSelectionRange(a + 4, a + 4));
                }
              }}
              spellCheck={false}
              aria-label="Code editor"
              className="min-h-[220px] w-full flex-1 resize-none bg-[#1d1b15] p-4 font-mono text-[13px] leading-relaxed text-[#e5e2d2] focus:outline-none"
            />
            <div className="h-44 shrink-0 overflow-y-auto border-t border-white/10 bg-[#14130f] p-3 text-[12.5px]">
              <div className="flex items-center justify-between border-b border-white/10 pb-2 text-[11px] uppercase tracking-wider text-[#8a8578]">
                <span className="flex items-center gap-1.5">
                  <Terminal className="size-3.5" aria-hidden /> Output
                </span>
                {runResult && !runResult.error && (
                  <span className={cn("font-bold", runResult.all_passed ? "text-[#a3b25d]" : "text-[#f5c7c5]")}>
                    {runResult.passed_count} of {runResult.total_test_cases} examples passed
                  </span>
                )}
              </div>
              <div className="mt-2 flex flex-col gap-2 font-mono">
                {!runResult ? (
                  <div className="italic text-[#8a8578]">Run your code against the examples. Hidden cases are checked when you submit.</div>
                ) : runResult.error ? (
                  <div className="text-[#f5c7c5]">{runResult.error}</div>
                ) : (
                  runResult.results?.map((r: any) => (
                    <div
                      key={r.test_case_id}
                      className={cn(
                        "rounded-md border p-2",
                        r.passed ? "border-[#4d5724]/40 bg-[#4d5724]/10 text-[#dde0b8]" : "border-[#932724]/40 bg-[#932724]/10 text-[#f5c7c5]"
                      )}
                    >
                      <div className="flex justify-between">
                        <span className="font-semibold">Example {r.test_case_id}: {r.passed ? "passed" : "failed"}</span>
                        <span className="text-[11px] opacity-75">{r.execution_time_ms} ms</span>
                      </div>
                      {!r.passed && (
                        <div className="mt-1 text-[11.5px] opacity-90">
                          <div>Expected: {r.expected_output}</div>
                          <div>Got: {r.actual_output || r.error || "(no output)"}</div>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          </section>
        </div>
      ) : tab === "mcq" ? (
        <main className="flex-1 overflow-y-auto bg-[#faf8ef] p-6 sm:p-8">
          <div className="mx-auto w-full max-w-3xl space-y-5">
            {mcqList.map((q, idx) => (
              <fieldset
                key={q.qid}
                onFocus={() => (activeQRef.current = q.qid)}
                className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6"
              >
                <legend className="px-1 text-[11px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                  Question {idx + 1} - {q.category}
                </legend>
                <p className="mt-1 text-[15px] font-medium">{q.prompt}</p>
                <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {q.options.map((opt, i) => {
                    const selected = mcq[q.qid] === i;
                    return (
                      <label
                        key={i}
                        className={cn(
                          "flex cursor-pointer items-center gap-3 rounded-xl border p-3.5 text-[13px] transition-colors",
                          selected ? "border-[#6f7c3d] bg-[#eef0da]/60 font-semibold" : "border-[#e5e2d2] bg-[#faf8ef] hover:bg-[#f4f2ea]"
                        )}
                      >
                        <input
                          type="radio"
                          name={q.qid}
                          checked={selected}
                          onChange={() => setMcq((prev) => ({ ...prev, [q.qid]: i }))}
                          className="size-4 accent-[#6f7c3d]"
                        />
                        <span>{opt}</span>
                      </label>
                    );
                  })}
                </div>
              </fieldset>
            ))}
          </div>
        </main>
      ) : (
        <main className="flex-1 overflow-y-auto bg-[#faf8ef] p-6 sm:p-8">
          <div className="mx-auto w-full max-w-3xl space-y-5">
            {theoryList.map((t, idx) => (
              <div key={t.qid} className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                  Question {idx + 1} - {t.category}
                </span>
                {t.title && <h3 className="mt-1 text-[16px] font-semibold">{t.title}</h3>}
                <label htmlFor={`t-${t.qid}`} className="mt-1 block text-[13.5px] text-[#55524a]">
                  {t.prompt}
                </label>
                <textarea
                  id={`t-${t.qid}`}
                  value={theory[t.qid] ?? ""}
                  onFocus={() => (activeQRef.current = t.qid)}
                  onChange={(e) => setTheory((prev) => ({ ...prev, [t.qid]: e.target.value }))}
                  rows={5}
                  placeholder="Write your answer"
                  className="mt-3 w-full rounded-xl border border-[#e5e2d2] bg-[#faf8ef] p-3 text-[13px] focus:border-[#6f7c3d] focus:outline-none"
                />
                <p className="mt-1 text-right text-[11px] text-[#8a8578]">{(theory[t.qid] ?? "").length} characters</p>
              </div>
            ))}
          </div>
        </main>
      )}

      {/* Camera preview */}
      <div className="fixed bottom-4 right-4 z-40 overflow-hidden rounded-xl border border-[#e5e2d2] bg-[#1d1b15] shadow-lg">
        <div className="relative h-24 w-32">
          <video ref={videoRef} autoPlay playsInline muted className="h-full w-full object-cover" />
          <span className="absolute left-1.5 top-1.5 flex items-center gap-1 rounded-full bg-[#1d1b15]/80 px-2 py-0.5 text-[10px] font-semibold text-[#dde0b8]">
            <span className="size-1.5 animate-pulse rounded-full bg-red-500" aria-hidden />
            Recording
          </span>
        </div>
      </div>

      {confirmSubmit && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label="Confirm submission">
          <div className="w-full max-w-md rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <h2 className="font-serif-display text-[20px]">Submit your assessment?</h2>
              <button type="button" onClick={() => setConfirmSubmit(false)} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-[#8a8578] hover:bg-[#eeece1]">
                <X className="size-4" />
              </button>
            </div>
            <p className="mt-2 text-[13.5px] leading-relaxed text-[#55524a]">
              {mcqList.length > 0 && <>You have answered {answeredMcq} of {mcqList.length} questions. </>}
              {theoryList.length > 0 && <>{answeredTheory} of {theoryList.length} written answers are filled in. </>}
              Once submitted you cannot return to the assessment.
            </p>
            <div className="mt-5 flex justify-end gap-3">
              <button type="button" onClick={() => setConfirmSubmit(false)} className="rounded-full border border-[#e5e2d2] px-4 py-2 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]">
                Keep working
              </button>
              <button type="button" onClick={() => submit()} className="rounded-full bg-[#6f7c3d] px-5 py-2 text-[13px] font-semibold text-white hover:bg-[#5a662f]">
                Submit now
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------ pieces ------------------------------ */

function Shell({ children }: { children: React.ReactNode }) {
  return <div className="flex min-h-screen items-center justify-center bg-[#faf8ef] px-4 py-10">{children}</div>;
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-[#eeece1] bg-[#faf8ef] p-3">
      <dt className="text-[11.5px] text-[#8a8578]">{label}</dt>
      <dd className="mt-0.5 font-semibold text-[#1d1b15]">{value}</dd>
    </div>
  );
}

function TabButton({
  active,
  onClick,
  icon: Icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ComponentType<{ className?: string }>;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "flex items-center gap-1.5 rounded-lg px-3 py-1 text-[12px] font-semibold transition-colors",
        active ? "bg-[#fffdf7] text-[#1d1b15] shadow-xs" : "text-[#716d63] hover:text-[#1d1b15]"
      )}
    >
      <Icon className="size-3.5" />
      {label}
    </button>
  );
}

function ProblemScreen({ problem, path, onRetry }: { problem: ApiProblem; path: string; onRetry: () => void }) {
  const router = useRouter();
  const mismatch = problem.code === "ACCOUNT_MISMATCH";
  const viewOnly = problem.code === "RECRUITER_VIEW_ONLY";
  const closed = problem.code === "CANDIDATE_REJECTED" || problem.code === "LINK_EXPIRED";

  const switchAccount = async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      /* continue to sign-in either way */
    }
    router.push(`/login?next=${encodeURIComponent(path)}`);
    router.refresh();
  };

  return (
    <Shell>
      <div className="w-full max-w-lg rounded-3xl border border-[#f5c7c5] bg-[#fffdf7] p-8 text-center shadow-sm">
        <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-[#fbeeed] text-[#932724]">
          {mismatch ? <ShieldAlert className="size-7" /> : <XCircle className="size-7" />}
        </div>
        <h1 className="mt-5 font-serif-display text-[24px] text-[#1d1b15]">
          {mismatch ? "This link belongs to another account" : viewOnly ? "Candidate room" : closed ? "This link is closed" : "Assessment unavailable"}
        </h1>
        <p className="mt-3 text-[14px] leading-relaxed text-[#55524a]">{problem.message}</p>
        {mismatch && problem.emailHint && (
          <p className="mt-3 text-[13.5px] text-[#1d1b15]">
            It was issued for <strong>{problem.emailHint}</strong>.
          </p>
        )}
        <div className="mt-7 flex flex-col items-center justify-center gap-3 sm:flex-row">
          {mismatch && (
            <button type="button" onClick={switchAccount} className="inline-flex h-10 w-full items-center justify-center rounded-full bg-[#1d1b15] px-6 text-[13px] font-semibold text-white hover:bg-[#333] sm:w-auto">
              Sign out and use the right account
            </button>
          )}
          {!mismatch && !viewOnly && !closed && (
            <button type="button" onClick={onRetry} className="inline-flex h-10 w-full items-center justify-center rounded-full bg-[#1d1b15] px-6 text-[13px] font-semibold text-white hover:bg-[#333] sm:w-auto">
              Try again
            </button>
          )}
          <Link
            href={viewOnly ? "/dashboard" : "/portal"}
            className="inline-flex h-10 w-full items-center justify-center rounded-full border border-[#e5e2d2] bg-white px-6 text-[13px] font-semibold text-[#55524a] hover:bg-[#faf8ef] sm:w-auto"
          >
            {viewOnly ? "Go to dashboard" : "Go to my portal"}
          </Link>
        </div>
      </div>
    </Shell>
  );
}

function ResultScreen({ view, banner }: { view: RoomView; banner: string | null }) {
  const invalid = view.status === "INVALIDATED";
  const expired = view.status === "EXPIRED";
  const passed = view.outcome === "PASSED";
  const sections = Object.entries(view.section_scores ?? {});
  const reasonText =
    view.submit_reason === "time_expired"
      ? "Time ran out, so your saved answers were submitted automatically."
      : view.submit_reason === "disconnected"
        ? "Your connection was lost for too long, so your saved answers were submitted."
        : null;

  return (
    <Shell>
      <div className={cn("w-full max-w-lg rounded-3xl border bg-[#fffdf7] p-8 text-center shadow-sm", invalid ? "border-[#f5c7c5]" : passed ? "border-[#d6e0aa]" : "border-[#e5e2d2]")}>
        <div className={cn("mx-auto grid size-14 place-items-center rounded-2xl", invalid || expired ? "bg-[#fbeeed] text-[#932724]" : "bg-[#eef3db] text-[#4d5724]")}>
          {invalid || expired ? <ShieldAlert className="size-7" /> : <CheckCircle2 className="size-7" />}
        </div>
        <h1 className="mt-5 font-serif-display text-[26px] leading-tight text-[#1d1b15]">
          {invalid ? "Your attempt was ended" : expired ? "This link has expired" : "Assessment submitted"}
        </h1>
        <p className="mt-3 text-[14px] leading-relaxed text-[#55524a]">
          {invalid
            ? view.invalidation_reason ?? "The integrity limit for this assessment was exceeded."
            : expired
              ? "The link was not used in time. Ask the recruiter for a new one."
              : "Your answers were received and graded. The recruiter will review the result and contact you about the next step."}
        </p>
        {reasonText && !invalid && <p className="mt-2 text-[13px] text-[#716d63]">{reasonText}</p>}
        {banner && invalid && <p className="mt-2 text-[12.5px] text-[#932724]">{banner}</p>}

        {!expired && (
          <div className="mt-6 grid grid-cols-2 gap-3 text-left">
            <div className="rounded-2xl border border-[#eeece1] bg-[#faf8ef] p-4">
              <span className="text-[12px] text-[#8a8578]">Score</span>
              <div className="mt-1 text-[26px] font-bold text-[#1d1b15]">{invalid ? 0 : view.total_score ?? 0}%</div>
            </div>
            <div className="rounded-2xl border border-[#eeece1] bg-[#faf8ef] p-4">
              <span className="text-[12px] text-[#8a8578]">Violations</span>
              <div className={cn("mt-1 text-[26px] font-bold", view.strikes > 0 ? "text-[#932724]" : "text-[#1d1b15]")}>{view.strikes}</div>
            </div>
          </div>
        )}
        {!invalid && sections.length > 0 && (
          <ul className="mt-4 space-y-1.5 text-left text-[13px]">
            {sections.map(([key, score]) => (
              <li key={key} className="flex items-center justify-between rounded-lg border border-[#eeece1] px-3 py-2">
                <span className="text-[#55524a]">{SECTION_LABEL[key] ?? key}</span>
                <span className="font-semibold">{score}%</span>
              </li>
            ))}
          </ul>
        )}
        <Link href="/portal" className="mt-7 inline-flex h-11 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-8 text-[14px] font-semibold text-white transition-colors hover:bg-[#5a662f]">
          Back to my portal
          <ArrowRight className="size-4" aria-hidden />
        </Link>
      </div>
    </Shell>
  );
}
