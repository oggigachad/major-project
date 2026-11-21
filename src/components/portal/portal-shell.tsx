"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal Shell — sidebar, topbar, live sync & notifications */
/* ------------------------------------------------------------------ */

import { useState, useRef, useEffect, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  LayoutDashboard,
  Code2,
  CalendarClock,
  Briefcase,
  UserCheck,
  Sparkles,
  Menu,
  X,
  Bell,
  RefreshCw,
  LogOut,
  ChevronRight,
  ExternalLink,
  CheckCircle2,
} from "lucide-react";
import { EvalixLogo } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";
import type { LiveStatus } from "@/lib/live";
import type { PortalProfile, PortalTab } from "./types";

interface NavItem {
  id: PortalTab;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string | number | null;
  badgeTone?: "olive" | "amber" | "ink";
}

export function PortalShell({
  activeTab,
  onTabChange,
  profile,
  loading,
  onRefresh,
  liveStatus,
  notifications,
  onClearNotifications,
  children,
}: {
  activeTab: PortalTab;
  onTabChange: (tab: PortalTab) => void;
  profile: PortalProfile | null;
  loading: boolean;
  onRefresh: () => void;
  liveStatus: LiveStatus;
  notifications: Array<{ id: string; title: string; time: string; tone?: string }>;
  onClearNotifications: () => void;
  children: ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const notifRef = useRef<HTMLDivElement>(null);
  const router = useRouter();

  const candidate = profile?.candidate;
  const user = profile?.user;

  // Derive badges for tabs
  const hasPendingAssessment =
    Boolean(profile?.assessment_id) &&
    profile?.assessment_status !== "COMPLETED" &&
    candidate?.stage !== "rejected";
  const hasPendingInterview =
    Boolean(profile?.interview_session_id) &&
    profile?.interview_status !== "COMPLETED" &&
    candidate?.stage !== "rejected";

  const NAV_ITEMS: NavItem[] = [
    { id: "overview", label: "Overview", icon: LayoutDashboard },
    {
      id: "assessments",
      label: "My Assessments",
      icon: Code2,
      badge: hasPendingAssessment ? "Ready" : profile?.assessment_status === "COMPLETED" ? "Done" : null,
      badgeTone: hasPendingAssessment ? "olive" : "ink",
    },
    {
      id: "interviews",
      label: "My Interviews",
      icon: CalendarClock,
      badge: hasPendingInterview ? "Ready" : profile?.interview_status === "COMPLETED" ? "Done" : null,
      badgeTone: hasPendingInterview ? "olive" : "ink",
    },
    { id: "jobs", label: "Explore Jobs", icon: Briefcase },
    { id: "profile", label: "Profile & Resume", icon: UserCheck },
    {
      id: "cindy",
      label: "Cindy AI Coach",
      icon: Sparkles,
      badge: "AI",
      badgeTone: "olive",
    },
  ];

  const TITLES: Record<PortalTab, { title: string; subtitle: string }> = {
    overview: {
      title: "Application Overview",
      subtitle: "Track your recruitment milestones, scores, and next action items in real-time.",
    },
    assessments: {
      title: "Technical Assessments",
      subtitle: "Complete verified coding & theoretical challenges in our proctored environment.",
    },
    interviews: {
      title: "AI Interviews",
      subtitle: "Participate in adaptive conversational AI interviews tailored to your role.",
    },
    jobs: {
      title: "Career Opportunities",
      subtitle: "Explore open job requisitions and submit 1-click applications directly.",
    },
    profile: {
      title: "Candidate Profile & Resume",
      subtitle: "Manage your contact info, verified skills tags, and uploaded curriculum vitae.",
    },
    cindy: {
      title: "Cindy Career Coach",
      subtitle: "Get intelligent role preparation, interview tips, and tailored skill feedback.",
    },
  };

  const displayName = candidate?.name || user?.name || "Applicant";
  const initials = displayName
    .split(/\s+/)
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  const signOut = async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      /* Session cookie cleared on redirect */
    }
    router.push("/login");
    router.refresh();
  };

  // Close notifications popover on click outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const currentTabMeta = TITLES[activeTab] || TITLES.overview;

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        {/* Brand header */}
        <div className="flex h-16 shrink-0 items-center justify-between px-6 border-b border-white/5">
          <Link href="/portal" className="flex items-center gap-2.5">
            <EvalixLogo invert />
          </Link>
          <span className="rounded-full bg-[#dde0b8]/15 px-2 py-0.5 text-[10.5px] font-semibold text-[#dde0b8]">
            Student Portal
          </span>
        </div>

        {/* Navigation items */}
        <nav className="px-3 py-5" aria-label="Candidate Navigation">
          <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#8a8578]">
            My Application
          </p>
          <ul className="flex flex-col gap-1.5">
            {NAV_ITEMS.slice(0, 3).map((item) => {
              const active = activeTab === item.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onTabChange(item.id);
                      setMobileOpen(false);
                    }}
                    className={cn(
                      "group relative flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-[13.5px] font-medium transition-colors",
                      active
                        ? "bg-[#2c2a20] text-[#dde0b8]"
                        : "text-[#b9b4a4] hover:bg-white/5 hover:text-[#f4f2ea]"
                    )}
                  >
                    <span className="flex items-center gap-3">
                      {active && (
                        <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-[#dde0b8]" />
                      )}
                      <item.icon className="size-[18px] shrink-0" />
                      <span>{item.label}</span>
                    </span>
                    {item.badge && (
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 text-[10px] font-bold tracking-wide uppercase",
                          item.badgeTone === "olive"
                            ? "bg-[#6f7c3d] text-white"
                            : "bg-white/10 text-[#dde0b8]"
                        )}
                      >
                        {item.badge}
                      </span>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>

          <p className="px-3 pb-2 pt-6 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#8a8578]">
            Career & Growth
          </p>
          <ul className="flex flex-col gap-1.5">
            {NAV_ITEMS.slice(3).map((item) => {
              const active = activeTab === item.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onTabChange(item.id);
                      setMobileOpen(false);
                    }}
                    className={cn(
                      "group relative flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-[13.5px] font-medium transition-colors",
                      active
                        ? "bg-[#2c2a20] text-[#dde0b8]"
                        : "text-[#b9b4a4] hover:bg-white/5 hover:text-[#f4f2ea]"
                    )}
                  >
                    <span className="flex items-center gap-3">
                      {active && (
                        <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-[#dde0b8]" />
                      )}
                      <item.icon className="size-[18px] shrink-0" />
                      <span>{item.label}</span>
                    </span>
                    {item.badge && (
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 text-[10px] font-bold tracking-wide uppercase",
                          item.badgeTone === "olive"
                            ? "bg-[#6f7c3d] text-white"
                            : "bg-white/10 text-[#dde0b8]"
                        )}
                      >
                        {item.badge}
                      </span>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>

      {/* User profile footer */}
      <div className="shrink-0 border-t border-white/10 p-3">
        <div className="flex items-center gap-3 rounded-xl px-2 py-2">
          {user?.profile_photo_url ? (
            <img
              src={user.profile_photo_url}
              alt={displayName}
              className="size-9 shrink-0 rounded-full object-cover border border-white/20"
            />
          ) : (
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-[#dde0b8] text-[12px] font-bold text-[#454e1e]">
              {initials}
            </span>
          )}
          <div className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-medium text-[#f4f2ea]">
              {displayName}
            </span>
            <span className="block truncate text-[11px] text-[#8a8578]">
              {candidate?.role || "Applicant"} · Candidate
            </span>
          </div>

          <button
            type="button"
            onClick={signOut}
            aria-label="Sign out"
            title="Sign out"
            className="grid size-8 shrink-0 place-items-center rounded-lg text-[#8a8578] transition-colors hover:bg-white/10 hover:text-[#f4f2ea]"
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#f4f2ea] text-[#1d1b15]">
      {/* Desktop Sidebar Rail */}
      <aside className="hidden w-64 shrink-0 border-r border-[#2c2a20] bg-[#1d1b15] lg:block">
        <div className="no-scrollbar sticky top-0 h-screen overflow-y-auto">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden"
            />
            <motion.div
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", damping: 25, stiffness: 200 }}
              className="fixed inset-y-0 left-0 z-50 w-72 bg-[#1d1b15] shadow-2xl lg:hidden"
            >
              <div className="flex h-full flex-col">
                <div className="flex h-16 items-center justify-between px-5 border-b border-white/5">
                  <EvalixLogo invert />
                  <button
                    type="button"
                    onClick={() => setMobileOpen(false)}
                    className="grid size-8 place-items-center rounded-lg text-[#8a8578] hover:bg-white/10 hover:text-[#f4f2ea]"
                  >
                    <X className="size-5" />
                  </button>
                </div>
                <div className="no-scrollbar flex-1 overflow-y-auto">{sidebarContent}</div>
              </div>
            </motion.div>
          </>
        )}
      </AnimatePresence>

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Topbar */}
        <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between border-b border-[#e5e2d2] bg-[#fffdf7]/95 px-4 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="grid size-9 place-items-center rounded-xl border border-[#e5e2d2] text-[#55524a] hover:bg-[#eeece1] lg:hidden"
            >
              <Menu className="size-5" />
            </button>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="font-serif-display text-[19px] font-medium tracking-tight text-[#1d1b15]">
                  {currentTabMeta.title}
                </h1>
                {candidate?.stage && (
                  <span className="hidden rounded-full border border-[#e5e2d2] bg-[#f4f2ea] px-2.5 py-0.5 text-[11px] font-semibold capitalize text-[#55524a] sm:inline-block">
                    {candidate.stage === "rejected" ? "Closed" : candidate.stage}
                  </span>
                )}
              </div>
              <p className="hidden text-[12px] text-[#8a8578] md:block">
                {currentTabMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Live WebSocket Status Pill */}
            <span
              className="flex items-center gap-1.5 rounded-full border border-[#e5e2d2] bg-[#faf8ef] px-3 py-1 text-[11px] font-medium text-[#55524a]"
              role="status"
              title={liveStatus === "connected" ? "Real-time sync active" : "Reconnecting to live channel"}
            >
              <span
                className={cn(
                  "size-2 rounded-full",
                  liveStatus === "connected"
                    ? "bg-[#10b981] animate-pulse"
                    : "bg-[#d9a55c]"
                )}
                aria-hidden
              />
              <span className="hidden sm:inline">
                {liveStatus === "connected" ? "Live sync" : "Reconnecting"}
              </span>
            </span>

            {/* Notifications Popover */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Notifications"
                className="relative grid size-9 place-items-center rounded-full border border-[#e5e2d2] bg-[#faf8ef] text-[#55524a] transition-colors hover:bg-[#eeece1]"
              >
                <Bell className="size-4" />
                {notifications.length > 0 && (
                  <span className="absolute right-1 top-1 size-2 rounded-full bg-[#6f7c3d]" />
                )}
              </button>

              <AnimatePresence>
                {notifOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 8, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 8, scale: 0.98 }}
                    transition={{ duration: 0.15 }}
                    className="absolute right-0 top-11 z-50 w-80 rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-4 shadow-xl"
                  >
                    <div className="flex items-center justify-between pb-3 border-b border-[#e5e2d2]">
                      <span className="font-serif-display text-[15px] font-medium">Activity & Updates</span>
                      {notifications.length > 0 && (
                        <button
                          type="button"
                          onClick={onClearNotifications}
                          className="text-[11px] text-[#8a8578] hover:text-[#1d1b15]"
                        >
                          Clear
                        </button>
                      )}
                    </div>
                    <div className="mt-2 max-h-60 overflow-y-auto">
                      {notifications.length === 0 ? (
                        <p className="py-4 text-center text-[12.5px] text-[#8a8578]">
                          No recent updates. Live events will appear here.
                        </p>
                      ) : (
                        <ul className="flex flex-col gap-2">
                          {notifications.map((n) => (
                            <li
                              key={n.id}
                              className="rounded-xl border border-[#e5e2d2] bg-[#faf8ef] p-2.5 text-[12px]"
                            >
                              <div className="flex items-center justify-between font-medium text-[#1d1b15]">
                                <span>{n.title}</span>
                                <span className="text-[10px] text-[#8a8578]">{n.time}</span>
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Quick Refresh */}
            <button
              type="button"
              onClick={onRefresh}
              aria-label="Refresh data"
              title="Refresh application data"
              className="grid size-9 place-items-center rounded-full border border-[#e5e2d2] bg-[#faf8ef] text-[#55524a] transition-colors hover:bg-[#eeece1]"
            >
              <RefreshCw className={cn("size-4", loading && "animate-spin text-[#6f7c3d]")} />
            </button>

            {/* User chip */}
            <button
              type="button"
              onClick={() => onTabChange("profile")}
              className="hidden items-center gap-2 rounded-full border border-[#e5e2d2] bg-[#faf8ef] py-1 pl-1 pr-3 text-[12px] font-medium text-[#1d1b15] hover:bg-[#eeece1] sm:flex"
            >
              <span className="grid size-7 place-items-center rounded-full bg-[#dde0b8] text-[11px] font-bold text-[#454e1e]">
                {initials}
              </span>
              <span className="max-w-[100px] truncate">{displayName}</span>
            </button>
          </div>
        </header>

        {/* Dynamic Tab Body */}
        <main id="main-content" className="flex-1 overflow-y-auto px-4 py-8 sm:px-8">
          <div className="mx-auto max-w-5xl">{children}</div>
        </main>
      </div>
    </div>
  );
}

