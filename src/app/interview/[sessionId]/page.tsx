"use client";

/* ------------------------------------------------------------------ */
/* Candidate AI Video Interview Meeting Room                           */
/*                                                                     */
/* Full-featured, responsive WebRTC video meeting cockpit with:        */
/* - Pre-join Greenroom camera & microphone hardware check             */
/* - Split-stage 2-tile video grid (AI Interviewer + Candidate HD Cam) */
/* - Flicker-free MediaStream binding & mirror view                    */
/* - Live SpeechSynthesis voice output & SpeechRecognition dictation   */
/* - Instant, detailed multi-dimensional AI feedback scorecard         */
/* ------------------------------------------------------------------ */

import { use, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Award,
  Bot,
  CheckCircle2,
  Clock,
  Code2,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  Play,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  User,
  Video as VideoIcon,
  VideoOff,
  Volume2,
  VolumeX,
  XCircle,
} from "lucide-react";
import { EvalixLogo } from "@/components/landing/shared";
import { ScoreRing } from "@/components/dashboard/charts";
import { cn } from "@/lib/utils";
import { apiFetch, apiProblem, type ApiProblem } from "@/lib/api-client";
import { useLive } from "@/lib/live";

/* ------------------------------ types ------------------------------ */

interface Turn {
  id: string;
  role: "assistant" | "user";
  content: string;
  timestamp: string;
  question_index?: number;
}
interface Question {
  id: string;
  text: string;
  topic: string;
  question_type: "spoken" | "theoretical" | "coding";
}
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
interface Scorecard {
  overall_score: number;
  technical_score: number;
  communication_score: number;
  problem_solving_score: number;
  verdict: string;
  recommendation: string;
  rationale?: string;
  quote?: string;
  strengths: string[];
  improvements: string[];
  question_evaluations?: QuestionEval[];
}
interface SessionView {
  session_id: string;
  candidate_name?: string;
  role_title?: string;
  status: "READY" | "IN_PROGRESS" | "COMPLETED" | "EXPIRED";
  modality: "text" | "audio" | "video";
  round_type?: "technical" | "hr";
  interviewer_mode?: "ai" | "human_peerjs" | "human_jitsi";
  jitsi_room?: string;
  recruiter_peer_id?: string | null;
  candidate_peer_id?: string | null;
  recording_url?: string | null;
  is_recruiter?: boolean;
  proctor_strikes?: number;
  question_seconds?: number;
  total_questions: number;
  current_question_index: number;
  all_answered: boolean;
  question: Question | null;
  seconds_left: number | null;
  retry_available: boolean;
  transcript: Turn[];
  feedback_shared?: boolean;
  scorecard?: Scorecard;
}

const SUPPORTED_LANGUAGES = [
  { code: "en-US", label: "English (US)" },
  { code: "en-IN", label: "English (India)" },
  { code: "hi-IN", label: "हिन्दी (Hindi)" },
  { code: "es-ES", label: "Español (Spanish)" },
  { code: "fr-FR", label: "Français (French)" },
  { code: "de-DE", label: "Deutsch (German)" },
  { code: "ja-JP", label: "日本語 (Japanese)" },
  { code: "pt-BR", label: "Português (Portuguese)" },
  { code: "ar-SA", label: "العربية (Arabic)" },
  { code: "zh-CN", label: "中文 (Mandarin)" },
];

const clock = (total: number) =>
  `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;

/* ------------------------------ page ------------------------------ */

export default function InterviewRoomPage({
  params,
}: {
  params: Promise<{ sessionId: string }>;
}) {
  const { sessionId } = use(params);
  const router = useRouter();
  const path = `/interview/${sessionId}`;

  const [session, setSession] = useState<SessionView | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [gate, setGate] = useState<{ url: string | null } | null>(null);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);

  const [answer, setAnswer] = useState("");
  const [sending, setSending] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  const [micOn, setMicOn] = useState(true);
  const [cameraOn, setCameraOn] = useState(true);
  const [speakerOn, setSpeakerOn] = useState(true);
  const [dictating, setDictating] = useState(false);
  const [aiSpeaking, setAiSpeaking] = useState(false);
  const [mediaReady, setMediaReady] = useState(false);
  const [mediaError, setMediaError] = useState<string | null>(null);
  const [lang, setLang] = useState("en-US");
  const [liveCaption, setLiveCaption] = useState<string>("");
  const [captionSpeaker, setCaptionSpeaker] = useState<"ai" | "user">("ai");
  const [proctorAlert, setProctorAlert] = useState<string | null>(null);
  const [useJitsiMulti, setUseJitsiMulti] = useState(false);
  const [peerConnected, setPeerConnected] = useState(false);
  const [hostQuestion, setHostQuestion] = useState("");
  const [hostScore, setHostScore] = useState<number>(85);
  const [hostNotes, setHostNotes] = useState("");
  const [recordingSavedUrl, setRecordingSavedUrl] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const remoteVideoRef = useRef<HTMLVideoElement | null>(null);
  const lobbyVideoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const remoteStreamRef = useRef<MediaStream | null>(null);
  const peerRef = useRef<any>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const recognitionRef = useRef<any>(null);
  const silenceTimerRef = useRef<number | null>(null);
  const faceMissRef = useRef(0);
  const deadlineRef = useRef<number | null>(null);
  const answerRef = useRef("");
  const sendingRef = useRef(false);
  const finishingRef = useRef(false);
  const spokenRef = useRef<string>("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    answerRef.current = answer;
  }, [answer]);

  const goToLogin = useCallback(() => {
    router.push(`/login?next=${encodeURIComponent(path)}`);
  }, [path, router]);

  const stopMedia = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setMediaReady(false);
    try {
      recognitionRef.current?.abort();
    } catch {
      /* not running */
    }
    recognitionRef.current = null;
    setDictating(false);
    setAiSpeaking(false);
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  useEffect(() => () => stopMedia(), [stopMedia]);

  /* Attach MediaStream to video element without re-assigning on every render */
  const bindVideoElement = useCallback((el: HTMLVideoElement | null) => {
    videoRef.current = el;
    if (el && streamRef.current && el.srcObject !== streamRef.current) {
      el.srcObject = streamRef.current;
    }
  }, []);

  const bindLobbyVideoElement = useCallback((el: HTMLVideoElement | null) => {
    lobbyVideoRef.current = el;
    if (el && streamRef.current && el.srcObject !== streamRef.current) {
      el.srcObject = streamRef.current;
    }
  }, []);

  useEffect(() => {
    if (videoRef.current && streamRef.current && videoRef.current.srcObject !== streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
    }
    if (
      lobbyVideoRef.current &&
      streamRef.current &&
      lobbyVideoRef.current.srcObject !== streamRef.current
    ) {
      lobbyVideoRef.current.srcObject = streamRef.current;
    }
  }, [mediaReady, session?.status, cameraOn]);

  /* ----------------------------- apply state ----------------------------- */

  const apply = useCallback(
    (next: SessionView) => {
      setSession(next);
      if (next.status !== "IN_PROGRESS") {
        deadlineRef.current = null;
      } else if (typeof next.seconds_left === "number") {
        deadlineRef.current = Date.now() + next.seconds_left * 1000;
        setSecondsLeft(next.seconds_left);
      } else {
        deadlineRef.current = null;
      }
      if (next.status === "COMPLETED") stopMedia();
    },
    [stopMedia]
  );

  /* ------------------------------ first load ------------------------------ */

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await apiFetch(`/api/v1/interviews/${sessionId}`);
        if (cancelled) return;
        if (res.status === 401) return goToLogin();
        if (!res.ok) {
          setProblem(await apiProblem(res, "This interview could not be opened."));
          return;
        }
        const data = await res.json();
        if (cancelled) return;
        if (data.assessment_required) {
          setGate({ url: data.assessment_url ?? null });
        }
        apply(data.session);
      } catch {
        if (!cancelled)
          setProblem({
            message: "The server could not be reached. Check your connection and retry.",
            status: 0,
            code: "NETWORK",
          });
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [sessionId, apply, goToLogin]);

  useLive((type, data) => {
    if (
      (type === "interview:completed" || type === "interview:message") &&
      data &&
      (data.session_id === sessionId || data.id === sessionId)
    ) {
      void apiFetch(`/api/v1/interviews/${sessionId}`).then(async (r) => {
        if (r.ok) apply((await r.json()).session);
      });
    }
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [session?.transcript.length]);

  /* ------------------------------ proctoring ------------------------------ */
  const lastProctorRef = useRef<Record<string, number>>({});

  const captureInterviewSnapshot = useCallback((vType: string, vDetail: string): string | null => {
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
        ctx.fillText("EVALIX INTERVIEW PROCTORING SNAPSHOT", 28, 54);
        ctx.fillStyle = "#f4f2ea";
        ctx.font = "13px sans-serif";
        ctx.fillText(
          `Window State: ${document.hidden ? "TAB SWITCHED" : !document.hasFocus() ? "BROWSER SWITCHED" : "ACTIVE"}`,
          28,
          90
        );
        ctx.fillText(`Session: ${sessionId}`, 28, 118);
      }

      ctx.fillStyle = "#932724";
      ctx.fillRect(0, 260, 480, 60);
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 12px monospace";
      ctx.fillText(`INTERVIEW ALERT: ${vType.toUpperCase()} · ${new Date().toLocaleTimeString()}`, 12, 282);
      ctx.font = "11px sans-serif";
      ctx.fillText(vDetail.slice(0, 68), 12, 304);
      return canvas.toDataURL("image/jpeg", 0.72);
    } catch {
      return null;
    }
  }, [sessionId]);

  const reportInterviewProctor = useCallback(
    async (type: string, detail: string) => {
      if (session?.status !== "IN_PROGRESS" || session?.is_recruiter) return;
      const now = Date.now();
      if (now - (lastProctorRef.current[type] ?? 0) < 2200) return;
      lastProctorRef.current[type] = now;
      setProctorAlert(detail);
      window.setTimeout(() => setProctorAlert(null), 5500);
      const snap = captureInterviewSnapshot(type, detail);
      try {
        await apiFetch(`/api/v1/interviews/${sessionId}/proctor-event`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ type, detail, snapshot_base64: snap }),
        });
      } catch {
        /* non-blocking */
      }
    },
    [session?.status, session?.is_recruiter, sessionId, captureInterviewSnapshot]
  );

  useEffect(() => {
    if (session?.status !== "IN_PROGRESS" || session?.is_recruiter) return;
    const onVis = () => {
      if (document.hidden || document.visibilityState === "hidden") {
        void reportInterviewProctor("tab_switch", "Tab switch detected during live interview.");
      }
    };
    const onBlur = () => {
      window.setTimeout(() => {
        if (document.hidden) {
          void reportInterviewProctor("tab_switch", "Tab switch detected during live interview.");
        } else if (!document.hasFocus()) {
          void reportInterviewProctor("browser_switch", "Browser/window switch detected during live interview.");
        }
      }, 150);
    };
    const onContextMenu = (e: MouseEvent) => {
      e.preventDefault();
      void reportInterviewProctor("right_click", "Right-click context menu blocked during interview.");
    };
    const onCopyPaste = (e: ClipboardEvent) => {
      e.preventDefault();
      void reportInterviewProctor("clipboard_action", `Restricted ${e.type} action blocked during interview.`);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        e.key === "F12" ||
        (e.ctrlKey && e.shiftKey && (e.key === "I" || e.key === "J" || e.key === "C" || e.key === "i" || e.key === "j" || e.key === "c")) ||
        (e.ctrlKey && (e.key === "u" || e.key === "U" || e.key === "p" || e.key === "P" || e.key === "s" || e.key === "S")) ||
        e.key === "PrintScreen"
      ) {
        e.preventDefault();
        void reportInterviewProctor(
          e.key === "PrintScreen" ? "screen_record_detected" : "devtools_shortcut",
          `Restricted shortcut (${e.key}) blocked.`
        );
      }
    };

    const md = typeof navigator !== "undefined" ? (navigator.mediaDevices as any) : null;
    const origGetDisplayMedia = md && typeof md.getDisplayMedia === "function" ? md.getDisplayMedia.bind(md) : null;
    if (md && origGetDisplayMedia) {
      md.getDisplayMedia = async () => {
        void reportInterviewProctor("screen_share_detected", "Unauthorized screen recording / sharing attempt blocked.");
        throw new DOMException("Screen sharing is prohibited during a proctored interview.", "NotAllowedError");
      };
    }

    const onPageHide = () => {
      if (!finishingRef.current && session?.status === "IN_PROGRESS") {
        try {
          fetch(`/api/v1/interviews/${sessionId}/abandon`, {
            method: "POST",
            credentials: "include",
            keepalive: true,
          }).catch(() => { });
        } catch { }
      }
    };

    const poll = window.setInterval(() => {
      if (document.hidden) {
        void reportInterviewProctor("tab_switch", "Tab switch detected: interview tab is hidden.");
      } else if (!document.hasFocus()) {
        void reportInterviewProctor("browser_switch", "Browser/window switch detected: interview window lost focus.");
      }
      if ((window.screen as any)?.isExtended) {
        void reportInterviewProctor("screen_share_detected", "Secondary extended display detected.");
      }
      if (window.outerWidth - window.innerWidth > 220 || window.outerHeight - window.innerHeight > 260) {
        void reportInterviewProctor("devtools_open", "Developer tools open detected during interview.");
      }
    }, 2000);

    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("blur", onBlur);
    window.addEventListener("pagehide", onPageHide);
    document.addEventListener("contextmenu", onContextMenu);
    document.addEventListener("copy", onCopyPaste);
    document.addEventListener("paste", onCopyPaste);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearInterval(poll);
      if (md && origGetDisplayMedia) {
        md.getDisplayMedia = origGetDisplayMedia;
      }
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("pagehide", onPageHide);
      document.removeEventListener("contextmenu", onContextMenu);
      document.removeEventListener("copy", onCopyPaste);
      document.removeEventListener("paste", onCopyPaste);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [session?.status, session?.is_recruiter, reportInterviewProctor, sessionId]);

  /* Camera Object (Phone / Secondary Screen) & Multiple People Detection during Interview */
  useEffect(() => {
    if (session?.status !== "IN_PROGRESS" || !cameraOn || session?.is_recruiter) return;
    const camTimer = window.setInterval(async () => {
      const video = videoRef.current;
      if (!video || video.readyState < 2) return;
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
        let phoneGlow = 0;
        const n = px.length / 4;
        for (let i = 0; i < px.length; i += 4) {
          const pIdx = i / 4;
          const x = pIdx % 160;
          const y = Math.floor(pIdx / 160);
          const r = px[i], g = px[i + 1], b = px[i + 2];
          brightness += 0.299 * r + 0.587 * g + 0.114 * b;
          if (r > 60 && g > 40 && b > 20 && r > g && r > b && Math.abs(r - g) > 15) {
            skin++;
            if (x < 52) leftSkin++;
            else if (x > 108) rightSkin++;
            else centerSkin++;
          }
          if (y > 35 && b > 215 && g > 205 && r > 180 && b >= r) phoneGlow++;
        }
        if (brightness / n < 15) {
          void reportInterviewProctor("camera_covered", "Camera lens covered or blocked during interview.");
          return;
        }
        if (phoneGlow > 420 && phoneGlow < n * 0.28) {
          void reportInterviewProctor("phone_detected", "Mobile phone or electronic device detected in camera view.");
          return;
        }
        const Detector = (window as any).FaceDetector;
        if (Detector) {
          try {
            const faces = await new Detector({ fastMode: true, maxDetectedFaces: 4 }).detect(video);
            if (faces.length > 1) {
              void reportInterviewProctor("multiple_faces", `${faces.length} people detected in camera view.`);
              faceMissRef.current = 0;
              return;
            }
            faceMissRef.current = faces.length === 0 ? faceMissRef.current + 1 : 0;
          } catch {
            if (leftSkin > 380 && rightSkin > 380 && centerSkin < 140) {
              void reportInterviewProctor("multiple_faces", "Multiple people detected in camera frame.");
              return;
            }
            faceMissRef.current = skin / n < 0.035 ? faceMissRef.current + 1 : 0;
          }
        } else {
          if (leftSkin > 380 && rightSkin > 380 && centerSkin < 140) {
            void reportInterviewProctor("multiple_faces", "Multiple people detected in camera frame.");
            return;
          }
          faceMissRef.current = skin / n < 0.035 ? faceMissRef.current + 1 : 0;
        }
        if (faceMissRef.current >= 3) {
          faceMissRef.current = 0;
          void reportInterviewProctor("face_missing", "Candidate face missing from camera frame.");
        }
      } catch { }
    }, 3000);
    return () => window.clearInterval(camTimer);
  }, [session?.status, session?.is_recruiter, cameraOn, reportInterviewProctor]);

  /* ------------------------------ media, recording & WebRTC ------------------------------ */

  const startRecordingStream = useCallback((stream: MediaStream) => {
    if (mediaRecorderRef.current || typeof MediaRecorder === "undefined") return;
    try {
      const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
        ? "video/webm;codecs=vp8,opus"
        : MediaRecorder.isTypeSupported("video/webm")
          ? "video/webm"
          : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      recordedChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) recordedChunksRef.current.push(ev.data);
      };
      recorder.start(2000);
      mediaRecorderRef.current = recorder;
    } catch {
      /* browser recorder fallback */
    }
  }, []);

  const uploadRecordedInterview = useCallback(async (): Promise<string | null> => {
    if (recordingSavedUrl) return recordingSavedUrl;
    const rec = mediaRecorderRef.current;
    if (rec && rec.state !== "inactive") {
      await new Promise<void>((resolve) => {
        rec.onstop = () => resolve();
        try {
          rec.stop();
        } catch {
          resolve();
        }
      });
    }
    mediaRecorderRef.current = null;
    if (recordedChunksRef.current.length === 0) return null;
    try {
      const blob = new Blob(recordedChunksRef.current, { type: "video/webm" });
      if (blob.size < 256) return null;
      const file = new File([blob], `interview-${sessionId}.webm`, { type: "video/webm" });
      const { uploadFileToServer } = await import("@/lib/upload");
      const uploaded = await uploadFileToServer(file, "recordings");
      setRecordingSavedUrl(uploaded.fileUrl);
      await apiFetch(`/api/v1/interviews/${sessionId}/recording`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recording_url: uploaded.fileUrl }),
      });
      return uploaded.fileUrl;
    } catch {
      return null;
    }
  }, [recordingSavedUrl, sessionId]);

  const acquireMedia = useCallback(async (modality: "audio" | "video"): Promise<boolean> => {
    setMediaError(null);
    if (streamRef.current) {
      setMediaReady(true);
      return true;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video:
          modality === "video"
            ? { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" }
            : false,
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      streamRef.current = stream;
      setMediaReady(true);
      setCameraOn(modality === "video" && stream.getVideoTracks().length > 0);
      setMicOn(stream.getAudioTracks().length > 0);
      if (videoRef.current) videoRef.current.srcObject = stream;
      if (lobbyVideoRef.current) lobbyVideoRef.current.srcObject = stream;
      return true;
    } catch (err: any) {
      setMediaError(
        err?.name === "NotAllowedError"
          ? "Camera or microphone permission was declined. Please enable microphone & camera access for the live interview call."
          : "No camera or microphone was detected."
      );
      return false;
    }
  }, []);

  /* Pre-acquire camera preview in READY lobby or IN_PROGRESS room & start MediaRecorder */
  useEffect(() => {
    if (
      (session?.status === "READY" || session?.status === "IN_PROGRESS") &&
      !streamRef.current &&
      session.modality !== "text"
    ) {
      void acquireMedia(session.modality).then((ok) => {
        if (ok && session?.status === "IN_PROGRESS" && streamRef.current && !session.is_recruiter) {
          startRecordingStream(streamRef.current);
        }
      });
    } else if (session?.status === "IN_PROGRESS" && streamRef.current && !mediaRecorderRef.current && !session.is_recruiter) {
      startRecordingStream(streamRef.current);
    }
  }, [session?.status, session?.modality, session?.is_recruiter, acquireMedia, startRecordingStream]);

  /* PeerJS 1-on-1 Live WebRTC Connection for HR / Recruiter Live Call */
  useEffect(() => {
    if (
      session?.status !== "IN_PROGRESS" ||
      session?.interviewer_mode !== "human_peerjs" ||
      useJitsiMulti ||
      !streamRef.current
    ) {
      return;
    }
    let active = true;
    (async () => {
      try {
        const PeerModule = await import("peerjs");
        const PeerClass = PeerModule.default || PeerModule.Peer;
        if (!active || peerRef.current) return;
        const peer = new PeerClass();
        peerRef.current = peer;

        peer.on("open", async (myPeerId: string) => {
          if (!active) return;
          const res = await apiFetch(`/api/v1/interviews/${sessionId}/webrtc-signal`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              peer_id: myPeerId,
              role: session.is_recruiter ? "recruiter" : "candidate",
            }),
          });
          if (res.ok) {
            const sig = await res.json();
            const targetPeer = session.is_recruiter ? sig.candidate_peer_id : sig.recruiter_peer_id;
            if (targetPeer && targetPeer !== myPeerId && streamRef.current) {
              const call = peer.call(targetPeer, streamRef.current);
              call?.on("stream", (remoteStream: MediaStream) => {
                remoteStreamRef.current = remoteStream;
                setPeerConnected(true);
                if (remoteVideoRef.current) remoteVideoRef.current.srcObject = remoteStream;
              });
            }
          }
        });

        peer.on("call", (call: any) => {
          if (streamRef.current) {
            call.answer(streamRef.current);
            call.on("stream", (remoteStream: MediaStream) => {
              remoteStreamRef.current = remoteStream;
              setPeerConnected(true);
              if (remoteVideoRef.current) remoteVideoRef.current.srcObject = remoteStream;
            });
          }
        });
      } catch {
        /* fallback to Jitsi if public PeerJS broker is unreachable */
      }
    })();

    return () => {
      active = false;
      try {
        peerRef.current?.destroy();
      } catch { }
      peerRef.current = null;
    };
  }, [session?.status, session?.interviewer_mode, session?.is_recruiter, useJitsiMulti, mediaReady, sessionId]);

  useLive((type, data) => {
    if (type === "interview:webrtc_signal" && data?.session_id === sessionId) {
      if (data.question_text) {
        void apiFetch(`/api/v1/interviews/${sessionId}`).then(async (r) => {
          if (r.ok) apply((await r.json()).session);
        });
      }
      if (peerRef.current && streamRef.current && !peerConnected) {
        const targetPeer = session?.is_recruiter ? data.candidate_peer_id : data.recruiter_peer_id;
        if (targetPeer && targetPeer !== peerRef.current.id) {
          try {
            const call = peerRef.current.call(targetPeer, streamRef.current);
            call?.on("stream", (remoteStream: MediaStream) => {
              remoteStreamRef.current = remoteStream;
              setPeerConnected(true);
              if (remoteVideoRef.current) remoteVideoRef.current.srcObject = remoteStream;
            });
          } catch { }
        }
      }
    }
  });

  const send = useCallback(
    async (override?: string) => {
      const text = (override ?? answerRef.current).trim();
      if (!text || sendingRef.current) return;
      sendingRef.current = true;
      setSending(true);
      setActionError(null);
      if (silenceTimerRef.current) {
        window.clearTimeout(silenceTimerRef.current);
        silenceTimerRef.current = null;
      }
      try {
        recognitionRef.current?.stop();
        setDictating(false);
      } catch {
        /* not running */
      }
      try {
        const res = await apiFetch(`/api/v1/interviews/${sessionId}/respond`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        if (res.ok) {
          setAnswer("");
          answerRef.current = "";
          const data = await res.json();
          apply(data.session);
        } else {
          const p = await apiProblem(res, "Your answer could not be processed.");
          if (p.code === "ALREADY_ANSWERED") {
            const fresh = await apiFetch(`/api/v1/interviews/${sessionId}`);
            if (fresh.ok) apply((await fresh.json()).session);
          } else setActionError(p.message);
        }
      } catch {
        setActionError("Connection interrupted while syncing voice response.");
      } finally {
        sendingRef.current = false;
        setSending(false);
      }
    },
    [sessionId, apply]
  );

  const finish = useCallback(async (humanOverrides?: { human_score?: number; human_notes?: string }) => {
    if (finishingRef.current) return;
    finishingRef.current = true;
    setFinishing(true);
    setActionError(null);
    try {
      recognitionRef.current?.stop();
      setDictating(false);
    } catch { }
    const recUrl = await uploadRecordedInterview();
    try {
      const res = await apiFetch(`/api/v1/interviews/${sessionId}/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          recording_url: recUrl,
          force: true,
          ...(humanOverrides || {}),
        }),
      });
      if (res.ok) apply((await res.json()).session);
      else setActionError((await apiProblem(res, "The interview could not be finalized.")).message);
    } catch {
      setActionError("The server could not be reached. Retrying finalization…");
    } finally {
      finishingRef.current = false;
      setFinishing(false);
    }
  }, [sessionId, apply, uploadRecordedInterview]);

  /* Automatically finalize when all questions are answered in AI voice call mode */
  useEffect(() => {
    if (session?.status === "IN_PROGRESS" && session.all_answered && !aiSpeaking && !finishingRef.current && !session.is_recruiter) {
      const t = window.setTimeout(() => {
        void finish();
      }, 1500);
      return () => window.clearTimeout(t);
    }
  }, [session?.status, session?.all_answered, session?.is_recruiter, aiSpeaking, finish]);

  /* Continuous Automatic Voice Call Listener with Live Multi-Language Captions & Silence Auto-Turn */
  const startAutoVoiceListening = useCallback(() => {
    if (
      typeof window === "undefined" ||
      session?.status !== "IN_PROGRESS" ||
      session?.all_answered ||
      sendingRef.current ||
      aiSpeaking
    ) {
      return;
    }
    const Recognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!Recognition) return;

    try {
      recognitionRef.current?.abort();
    } catch { }

    const rec = new Recognition();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = lang;

    rec.onresult = (event: any) => {
      let fullTranscript = "";
      for (let i = 0; i < event.results.length; i++) {
        fullTranscript += event.results[i][0].transcript + " ";
      }
      const cleaned = fullTranscript.trim();
      if (cleaned) {
        setAnswer(cleaned);
        answerRef.current = cleaned;
        setCaptionSpeaker("user");
        setLiveCaption(cleaned);

        // Automatic silence detection: 2.8 seconds after the user finishes a spoken thought, auto-advance like a real call!
        if (silenceTimerRef.current) window.clearTimeout(silenceTimerRef.current);
        if (cleaned.split(/\s+/).length >= 3 && (session?.interviewer_mode || "ai") === "ai") {
          silenceTimerRef.current = window.setTimeout(() => {
            if (!sendingRef.current && answerRef.current.trim().length > 0) {
              void send(answerRef.current.trim());
            }
          }, 2800);
        }
      }
    };

    rec.onend = () => {
      setDictating(false);
      // Automatically keep microphone listening while question is active
      if (
        session?.status === "IN_PROGRESS" &&
        !session?.all_answered &&
        !sendingRef.current &&
        !aiSpeaking &&
        micOn
      ) {
        window.setTimeout(() => {
          if (!aiSpeaking && !sendingRef.current && session?.status === "IN_PROGRESS" && !session?.all_answered) {
            try {
              rec.start();
              setDictating(true);
            } catch { }
          }
        }, 350);
      }
    };

    rec.onerror = () => {
      setDictating(false);
    };

    try {
      rec.start();
      recognitionRef.current = rec;
      setDictating(true);
    } catch {
      setDictating(false);
    }
  }, [session?.status, session?.all_answered, session?.interviewer_mode, aiSpeaking, lang, micOn, send]);

  /* Read the question aloud with live captions, then automatically start listening to the user's voice */
  const speak = useCallback(
    (text: string) => {
      const cleanText = text.replace(/<[^>]+>/g, "");
      setCaptionSpeaker("ai");
      setLiveCaption(cleanText);
      if (!speakerOn || typeof window === "undefined" || !("speechSynthesis" in window)) {
        window.setTimeout(() => startAutoVoiceListening(), 400);
        return;
      }
      try {
        recognitionRef.current?.stop();
        setDictating(false);
      } catch { }
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(cleanText);
      u.lang = lang;
      u.rate = 1.0;
      u.onstart = () => {
        setAiSpeaking(true);
        setCaptionSpeaker("ai");
        setLiveCaption(cleanText);
      };
      u.onend = () => {
        setAiSpeaking(false);
        startAutoVoiceListening();
      };
      u.onerror = () => {
        setAiSpeaking(false);
        startAutoVoiceListening();
      };
      window.speechSynthesis.speak(u);
    },
    [speakerOn, lang, startAutoVoiceListening]
  );

  useEffect(() => {
    const turns = session?.transcript ?? [];
    const last = turns[turns.length - 1];
    if (
      session?.status === "IN_PROGRESS" &&
      last?.role === "assistant" &&
      spokenRef.current !== last.id
    ) {
      spokenRef.current = last.id;
      speak(last.content);
    }
  }, [session?.transcript, session?.status, speak]);

  const toggleMic = () => {
    const track = streamRef.current?.getAudioTracks()[0];
    if (track) {
      track.enabled = !track.enabled;
      setMicOn(track.enabled);
      if (!track.enabled) {
        try {
          recognitionRef.current?.stop();
          setDictating(false);
        } catch { }
      } else {
        startAutoVoiceListening();
      }
    } else if (session?.modality !== "text") {
      void acquireMedia(session?.modality || "video");
    }
  };

  const toggleCamera = () => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (track) {
      track.enabled = !track.enabled;
      setCameraOn(track.enabled);
      if (!track.enabled) {
        void reportInterviewProctor("camera_covered", "Candidate turned off camera during live interview.");
      }
    } else if (session?.modality === "video") {
      void acquireMedia("video");
    }
  };

  /* ------------------------------ actions ------------------------------ */

  const begin = async () => {
    if (!session) return;
    setStarting(true);
    setStartError(null);
    if (session.modality !== "text" && !streamRef.current) {
      await acquireMedia(session.modality);
    }
    try {
      if (document.documentElement.requestFullscreen && !session.is_recruiter) {
        await document.documentElement.requestFullscreen().catch(() => { });
      }
      const res = await apiFetch(`/api/v1/interviews/${sessionId}/start`, { method: "POST" });
      if (res.status === 401) return goToLogin();
      if (!res.ok) {
        const p = await apiProblem(res, "The interview could not be started.");
        if (p.code === "ASSESSMENT_PENDING") setGate({ url: null });
        else setStartError(p.message);
        return;
      }
      const nextSession = (await res.json()).session;
      apply(nextSession);
      if (streamRef.current && !session.is_recruiter) {
        startRecordingStream(streamRef.current);
      }
    } catch {
      setStartError("The server could not be reached. Try again.");
    } finally {
      setStarting(false);
    }
  };

  const retry = async () => {
    setActionError(null);
    try {
      const res = await apiFetch(`/api/v1/interviews/${sessionId}/retry`, { method: "POST" });
      if (res.ok) {
        setAnswer("");
        answerRef.current = "";
        setMediaError(null);
        apply((await res.json()).session);
        startAutoVoiceListening();
      } else setActionError((await apiProblem(res, "The question could not be retried.")).message);
    } catch {
      setActionError("The server could not be reached.");
    }
  };

  const pushHostQuestion = async () => {
    if (!hostQuestion.trim()) return;
    const qText = hostQuestion.trim();
    setHostQuestion("");
    await apiFetch(`/api/v1/interviews/${sessionId}/webrtc-signal`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question_text: qText }),
    });
    const fresh = await apiFetch(`/api/v1/interviews/${sessionId}`);
    if (fresh.ok) apply((await fresh.json()).session);
  };

  /* Per-question countdown */
  useEffect(() => {
    if (session?.status !== "IN_PROGRESS" || session.all_answered) return;
    const timer = window.setInterval(() => {
      if (deadlineRef.current == null) return;
      const left = Math.max(0, Math.round((deadlineRef.current - Date.now()) / 1000));
      setSecondsLeft(left);
      if (left === 0 && !sendingRef.current) {
        deadlineRef.current = null;
        void send(answerRef.current.trim() || "No answer was given in the time allowed.");
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [session?.status, session?.all_answered, session?.current_question_index, send]);

  /* ------------------------------ screens ------------------------------ */

  if (loading) {
    return (
      <Shell>
        <div className="flex flex-col items-center gap-3">
          <Loader2 className="size-9 animate-spin text-[#6f7c3d]" aria-label="Loading" />
          <p className="text-[13.5px] font-medium text-[#55524a]">
            Preparing your AI interview studio…
          </p>
        </div>
      </Shell>
    );
  }
  if (problem)
    return (
      <ProblemScreen problem={problem} path={path} onRetry={() => window.location.reload()} />
    );
  if (!session) return null;

  if (gate) {
    return (
      <Shell>
        <Card>
          <EvalixLogo />
          <h1 className="mt-6 font-serif-display text-[24px] text-[#1d1b15]">
            Complete your assessment first
          </h1>
          <p className="mt-2 text-[14px] leading-relaxed text-[#55524a]">
            This interview opens once your technical assessment has been passed or your recruiter
            has moved you to the interview stage.
          </p>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            {gate.url && (
              <Link
                href={gate.url}
                className="inline-flex h-11 flex-1 items-center justify-center rounded-full bg-[#6f7c3d] text-[14px] font-semibold text-white hover:bg-[#5a662f]"
              >
                Go to my assessment
              </Link>
            )}
            <Link
              href="/portal"
              className="inline-flex h-11 flex-1 items-center justify-center rounded-full border border-[#e5e2d2] text-[14px] font-semibold text-[#55524a] hover:bg-[#faf8ef]"
            >
              Back to my portal
            </Link>
          </div>
        </Card>
      </Shell>
    );
  }

  /* -------------------- COMPLETED: INSTANT DETAILED FEEDBACK -------------------- */
  if (session.status === "COMPLETED") {
    const sc = session.scorecard;
    return (
      <Shell>
        <Card wide>
          <div className="flex flex-col items-center text-center">
            <div className="grid size-14 place-items-center rounded-2xl bg-[#eef3db] text-[#4d5724] shadow-xs">
              <CheckCircle2 className="size-7" aria-hidden />
            </div>
            <span className="mt-3 rounded-full bg-[#dde0b8]/70 px-3 py-0.5 text-[11px] font-bold uppercase tracking-wider text-[#454e1e]">
              AI Interview Evaluated
            </span>
            <h1 className="mt-2 font-serif-display text-[28px] text-[#1d1b15]">
              Interview Complete & Scored
            </h1>
            <p className="mt-1.5 max-w-lg text-[14px] leading-relaxed text-[#55524a]">
              {sc
                ? `Instant AI evaluation for ${session.role_title || "your interview"} is ready below and has been synced with the hiring team.`
                : "Thank you. Your responses have been evaluated and shared with the hiring team."}
            </p>
          </div>

          {sc && (
            <div className="mt-6 space-y-5 text-left">
              {/* Overall Score & Verdict Banner */}
              <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-5 sm:flex-row sm:items-center">
                <div className="flex items-center gap-4">
                  <ScoreRing value={sc.overall_score} size={68} stroke={6} />
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6b665b]">
                      Overall Readiness Score
                    </span>
                    <p className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
                      {sc.verdict}
                    </p>
                    <p className="mt-0.5 text-[13px] text-[#55524a]">{sc.recommendation}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2 self-start sm:self-center">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eef3db] px-3.5 py-1.5 text-[12px] font-semibold text-[#454e1e]">
                    <Award className="size-3.5" /> {sc.overall_score}/100
                  </span>
                </div>
              </div>

              {/* 3-Dimensional Rubric Breakdown */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Stat label="Technical Depth" value={sc.technical_score} />
                <Stat label="Problem Solving" value={sc.problem_solving_score} />
                <Stat label="Communication Clarity" value={sc.communication_score} />
              </div>

              {/* Recorded Video Playback if available */}
              {(session.recording_url || recordingSavedUrl) && (
                <div className="rounded-2xl border border-[#e5e2d2] bg-white p-4">
                  <p className="text-[11.5px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                    Recorded Interview Video (Stored in MinIO)
                  </p>
                  <video
                    controls
                    src={session.recording_url || recordingSavedUrl || ""}
                    className="mt-2 max-h-64 w-full rounded-xl bg-black"
                  />
                </div>
              )}

              {/* Question-by-Question Evaluation Report (Question Asked, Answer Given, Expected Answer, Marks) */}
              {sc.question_evaluations && sc.question_evaluations.length > 0 && (
                <div className="space-y-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-5">
                  <p className="text-[12px] font-bold uppercase tracking-wider text-[#454e1e]">
                    Detailed Question-by-Question Evaluation &amp; Marks
                  </p>
                  {sc.question_evaluations.map((qe) => (
                    <div key={qe.question_index} className="rounded-xl border border-[#e5e2d2] bg-white p-4 text-[13px]">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-[#1d1b15]">
                          Q{qe.question_index} ({qe.topic || "Interview"}): {qe.question}
                        </span>
                        <span className="rounded-full bg-[#eef3db] px-3 py-0.5 text-[12px] font-bold text-[#454e1e]">
                          Marks: {qe.marks} / {qe.max_marks}
                        </span>
                      </div>
                      <div className="mt-2.5 space-y-1.5 text-[12.5px]">
                        <p className="text-[#33312b]">
                          <strong className="text-[#1d1b15]">Answer Given:</strong> {qe.answer}
                        </p>
                        <p className="text-[#454e1e]">
                          <strong>Expected Benchmark Answer:</strong> {qe.expected_answer}
                        </p>
                        {qe.feedback && (
                          <p className="text-[#716d63]">
                            <strong>Evaluation Feedback:</strong> {qe.feedback}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Detailed Rationale */}
              {sc.rationale && (
                <div className="rounded-2xl border border-[#e5e2d2] bg-white p-4">
                  <p className="text-[11.5px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                    AI Evaluation Rationale
                  </p>
                  <p className="mt-1.5 text-[13.5px] leading-relaxed text-[#55524a]">
                    {sc.rationale}
                  </p>
                </div>
              )}

              {/* Strengths & Growth Areas */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {sc.strengths?.length > 0 && (
                  <div className="rounded-2xl border border-[#d6e0aa] bg-[#f7f9ee] p-4">
                    <p className="text-[12px] font-semibold uppercase tracking-wider text-[#454e1e]">
                      Key Strengths Demonstrated
                    </p>
                    <ul className="mt-2 space-y-1.5 text-[13px] text-[#3f4821]">
                      {sc.strengths.map((s) => (
                        <li key={s} className="flex items-start gap-2">
                          <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-[#6f7c3d]" />
                          <span>{s}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {sc.improvements?.length > 0 && (
                  <div className="rounded-2xl border border-[#f2e2da] bg-[#fbf6f3] p-4">
                    <p className="text-[12px] font-semibold uppercase tracking-wider text-[#932724]">
                      Constructive Areas to Grow
                    </p>
                    <ul className="mt-2 space-y-1.5 text-[13px] text-[#55524a]">
                      {sc.improvements.map((x) => (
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
          )}

          <div className="mt-7 flex justify-center">
            <Link
              href="/portal"
              className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-8 text-[14px] font-semibold text-white shadow-sm hover:bg-[#5a662f]"
            >
              Return to Candidate Portal
              <ArrowRight className="size-4" aria-hidden />
            </Link>
          </div>
        </Card>
      </Shell>
    );
  }

  /* -------------------- READY: PRE-JOIN GREENROOM LOBBY -------------------- */
  if (session.status === "READY") {
    return (
      <Shell>
        <div className="w-full max-w-4xl rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-md sm:p-8">
          <div className="flex items-center justify-between border-b border-[#e5e2d2] pb-4">
            <EvalixLogo />
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eef3db] px-3 py-1 text-[11.5px] font-semibold text-[#454e1e]">
              <Sparkles className="size-3.5" /> AI Video Interview Studio
            </span>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Left: Camera & Mic Greenroom Preview */}
            <div className="flex flex-col gap-3 lg:col-span-7">
              <div className="relative aspect-video w-full overflow-hidden rounded-2xl border border-[#2d2a22] bg-[#161511] shadow-inner">
                {session.modality === "video" && mediaReady && cameraOn ? (
                  <video
                    ref={bindLobbyVideoElement}
                    autoPlay
                    playsInline
                    muted
                    className="size-full object-cover -scale-x-100"
                  />
                ) : (
                  <div className="flex size-full flex-col items-center justify-center gap-3 p-6 text-center text-[#f4f2ea]">
                    <div className="grid size-16 place-items-center rounded-full bg-white/10 text-white">
                      <User className="size-8" />
                    </div>
                    <p className="text-[13.5px] font-medium text-[#d9d5c3]">
                      {session.modality === "text"
                        ? "Text-mode interview selected"
                        : cameraOn
                          ? "Initializing camera preview…"
                          : "Camera is turned off"}
                    </p>
                  </div>
                )}

                {/* Bottom overlay controls inside preview */}
                {session.modality !== "text" && (
                  <div className="absolute inset-x-0 bottom-3 flex items-center justify-center gap-3">
                    <button
                      type="button"
                      onClick={toggleMic}
                      className={cn(
                        "inline-flex h-10 items-center gap-2 rounded-full px-4 text-[12.5px] font-semibold backdrop-blur-md transition-colors",
                        micOn
                          ? "bg-black/65 text-white hover:bg-black/80"
                          : "bg-[#c0563f] text-white"
                      )}
                    >
                      {micOn ? <Mic className="size-4" /> : <MicOff className="size-4" />}
                      {micOn ? "Mic On" : "Mic Muted"}
                    </button>
                    {session.modality === "video" && (
                      <button
                        type="button"
                        onClick={toggleCamera}
                        className={cn(
                          "inline-flex h-10 items-center gap-2 rounded-full px-4 text-[12.5px] font-semibold backdrop-blur-md transition-colors",
                          cameraOn
                            ? "bg-black/65 text-white hover:bg-black/80"
                            : "bg-[#c0563f] text-white"
                        )}
                      >
                        {cameraOn ? (
                          <VideoIcon className="size-4" />
                        ) : (
                          <VideoOff className="size-4" />
                        )}
                        {cameraOn ? "Camera On" : "Camera Off"}
                      </button>
                    )}
                  </div>
                )}
              </div>

              {mediaError && (
                <p className="rounded-xl border border-[#f2e2da] bg-[#fbf4f1] px-3.5 py-2 text-[12.5px] text-[#a15b48]">
                  {mediaError}
                </p>
              )}
            </div>

            {/* Right: Briefing & Join Call CTA */}
            <div className="flex flex-col justify-between lg:col-span-5">
              <div>
                <span className="text-[11.5px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                  Ready to Join
                </span>
                <h1 className="mt-1 font-serif-display text-[26px] leading-tight text-[#1d1b15]">
                  {session.candidate_name ? `Welcome, ${session.candidate_name}` : "Welcome"}
                </h1>
                <p className="mt-1 text-[14px] font-medium text-[#55524a]">
                  Role: <strong className="text-[#1d1b15]">{session.role_title}</strong>
                </p>

                <div className="mt-4 space-y-2.5 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-[13px] text-[#55524a]">
                  <div className="flex items-center gap-2.5">
                    <Clock className="size-4 shrink-0 text-[#6f7c3d]" />
                    <span>
                      <strong>{session.total_questions} questions</strong> ·{" "}
                      {Math.round((session.question_seconds ?? 120) / 60)} min per question
                    </span>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <Volume2 className="size-4 shrink-0 text-[#6f7c3d]" />
                    <span>
                      AI interviewer reads each question aloud & listens via live voice dictation or
                      text
                    </span>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <CheckCircle2 className="size-4 shrink-0 text-[#6f7c3d]" />
                    <span>
                      Instant multi-dimensional AI feedback scorecard generated on completion
                    </span>
                  </div>
                </div>

                {startError && (
                  <p className="mt-3 rounded-xl border border-[#f5c7c5] bg-[#fbeeed] px-3.5 py-2.5 text-[13px] text-[#932724]">
                    {startError}
                  </p>
                )}
              </div>

              <div className="mt-6 flex flex-col gap-2.5">
                <button
                  type="button"
                  onClick={begin}
                  disabled={starting}
                  className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-full bg-[#6f7c3d] text-[14.5px] font-semibold text-white shadow-md transition-colors hover:bg-[#5a662f] disabled:opacity-60"
                >
                  {starting ? (
                    <Loader2 className="size-4 animate-spin" aria-hidden />
                  ) : (
                    <Play className="size-4 fill-current" aria-hidden />
                  )}
                  Join Interview Meeting
                </button>
                <Link
                  href="/portal"
                  className="inline-flex h-10 w-full items-center justify-center rounded-full border border-[#e5e2d2] bg-white text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]"
                >
                  Back to Candidate Portal
                </Link>
              </div>
            </div>
          </div>
        </div>
      </Shell>
    );
  }

  /* -------------------- IN_PROGRESS: LIVE MEETING COCKPIT -------------------- */
  const q = session.question;
  const low = (secondsLeft ?? 0) <= 20 && secondsLeft !== null;
  const isJitsiMode = session.interviewer_mode === "human_jitsi" || useJitsiMulti;
  const isPeerMode = session.interviewer_mode === "human_peerjs" && !useJitsiMulti;

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#14130f] text-[#f4f2ea]">
      {/* Top Meeting Bar */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-white/10 bg-[#1b1914] px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <EvalixLogo invert />
          <span className="hidden h-4 w-px bg-white/15 sm:inline" />
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#6f7c3d]/25 px-2.5 py-0.5 text-[11px] font-semibold text-[#dde0b8]">
            <span className="size-2 animate-pulse rounded-full bg-[#9ab04c]" />
            {session.round_type === "hr" ? "LIVE HR ROUND" : "LIVE VOICE INTERVIEW"}
          </span>
          <span className="hidden truncate text-[13px] font-medium text-[#d9d5c3] md:inline">
            {session.role_title}
          </span>
        </div>

        <div className="flex items-center gap-2.5">
          {/* Multi-Language Live Caption & Voice Selector */}
          <select
            aria-label="Call & Caption Language"
            value={lang}
            onChange={(e) => setLang(e.target.value)}
            className="h-8 rounded-full border border-white/15 bg-white/10 px-3 text-[12px] font-medium text-[#f4f2ea] focus:outline-none"
          >
            {SUPPORTED_LANGUAGES.map((l) => (
              <option key={l.code} value={l.code} className="bg-[#1b1914] text-white">
                {l.label}
              </option>
            ))}
          </select>

          {/* Toggle Multi-Participant Jitsi Meet Room */}
          <button
            type="button"
            onClick={() => setUseJitsiMulti((v) => !v)}
            className={cn(
              "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[11.5px] font-semibold transition-colors",
              isJitsiMode
                ? "border-[#9ab04c] bg-[#6f7c3d] text-white"
                : "border-white/15 bg-white/5 text-[#dde0b8] hover:bg-white/10"
            )}
          >
            {isJitsiMode ? "Multi-Panel Jitsi Active" : "Multi-Person Join (Jitsi Meet)"}
          </button>

          <span className="rounded-full border border-white/15 bg-white/5 px-3 py-1 text-[12px] font-medium text-[#e5e2d2]">
            Question {Math.min(session.current_question_index + 1, Math.max(1, session.total_questions))} of{" "}
            {Math.max(1, session.total_questions)}
          </span>
          {!session.all_answered && secondsLeft !== null && (
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[13px] font-semibold tabular-nums",
                low
                  ? "animate-pulse border-[#e06d53] bg-[#932724]/40 text-[#ffcdc2]"
                  : "border-white/15 bg-white/10 text-white"
              )}
              aria-label="Time left for this question"
            >
              <Clock className="size-3.5" aria-hidden />
              {clock(secondsLeft)}
            </span>
          )}
        </div>
      </header>

      {proctorAlert && (
        <div role="alert" className="flex items-center justify-center gap-2 bg-[#932724] px-4 py-1.5 text-[12px] font-semibold text-white">
          <ShieldAlert className="size-4 shrink-0" />
          <span>Proctoring Security Alert (Screenshot Captured): {proctorAlert}</span>
        </div>
      )}

      {/* Main Meeting Stage + Right Live Captions/Transcript Dock */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {/* Left/Center: Video Conference Stage & Live Call Captions */}
        <section className="flex min-h-0 flex-1 flex-col justify-between gap-3 overflow-y-auto p-3 sm:p-5">
          {isJitsiMode ? (
            <div className="relative flex-1 min-h-[380px] w-full overflow-hidden rounded-2xl border border-white/15 bg-black">
              <iframe
                title="Jitsi Meet Multi-Participant Interview Room"
                src={`https://meet.jit.si/${encodeURIComponent(session.jitsi_room || `EvalixAI-${session.session_id}`)}#config.prejoinPageEnabled=false&config.startWithAudioMuted=false&config.startWithVideoMuted=false`}
                allow="camera; microphone; fullscreen; display-capture; autoplay"
                className="h-full w-full border-0"
              />
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {/* Tile 1: AI Interviewer OR Remote PeerJS Live Recruiter/Candidate */}
              <div
                className={cn(
                  "relative flex aspect-video flex-col items-center justify-center overflow-hidden rounded-2xl border bg-[#1d1b15] p-6 transition-all",
                  aiSpeaking || peerConnected
                    ? "border-[#8fa344] shadow-[0_0_30px_rgba(143,163,68,0.22)]"
                    : "border-white/10"
                )}
              >
                {isPeerMode ? (
                  <>
                    <video
                      ref={(el) => {
                        remoteVideoRef.current = el;
                        if (el && remoteStreamRef.current && el.srcObject !== remoteStreamRef.current) {
                          el.srcObject = remoteStreamRef.current;
                        }
                      }}
                      autoPlay
                      playsInline
                      className={cn("size-full object-cover", !peerConnected && "hidden")}
                    />
                    {!peerConnected && (
                      <div className="flex flex-col items-center gap-2 text-center">
                        <Loader2 className="size-8 animate-spin text-[#9ab04c]" />
                        <p className="text-[13px] font-medium text-[#dde0b8]">
                          WebRTC (PeerJS) Ready — Waiting for {session.is_recruiter ? "Candidate" : "HR / Recruiter"} to connect…
                        </p>
                      </div>
                    )}
                    <div className="absolute bottom-3 left-3 flex items-center gap-2 rounded-full bg-black/60 px-3 py-1 text-[12px] font-medium text-white backdrop-blur-md">
                      <span className={cn("size-2 rounded-full", peerConnected ? "bg-[#9ab04c]" : "bg-amber-400")} />
                      <span>{session.is_recruiter ? session.candidate_name || "Candidate (PeerJS)" : "Live HR Interviewer (PeerJS)"}</span>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="relative grid size-20 place-items-center">
                      {aiSpeaking && (
                        <>
                          <span className="absolute inset-0 animate-ping rounded-full bg-[#6f7c3d]/30" />
                          <span className="absolute -inset-3 animate-pulse rounded-full bg-[#6f7c3d]/15" />
                        </>
                      )}
                      <div className="relative z-10 grid size-16 place-items-center rounded-2xl bg-gradient-to-br from-[#6f7c3d] to-[#3f4821] text-white shadow-lg">
                        <Bot className="size-8" />
                      </div>
                    </div>

                    <div className="mt-3 flex h-5 items-center gap-1" aria-hidden>
                      {[0, 1, 2, 3, 4].map((bar) => (
                        <span
                          key={bar}
                          className={cn(
                            "w-1 rounded-full bg-[#9ab04c] transition-all duration-300",
                            aiSpeaking
                              ? bar % 2 === 0
                                ? "h-5 animate-pulse"
                                : "h-3 animate-pulse"
                              : "h-1.5 opacity-40"
                          )}
                        />
                      ))}
                    </div>

                    <div className="absolute bottom-3 left-3 flex items-center gap-2 rounded-full bg-black/60 px-3 py-1 text-[12px] font-medium text-white backdrop-blur-md">
                      <Sparkles className="size-3.5 text-[#9ab04c]" />
                      <span>{session.round_type === "hr" ? "Evalix AI HR Interviewer" : "Evalix AI Interviewer"}</span>
                      <span className="text-[11px] text-[#b7b2a2]">
                        · {aiSpeaking ? "Speaking…" : dictating ? "Listening automatically…" : "On Call"}
                      </span>
                    </div>

                    {q?.text && (
                      <button
                        type="button"
                        onClick={() => speak(q.text)}
                        title="Replay question audio"
                        className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-medium text-[#e5e2d2] backdrop-blur-md hover:bg-white/20"
                      >
                        <Volume2 className="size-3" /> Replay Audio
                      </button>
                    )}
                  </>
                )}
              </div>

              {/* Tile 2: Local Live Camera */}
              <div
                className={cn(
                  "relative flex aspect-video flex-col items-center justify-center overflow-hidden rounded-2xl border bg-[#1d1b15] transition-all",
                  dictating
                    ? "border-[#9ab04c] shadow-[0_0_25px_rgba(154,176,76,0.2)]"
                    : "border-white/10"
                )}
              >
                {session.modality === "video" && cameraOn && mediaReady ? (
                  <video
                    ref={bindVideoElement}
                    autoPlay
                    playsInline
                    muted
                    disablePictureInPicture
                    className="size-full object-cover -scale-x-100"
                  />
                ) : (
                  <div className="flex flex-col items-center justify-center gap-2 text-center">
                    <div className="grid size-16 place-items-center rounded-full bg-white/10 text-white">
                      <User className="size-8" />
                    </div>
                    <span className="text-[12.5px] text-[#b7b2a2]">
                      {cameraOn ? "Camera stream active" : "Camera Off"}
                    </span>
                  </div>
                )}

                <div className="absolute bottom-3 left-3 flex items-center gap-2 rounded-full bg-black/60 px-3 py-1 text-[12px] font-medium text-white backdrop-blur-md">
                  {micOn ? (
                    <Mic className="size-3.5 text-[#9ab04c]" />
                  ) : (
                    <MicOff className="size-3.5 text-[#e06d53]" />
                  )}
                  <span>{session.is_recruiter ? "You (Recruiter / HR)" : session.candidate_name || "You (Candidate)"}</span>
                </div>

                <div className="absolute right-3 top-3 inline-flex items-center gap-1.5 rounded-full bg-black/70 px-3 py-1 text-[11px] font-semibold text-[#dde0b8] shadow-md">
                  <span className="size-2 animate-ping rounded-full bg-red-500" />
                  {dictating ? "Voice Auto-Capture Active" : "REC · Proctored"}
                </div>
              </div>
            </div>
          )}

          {/* Real-Time Call Subtitles / Live Captions Bar */}
          <div className="rounded-2xl border border-white/15 bg-black/75 px-5 py-3.5 text-center shadow-lg backdrop-blur-md">
            <div className="flex items-center justify-center gap-2 text-[11px] font-bold uppercase tracking-wider text-[#9ab04c]">
              <span>
                Live Call Captions ({SUPPORTED_LANGUAGES.find((l) => l.code === lang)?.label || lang})
              </span>
              <span>·</span>
              <span>
                {aiSpeaking
                  ? "Interviewer Speaking"
                  : sending
                    ? "Processing Spoken Answer…"
                    : "Listening Automatically to Your Voice (Speak Naturally)"}
              </span>
            </div>
            <p className="mt-1.5 min-h-[28px] text-[15px] font-medium leading-relaxed text-white">
              {liveCaption || q?.text || "Connected to live voice call. Speak naturally — your voice is captured automatically."}
            </p>
          </div>

          {/* Active Question Teleprompter Card */}
          <div className="rounded-2xl border border-white/15 bg-[#1d1b15]/95 p-4 shadow-lg sm:p-5">
            {session.all_answered ? (
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <Loader2 className="size-5 animate-spin text-[#9ab04c]" />
                  <div>
                    <span className="text-[11px] font-bold uppercase tracking-wider text-[#9ab04c]">
                      All Questions Completed
                    </span>
                    <p className="mt-0.5 text-[14.5px] font-medium text-white">
                      Saving recording to MinIO and generating your comprehensive Q&amp;A scorecard automatically…
                    </p>
                  </div>
                </div>
              </div>
            ) : (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#6f7c3d]/25 px-3 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#dde0b8]">
                    <MessageSquare className="size-3.5" />
                    {q?.topic || (session.round_type === "hr" ? "HR & Behavioral" : "Interview Question")} · Automatic Voice Call
                  </span>
                  {session.retry_available && !session.is_recruiter && (
                    <button
                      type="button"
                      onClick={retry}
                      className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-[11.5px] font-medium text-[#d9d5c3] hover:bg-white/10"
                    >
                      <RotateCcw className="size-3" /> Repeat Question
                    </button>
                  )}
                </div>
                <p className="mt-2 text-[15.5px] font-medium leading-relaxed text-white sm:text-[17px]">
                  {q?.text}
                </p>
              </div>
            )}
          </div>

          {/* Bottom Call Control Dock (No manual Submit button — automatic voice call controls) */}
          <div className="flex flex-wrap items-center justify-center gap-2.5 rounded-2xl border border-white/10 bg-[#1b1914] px-4 py-2.5">
            <button
              type="button"
              onClick={toggleMic}
              aria-pressed={!micOn}
              className={cn(
                "inline-flex h-10 items-center gap-2 rounded-full px-4 text-[12.5px] font-semibold transition-colors",
                micOn
                  ? "border border-[#9ab04c]/50 bg-[#6f7c3d]/30 text-white hover:bg-[#6f7c3d]/45"
                  : "bg-[#c0563f] text-white"
              )}
            >
              {micOn ? <Mic className="size-4 text-[#9ab04c]" /> : <MicOff className="size-4" />}
              {micOn ? "Auto-Voice Mic On" : "Mic Muted"}
            </button>

            <button
              type="button"
              onClick={toggleCamera}
              aria-pressed={!cameraOn}
              className={cn(
                "inline-flex h-10 items-center gap-2 rounded-full px-4 text-[12.5px] font-semibold transition-colors",
                cameraOn
                  ? "border border-white/15 bg-white/10 text-white hover:bg-white/15"
                  : "bg-[#c0563f] text-white"
              )}
            >
              {cameraOn ? <VideoIcon className="size-4" /> : <VideoOff className="size-4" />}
              {cameraOn ? "Camera On" : "Camera Off"}
            </button>

            <button
              type="button"
              onClick={() => {
                if (speakerOn && typeof window !== "undefined" && "speechSynthesis" in window) {
                  window.speechSynthesis.cancel();
                  setAiSpeaking(false);
                }
                setSpeakerOn((v) => !v);
              }}
              aria-pressed={!speakerOn}
              className="inline-flex h-10 items-center gap-2 rounded-full border border-white/15 bg-white/10 px-4 text-[12.5px] font-semibold text-white hover:bg-white/15"
            >
              {speakerOn ? <Volume2 className="size-4" /> : <VolumeX className="size-4" />}
              {speakerOn ? "Call Audio On" : "Audio Muted"}
            </button>
          </div>
        </section>

        {/* Right Panel: Live Call Transcript & HR Interviewer Host Console */}
        <aside className="flex min-h-0 w-full shrink-0 flex-col border-t border-white/10 bg-[#f4f2ea] text-[#1d1b15] lg:w-[410px] lg:border-l lg:border-t-0 xl:w-[450px]">
          <div className="flex h-11 shrink-0 items-center justify-between border-b border-[#e5e2d2] bg-[#fffdf7] px-4">
            <span className="text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Real-Time Call Transcript &amp; Captions
            </span>
            <span className="text-[11.5px] text-[#6b665b]">
              {session.transcript.length} {session.transcript.length === 1 ? "turn" : "turns"}
            </span>
          </div>

          <div
            className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4"
            role="log"
            aria-live="polite"
            aria-label="Interview transcript"
          >
            {session.transcript.map((t) => (
              <div
                key={t.id}
                className={cn("flex gap-2.5", t.role === "user" && "flex-row-reverse")}
              >
                <span
                  className={cn(
                    "grid size-7 shrink-0 place-items-center rounded-full",
                    t.role === "user"
                      ? "bg-[#1d1b15] text-[#f4f2ea]"
                      : "bg-[#dde0b8] text-[#454e1e]"
                  )}
                  aria-hidden
                >
                  {t.role === "user" ? <User className="size-3.5" /> : <Bot className="size-3.5" />}
                </span>
                <p
                  className={cn(
                    "max-w-[84%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed",
                    t.role === "user"
                      ? "bg-[#1d1b15] text-[#f4f2ea]"
                      : "border border-[#e5e2d2] bg-[#fffdf7] text-[#1d1b15]"
                  )}
                >
                  {t.content}
                </p>
              </div>
            ))}
            {answer && (
              <div className="flex flex-row-reverse gap-2.5 opacity-80">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-[#6f7c3d] text-white">
                  <Mic className="size-3.5 animate-pulse" />
                </span>
                <p className="max-w-[84%] rounded-2xl border border-[#6f7c3d] bg-[#eef3db] px-3.5 py-2.5 text-[13px] italic text-[#1d1b15]">
                  {answer}…
                </p>
              </div>
            )}
            {sending && (
              <div className="flex items-center gap-2 text-[12.5px] font-medium text-[#6f7c3d]">
                <Loader2 className="size-3.5 animate-spin" aria-hidden /> AI is logging your spoken answer &amp; preparing next question…
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Bottom Status Bar (or Recruiter Live HR Controls when signed in as Recruiter) */}
          <div className="shrink-0 border-t border-[#e5e2d2] bg-[#fffdf7] p-4">
            {mediaError && <p className="mb-2 text-[12px] text-[#a15b48]">{mediaError}</p>}
            {actionError && <p className="mb-2 text-[12px] text-[#932724]">{actionError}</p>}

            {session.is_recruiter ? (
              <div className="space-y-3 text-[12.5px]">
                <p className="font-bold uppercase tracking-wider text-[#6f7c3d]">
                  Live HR / Interviewer Host Console
                </p>
                <div className="flex gap-2">
                  <input
                    value={hostQuestion}
                    onChange={(e) => setHostQuestion(e.target.value)}
                    placeholder="Push a live question to candidate…"
                    className="h-9 flex-1 rounded-xl border border-[#e5e2d2] bg-[#faf8ef] px-3 text-[12.5px]"
                  />
                  <button
                    type="button"
                    onClick={pushHostQuestion}
                    className="rounded-xl bg-[#1d1b15] px-3.5 py-1.5 text-[12px] font-semibold text-white"
                  >
                    Ask
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <label className="font-semibold text-[#55524a]">HR Score (0-100):</label>
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={hostScore}
                    onChange={(e) => setHostScore(Number(e.target.value) || 0)}
                    className="h-8 w-20 rounded-lg border border-[#e5e2d2] px-2"
                  />
                  <input
                    value={hostNotes}
                    onChange={(e) => setHostNotes(e.target.value)}
                    placeholder="Final HR recommendation notes…"
                    className="h-8 flex-1 rounded-lg border border-[#e5e2d2] px-2.5"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void finish({ human_score: hostScore, human_notes: hostNotes })}
                  disabled={finishing}
                  className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[#6f7c3d] text-[13px] font-semibold text-white hover:bg-[#5a662f]"
                >
                  Complete HR Round &amp; Generate Report
                </button>
              </div>
            ) : (
              <div className="flex items-center justify-between rounded-2xl border border-[#d6e0aa] bg-[#eef3db]/70 px-4 py-3 text-[12.5px] text-[#3f4821]">
                <div className="flex items-center gap-2.5">
                  <span className="size-2.5 animate-ping rounded-full bg-[#6f7c3d]" />
                  <span className="font-semibold">
                    {aiSpeaking
                      ? "AI Interviewer is speaking…"
                      : sending
                        ? "Saving your voice response…"
                        : "Hands-Free Voice Call Active — Just speak naturally"}
                  </span>
                </div>
                <span className="font-mono text-[11px] font-bold uppercase text-[#6f7c3d]">
                  {captionSpeaker === "user" ? "Capturing Voice" : "Live"}
                </span>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}

/* ------------------------------ pieces ------------------------------ */

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#faf8ef] px-4 py-10">
      {children}
    </div>
  );
}

function Card({ children, wide }: { children: React.ReactNode; wide?: boolean }) {
  return (
    <div
      className={cn(
        "w-full rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-8 shadow-sm",
        wide ? "max-w-2xl" : "max-w-xl"
      )}
    >
      {children}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-[#e5e2d2] bg-[#faf8ef] p-3.5">
      <div className="flex items-center justify-between">
        <p className="text-[12px] font-medium text-[#55524a]">{label}</p>
        <p className="text-[16px] font-bold text-[#1d1b15]">{value}/100</p>
      </div>
      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#e5e2d2]">
        <div
          className="h-full rounded-full bg-[#6f7c3d]"
          style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
        />
      </div>
    </div>
  );
}

function ProblemScreen({
  problem,
  path,
  onRetry,
}: {
  problem: ApiProblem;
  path: string;
  onRetry: () => void;
}) {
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
          {mismatch ? (
            <ShieldAlert className="size-7" aria-hidden />
          ) : (
            <XCircle className="size-7" aria-hidden />
          )}
        </div>
        <h1 className="mt-5 font-serif-display text-[24px] text-[#1d1b15]">
          {mismatch
            ? "This link belongs to another account"
            : viewOnly
              ? "Candidate room"
              : closed
                ? "This link is closed"
                : "Interview unavailable"}
        </h1>
        <p className="mt-3 text-[14px] leading-relaxed text-[#55524a]">{problem.message}</p>
        {mismatch && problem.emailHint && (
          <p className="mt-3 text-[13.5px] text-[#1d1b15]">
            It was issued for <strong>{problem.emailHint}</strong>.
          </p>
        )}
        <div className="mt-7 flex flex-col items-center justify-center gap-3 sm:flex-row">
          {mismatch && (
            <button
              type="button"
              onClick={switchAccount}
              className="inline-flex h-10 w-full items-center justify-center rounded-full bg-[#1d1b15] px-6 text-[13px] font-semibold text-white hover:bg-[#333] sm:w-auto"
            >
              Sign out and use the right account
            </button>
          )}
          {!mismatch && !viewOnly && !closed && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex h-10 w-full items-center justify-center rounded-full bg-[#1d1b15] px-6 text-[13px] font-semibold text-white hover:bg-[#333] sm:w-auto"
            >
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
