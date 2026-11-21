"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { motion, AnimatePresence, MotionConfig } from "framer-motion";
import Link from "next/link";
import Image from "next/image";
import { ArrowLeft, ShieldCheck, Info, CircleCheck } from "lucide-react";
import { EvalixLogo, EASE } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { SITE } from "@/lib/site";
import { apiUrl } from "@/lib/api-client";
import { defaultHome, roomId, roomKind, safeNext } from "@/lib/redirect";
import {
  LoginForm,
  SignupForm,
  SuccessView,
  type AuthMode,
  type Notice,
  type UserRole,
} from "./auth-forms";

/* Spring used by both panels when they swap sides */
const PANEL_SPRING = {
  type: "spring",
  stiffness: 240,
  damping: 30,
} as const;

/* ------------------------------------------------------------------ */
/* Direction-aware variants                                            */
/*                                                                     */
/* `dir` describes the panel motion of the CURRENT transition:          */
/*   +1 → login→signup (form slides right, image slides left)          */
/*   -1 → signup→login (form slides left, image slides right)          */
/* AnimatePresence passes the latest `custom` to exiting children,     */
/* so both the incoming and outgoing panels follow the same flow.     */
/* ------------------------------------------------------------------ */

const formVariants = {
  enter: (d: number) => ({ opacity: 0, x: -44 * d }),
  center: { opacity: 1, x: 0 },
  exit: (d: number) => ({ opacity: 0, x: 44 * d }),
};

const imageVariants = {
  enter: (d: number) => ({ opacity: 0, x: 56 * d }),
  center: { opacity: 1, x: 0 },
  exit: (d: number) => ({ opacity: 0, x: -56 * d }),
};

const overlayVariants = {
  enter: (d: number) => ({ opacity: 0, x: 26 * d }),
  center: { opacity: 1, x: 0 },
  exit: (d: number) => ({ opacity: 0, x: -26 * d }),
};

/* ------------------------------------------------------------------ */
/* Image panel content per mode                                        */
/* ------------------------------------------------------------------ */

const PANEL_CONTENT: Record<
  AuthMode,
  {
    video: string;
    image: string;
    alt: string;
    badge: string;
    kicker: string;
    headline: string;
    copy: string;
  }
> = {
  login: {
    video: "/auth/signin.mp4",
    image: "/auth/login.png",
    alt: "A candidate smiling during a warm, well-lit video interview",
    badge: "Secure sign-in",
    kicker: "Welcome back",
    headline: "Pick up where you left off.",
    copy: "Your pipeline, assessments and interviews are exactly as you left them.",
  },
  signup: {
    video: "/auth/signup.mp4",
    image: "/auth/signup.png",
    alt: "A small startup team reviewing candidates together at a wooden table",
    badge: "Create your account",
    kicker: "Get started",
    headline: "Hiring, organised in one place.",
    copy: "Screening, assessments and interviews for every role you open.",
  },
};

/* ------------------------------------------------------------------ */
/* Image panel — the half that swaps sides between login and signup    */
/* ------------------------------------------------------------------ */

function ImagePanel({ mode, dir }: { mode: AuthMode; dir: number }) {
  const c = PANEL_CONTENT[mode];
  return (
    <motion.aside
      layout
      transition={PANEL_SPRING}
      className="relative h-56 shrink-0 overflow-hidden sm:h-64 md:h-auto md:w-[46%]"
    >
      {/* Crossfading, sliding media background with looping video */}
      <AnimatePresence initial={false} custom={dir}>
        <motion.div
          key={mode}
          custom={dir}
          variants={imageVariants}
          initial="enter"
          animate="center"
          exit="exit"
          transition={{ duration: 0.6, ease: EASE }}
          className="absolute inset-0"
        >
          <div className="relative h-full w-full">
            <video
              src={c.video}
              autoPlay
              loop
              muted
              playsInline
              className="h-full w-full object-cover"
            />
          </div>
        </motion.div>
      </AnimatePresence>

      {/* Persistent tint + vignette */}
      <div
        aria-hidden
        className="absolute inset-0 bg-gradient-to-t from-[#171510]/85 via-[#171510]/25 to-[#171510]/20"
      />
      <div
        aria-hidden
        className="absolute inset-0 bg-[#6f7c3d]/10 mix-blend-multiply"
      />

      {/* Mode-specific marketing content */}
      <AnimatePresence initial={false} custom={dir}>
        <motion.div
          key={mode}
          custom={dir}
          variants={overlayVariants}
          initial="enter"
          animate="center"
          exit="exit"
          transition={{ duration: 0.45, ease: EASE }}
          className="absolute inset-0 flex flex-col justify-between p-5 sm:p-6 md:p-7"
        >
          <div className="flex items-start justify-between gap-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-white backdrop-blur-sm">
              <ShieldCheck className="size-3" aria-hidden />
              {c.badge}
            </span>

          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#dde0b8]">
              {c.kicker}
            </p>
            <p className="font-serif-display mt-2 text-[26px] font-medium leading-[1.08] tracking-[-0.012em] text-white sm:text-[30px]">
              {c.headline}
            </p>
            <p className="mt-2.5 hidden max-w-[40ch] text-[13.5px] leading-relaxed text-white/75 sm:block">
              {c.copy}
            </p>
          </div>
        </motion.div>
      </AnimatePresence>
    </motion.aside>
  );
}

/* ------------------------------------------------------------------ */
/* Form panel — hosts the mode notice + the swapping forms             */
/* ------------------------------------------------------------------ */

function FormPanel({
  mode,
  dir,
  role,
  onRoleChange,
  success,
  userName,
  notice,
  onToggle,
  onSuccess,
  onNotice,
  linkNote,
  target,
  initialEmail,
}: {
  mode: AuthMode;
  dir: number;
  role: UserRole;
  onRoleChange: (r: UserRole) => void;
  success: boolean;
  userName?: string;
  notice: Notice;
  onToggle: (next: AuthMode) => void;
  onSuccess: (name?: string, role?: string) => void;
  onNotice: (n: Notice) => void;
  linkNote: string | null;
  target: string;
  initialEmail?: string;
}) {
  return (
    <motion.div
      layout
      transition={PANEL_SPRING}
      className="flex min-h-[540px] items-center justify-center p-5 sm:p-8 md:min-h-0 md:p-10"
    >
      <div className="w-full max-w-[480px]">
        {/* Inline notice (forgot password, Google, …) */}
        <AnimatePresence initial={false}>
          {notice ? (
            <motion.div
              key={notice.text}
              role="status"
              initial={{ opacity: 0, height: 0, marginBottom: 0 }}
              animate={{ opacity: 1, height: "auto", marginBottom: 16 }}
              exit={{ opacity: 0, height: 0, marginBottom: 0 }}
              transition={{ duration: 0.35, ease: EASE }}
              className="overflow-hidden"
            >
              <div
                className={cn(
                  "flex items-start gap-2.5 rounded-xl border px-3.5 py-3 text-[13px] leading-snug",
                  notice.kind === "success"
                    ? "border-[#d3d8ae] bg-[#eef0da] text-[#3f4821]"
                    : "border-[#e5e2d2] bg-[#faf8f0] text-[#55524a]"
                )}
              >
                {notice.kind === "success" ? (
                  <CircleCheck
                    className="mt-0.5 size-4 shrink-0 text-[#6f7c3d]"
                    aria-hidden
                  />
                ) : (
                  <Info
                    className="mt-0.5 size-4 shrink-0 text-[#8a8578]"
                    aria-hidden
                  />
                )}
                <span>{notice.text}</span>
              </div>
            </motion.div>
          ) : null}
        </AnimatePresence>

        {linkNote ? (
          <div
            role="note"
            className="mb-4 flex items-start gap-2.5 rounded-xl border border-[#d3d8ae] bg-[#eef0da] px-3.5 py-3 text-[13px] leading-snug text-[#3f4821]"
          >
            <Info className="mt-0.5 size-4 shrink-0 text-[#6f7c3d]" aria-hidden />
            <span>{linkNote}</span>
          </div>
        ) : null}

        {/* Direction-aware form swap */}
        <AnimatePresence mode="wait" custom={dir} initial={false}>
          <motion.div
            key={`${mode}-${role}`}
            custom={dir}
            variants={formVariants}
            initial="enter"
            animate="center"
            exit="exit"
            transition={{ duration: 0.38, ease: EASE }}
          >
            {success ? (
              <SuccessView mode={mode} name={userName} role={role} target={target} />
            ) : mode === "login" ? (
              <LoginForm
                role={role}
                onRoleChange={onRoleChange}
                onToggle={() => onToggle("signup")}
                onNotice={onNotice}
                onSuccess={onSuccess}
                initialEmail={initialEmail}
              />
            ) : (
              <SignupForm
                role={role}
                onRoleChange={onRoleChange}
                onToggle={() => onToggle("login")}
                onNotice={onNotice}
                onSuccess={onSuccess}
              />
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

/* ------------------------------------------------------------------ */
/* Screen                                                              */
/* ------------------------------------------------------------------ */

export function AuthScreen({ initialMode = "login" }: { initialMode?: AuthMode }) {
  const params = useSearchParams();
  const isConfirmed = params.get("confirmed") === "true";
  const [mode, setMode] = useState<AuthMode>(() => (isConfirmed ? "login" : initialMode));
  const [roleChoice, setRole] = useState<UserRole>("RECRUITER");
  const [success, setSuccess] = useState(false);
  const [userName, setUserName] = useState<string | undefined>(undefined);
  const [userRole, setUserRole] = useState<string | undefined>(undefined);
  const [notice, setNotice] = useState<Notice>(() =>
    isConfirmed
      ? {
          kind: "success",
          text: "Your email address has been confirmed! Please sign in with your credentials to receive your sign-in code.",
        }
      : null
  );
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const nextPath = safeNext(params.get("next"));
  const linkKind = roomKind(nextPath);
  const linkId = roomId(nextPath);
  // A room link is for a candidate account, so the role is fixed.
  const role: UserRole = linkKind ? "CANDIDATE" : roleChoice;
  const [linkNote, setLinkNote] = useState<string | null>(null);
  const [target, setTarget] = useState<string>("/portal");
  const initialEmail = params.get("email") || "";

  const isLogin = mode === "login";
  /* Direction of the most recent transition (see variants above) */
  const dir = isLogin ? -1 : 1;

  const toggle = useCallback((next: AuthMode) => {
    setSuccess(false);
    setUserName(undefined);
    setUserRole(undefined);
    setNotice(null);
    setMode(next);
    /* Keep the URL in sync without remounting the component */
    try {
      const qs = window.location.search;
      window.history.replaceState(null, "", (next === "login" ? "/login" : "/signup") + qs);
    } catch {
      /* SSR or unsupported — URL stays unchanged, no harm done */
    }
  }, []);

  const showNotice = useCallback((n: Notice) => {
    setNotice(n);
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(null), 5000);
  }, []);

  const handleSuccess = useCallback(
    (name?: string, roleName?: string) => {
      setUserName(name);
      if (roleName === "CANDIDATE" || roleName === "RECRUITER") {
        setRole(roleName as UserRole);
        setUserRole(roleName);
      }
      // Candidates continue to the room they were sent; staff go to the dashboard.
      const dest =
        roleName === "CANDIDATE" && nextPath
          ? nextPath
          : roleName !== "CANDIDATE" && nextPath && !linkKind
            ? nextPath
            : defaultHome(roleName);
      setTarget(dest);
      setSuccess(true);
      window.setTimeout(() => window.location.assign(dest), 700);
    },
    [nextPath, linkKind]
  );

  /* Check for direct email confirmation links (?confirm_token=...) */
  useEffect(() => {
    const confirmToken = params.get("confirm_token");
    if (!confirmToken) return;
    const emailParam = params.get("email");

    const url = `/api/v1/auth/confirm-email?token=${encodeURIComponent(confirmToken)}${emailParam ? `&email=${encodeURIComponent(emailParam)}` : ""}`;
    fetch(apiUrl(url), { credentials: "include" })
      .then((res) => res.json())
      .then((data) => {
        if (data.status === "ok" || data.verified) {
          showNotice({
            kind: "success",
            text: "Your email address has been confirmed! Welcome to EvalixAI.",
          });
          if (data.user) {
            handleSuccess(data.user.name?.split(/\s+/)[0] || emailParam?.split("@")[0], data.user.role);
          } else {
            setMode("login");
          }
        } else {
          showNotice({
            kind: "info",
            text: data.error || data.message || "Confirmation link was expired or invalid.",
          });
        }
      })
      .catch(() => {});
  }, [params, showNotice, handleSuccess]);

  /* A link opened while signed out is for a candidate account only; ask
     which address it was issued to (masked) so the right credentials are used. */
  useEffect(() => {
    if (!linkKind || !linkId) return;
    let cancelled = false;
    fetch(apiUrl(`/api/v1/links/${linkKind}/${linkId}`))
      .then(async (res) => ({ ok: res.ok, data: await res.json().catch(() => ({})) }))
      .then(({ ok, data }) => {
        if (cancelled) return;
        const what = linkKind === "assessment" ? "assessment" : "interview";
        if (!ok) {
          setLinkNote(`This ${what} link is not valid. Check that you copied the whole address.`);
        } else if (!data.usable) {
          setLinkNote(`This ${what} link is no longer active. Ask the recruiter for a new one.`);
        } else if (data.email_hint) {
          setLinkNote(
            `Your ${what} link was issued for ${data.email_hint}. Sign in, or create an account, with that email address to continue.`
          );
        } else {
          setLinkNote(`Sign in with the account your ${what} link was issued to.`);
        }
      })
      .catch(() => {
        if (!cancelled) setLinkNote(`Sign in with the account your ${linkKind} link was issued to.`);
      });
    return () => {
      cancelled = true;
    };
  }, [linkKind, linkId]);

  useEffect(
    () => () => {
      if (noticeTimer.current) clearTimeout(noticeTimer.current);
    },
    []
  );

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative flex min-h-screen flex-col overflow-x-clip bg-[#f4f2ea]">
        {/* Warm glow backdrop */}
        <div
          aria-hidden
          className="nota-warm-glow pointer-events-none absolute inset-0"
        />

        {/* Header */}
        <header className="relative z-10 mx-auto flex w-full max-w-7xl items-center justify-between px-5 py-5 sm:px-8">
          <motion.div
            initial={{ opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: EASE }}
          >
            <Link href="/" aria-label="EvalixAI home">
              <EvalixLogo />
            </Link>
          </motion.div>
          <motion.div
            initial={{ opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.08, ease: EASE }}
          >
            <Link
              href="/"
              className="group inline-flex h-10 items-center gap-2 rounded-full px-4 text-[14px] font-medium text-[#55524a] transition-colors hover:bg-[#1d1b15]/[0.05] hover:text-[#1d1b15]"
            >
              <ArrowLeft
                className="size-4 transition-transform duration-300 group-hover:-translate-x-0.5"
                aria-hidden
              />
              Back to home
            </Link>
          </motion.div>
        </header>

        {/* Card */}
        <main id="main-content" className="relative z-10 flex flex-1 items-center justify-center px-4 py-8 sm:px-6">
          <motion.section
            initial={{ opacity: 0, y: 32, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.8, ease: EASE }}
            className="w-full max-w-5xl overflow-hidden rounded-[28px] border border-[#e5e2d2] bg-[#fffdf7] shadow-[0_32px_90px_-28px_rgba(29,27,21,0.3)]"
          >
            {/* login → image on the right · signup → image on the left */}
            <div
              className={cn(
                "flex flex-col md:min-h-[624px]",
                isLogin ? "md:flex-row-reverse" : "md:flex-row"
              )}
            >
              <ImagePanel mode={mode} dir={dir} />
              <FormPanel
                mode={mode}
                dir={dir}
                role={role}
                onRoleChange={setRole}
                success={success}
                userName={userName}
                notice={notice}
                onToggle={toggle}
                onSuccess={handleSuccess}
                onNotice={showNotice}
                linkNote={linkNote}
                target={target}
                initialEmail={initialEmail}
              />

            </div>
          </motion.section>
        </main>

        {/* Footer */}
        <footer className="relative z-10 mx-auto flex w-full max-w-7xl flex-col items-center justify-between gap-3 px-5 py-6 text-[12.5px] text-[#6b675c] sm:flex-row sm:px-8">
          <p>© {new Date().getFullYear()} {SITE.legalName}</p>
          <nav aria-label="Legal" className="flex gap-5">
            <Link href="/terms" className="py-1 transition-colors hover:text-[#1d1b15]">
              Terms
            </Link>
            <Link href="/privacy" className="py-1 transition-colors hover:text-[#1d1b15]">
              Privacy
            </Link>
            <Link href="/cookies" className="py-1 transition-colors hover:text-[#1d1b15]">
              Cookies
            </Link>
          </nav>
        </footer>
      </div>
    </MotionConfig>
  );
}
