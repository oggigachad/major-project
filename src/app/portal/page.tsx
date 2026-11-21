"use client";

/* ------------------------------------------------------------------ */
/* Candidate / Student Cockpit Portal                                 */
/* Route: /portal                                                      */
/* Provides an advanced, multi-tab application cockpit matching the   */
/* recruiter dashboard, with real-time two-way synchronization.       */
/* ------------------------------------------------------------------ */

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, RefreshCw } from "lucide-react";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { useLive } from "@/lib/live";

import { PortalShell } from "@/components/portal/portal-shell";
import { OverviewTab } from "@/components/portal/overview-tab";
import { AssessmentsTab } from "@/components/portal/assessments-tab";
import { InterviewsTab } from "@/components/portal/interviews-tab";
import { JobsTab } from "@/components/portal/jobs-tab";
import { ProfileTab } from "@/components/portal/profile-tab";
import { CoachTab } from "@/components/portal/coach-tab";
import type { PortalProfile, PortalTab } from "@/components/portal/types";

export default function CandidatePortalPage() {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<PortalTab>(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const tabParam = params.get("tab") as PortalTab | null;
      if (
        tabParam &&
        ["overview", "assessments", "interviews", "jobs", "profile", "cindy"].includes(
          tabParam
        )
      ) {
        return tabParam;
      }
    }
    return "overview";
  });
  const [profile, setProfile] = useState<PortalProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [withdrawing, setWithdrawing] = useState(false);
  const [notifications, setNotifications] = useState<
    Array<{ id: string; title: string; time: string; tone?: string }>
  >([]);

  const noticeTimer = useRef<number | null>(null);
  const reloadTimer = useRef<number | null>(null);

  const load = useCallback(
    async (quiet = false) => {
      if (!quiet) setLoading(true);
      try {
        const res = await apiFetch("/api/v1/candidates/profile/me");
        if (res.status === 401) {
          router.replace("/login?next=/portal");
          return;
        }
        if (!res.ok) throw new Error((await apiProblem(res)).message);
        const data = await res.json();
        setProfile(data);
        setError(null);
      } catch (err: any) {
        setError(err?.message || "Your application could not be loaded.");
      } finally {
        setLoading(false);
      }
    },
    [router]
  );

  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);

  const say = (text: string) => {
    setNotice(text);
    if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
    noticeTimer.current = window.setTimeout(() => setNotice(null), 6000);
  };

  /* Two-way real-time WebSocket synchronization (zero-delay sync with recruiter) */
  const liveStatus = useLive((type) => {
    const messages: Record<string, string> = {
      "candidate:created": "Your application was registered in the candidate portal.",
      "candidate:updated": "Your profile and screening evaluation updated in real time.",
      "candidate:stage": "Your application stage moved forward.",
      "assessment:assigned": "A technical assessment is now ready for you!",
      "assessment:started": "Technical assessment attempt started.",
      "assessment:completed": "Your technical assessment score is in.",
      "assessment:updated": "Your assessment status updated.",
      "interview:assigned": "Your AI interview room is now ready!",
      "interview:started": "AI interview session started.",
      "interview:completed": "Your AI interview evaluation & feedback are ready.",
      "proctor:alert": "Proctoring integrity notification recorded.",
      "job:created": "New position opened on the jobs board.",
      "job:updated": "Open position requirements updated.",
    };

    if (type in messages) {
      const messageText = messages[type];
      say(messageText);

      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          title: messageText,
          time: "Just now",
          tone: type.includes("completed") || type.includes("assigned") ? "olive" : "ink",
        },
        ...prev.slice(0, 9),
      ]);
    }

    if (reloadTimer.current) window.clearTimeout(reloadTimer.current);
    reloadTimer.current = window.setTimeout(() => void load(true), 25);
  });

  const handleWithdraw = async () => {
    setWithdrawing(true);
    try {
      const res = await apiFetch("/api/v1/candidates/profile/me/withdraw", {
        method: "POST",
      });
      if (res.ok) {
        say("Your application was withdrawn.");
        await load(true);
      } else {
        say((await apiProblem(res, "Your application could not be withdrawn.")).message);
      }
    } catch {
      say("The server could not be reached.");
    } finally {
      setWithdrawing(false);
    }
  };

  return (
    <>
      <PortalShell
        activeTab={activeTab}
        onTabChange={setActiveTab}
        profile={profile}
        loading={loading}
        onRefresh={() => load()}
        liveStatus={liveStatus}
        notifications={notifications}
        onClearNotifications={() => setNotifications([])}
      >
        {/* Notice toast */}
        <AnimatePresence>
          {notice && (
            <motion.div
              role="status"
              initial={{ opacity: 0, y: -16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -16 }}
              className="fixed left-1/2 top-20 z-50 -translate-x-1/2 rounded-full bg-[#1d1b15] px-5 py-2.5 text-[12.5px] font-medium text-[#dde0b8] shadow-xl"
            >
              {notice}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Loading initial shell */}
        {loading && !profile ? (
          <div className="flex flex-col items-center py-24 text-center">
            <RefreshCw className="size-8 animate-spin text-[#6f7c3d]" aria-hidden />
            <p className="mt-3 text-[14px] font-medium text-[#55524a]">
              Loading your application cockpit...
            </p>
          </div>
        ) : error && !profile ? (
          <div className="rounded-3xl border border-[#f2e2da] bg-[#fbf4f1] p-8 text-center text-[#a15b48]">
            <AlertCircle className="mx-auto size-8" aria-hidden />
            <h2 className="mt-2 font-serif-display text-[18px]">
              Could not load your application
            </h2>
            <p className="mt-1 text-[13px]">{error}</p>
            <button
              onClick={() => load()}
              className="mt-4 rounded-full bg-[#6f7c3d] px-5 py-2 text-[12.5px] font-semibold text-white transition-colors hover:bg-[#5a662f]"
            >
              Try again
            </button>
          </div>
        ) : (
          <>
            {activeTab === "overview" && (
              <OverviewTab
                profile={profile}
                onTabChange={setActiveTab}
                onWithdraw={handleWithdraw}
                withdrawing={withdrawing}
              />
            )}

            {activeTab === "assessments" && (
              <AssessmentsTab profile={profile} />
            )}

            {activeTab === "interviews" && (
              <InterviewsTab profile={profile} />
            )}

            {activeTab === "jobs" && (
              <JobsTab
                profile={profile}
                onTabChange={setActiveTab}
                onApplied={() => void load(true)}
              />
            )}

            {activeTab === "profile" && (
              <ProfileTab
                key={profile?.candidate?.id || profile?.user?.id || "profile"}
                profile={profile}
                onSaved={() => void load(true)}
              />
            )}

            {activeTab === "cindy" && (
              <CoachTab profile={profile} />
            )}
          </>
        )}
      </PortalShell>
    </>
  );
}
