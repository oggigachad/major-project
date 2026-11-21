"use client";

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ShieldCheck,
  UserCheck,
  UserX,
  Crown,
  Users,
  Briefcase,
  Code2,
  CalendarClock,
  CheckCircle2,
  Clock,
  Loader2,
  ArrowUpDown,
  Lock,
} from "lucide-react";
import { EASE } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";
import { useDashboard } from "./context";

interface RecruiterRow {
  id: string;
  name: string;
  email: string;
  phone?: string;
  designation: string;
  org_role: "OWNER" | "ADMIN" | "RECRUITER" | string;
  company_membership_status: "APPROVED" | "PENDING" | "REJECTED" | string;
  email_verified: boolean;
  location: string;
  created_at?: string | null;
  last_login_at?: string | null;
  metrics: {
    jobs_created: number;
    open_jobs: number;
    candidates_in_pipeline: number;
    assessments_issued: number;
    interviews_conducted: number;
    hired_count: number;
  };
  recent_activity: {
    action: string;
    detail: string;
    at?: string | null;
  }[];
}

interface TeamGovernanceResponse {
  company_id: string;
  company_name: string;
  company_domain: string;
  viewer_org_role: "OWNER" | "ADMIN" | "RECRUITER" | string;
  team: RecruiterRow[];
  pending_requests: RecruiterRow[];
}

export function TeamGovernanceView() {
  const { user, toast } = useDashboard();
  const [data, setData] = useState<TeamGovernanceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  const loadTeam = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/company/team");
      if (res.status === 403) {
        setForbidden(true);
        return;
      }
      if (res.ok) {
        const json = await res.json();
        setData(json);
        setForbidden(false);
      }
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadTeam();
    });
  }, [loadTeam]);

  const handleApprove = async (memberId: string, name: string) => {
    setBusyId(memberId);
    try {
      const res = await apiFetch(`/api/v1/company/members/${memberId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok) {
        toast(`Approved ${name} to join ${data?.company_name || "company"}!`);
        await loadTeam();
      } else {
        toast(json.error || "Failed to approve member", { tone: "error" });
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleReject = async (memberId: string, name: string) => {
    setBusyId(memberId);
    try {
      const res = await apiFetch(`/api/v1/company/members/${memberId}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok) {
        toast(`Declined / revoked ${name}`, { tone: "info" });
        await loadTeam();
      } else {
        toast(json.error || "Failed to reject member", { tone: "error" });
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleRoleChange = async (memberId: string, name: string, targetRole: "ADMIN" | "RECRUITER") => {
    setBusyId(memberId);
    try {
      const res = await apiFetch(`/api/v1/company/members/${memberId}/role`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ org_role: targetRole }),
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok) {
        toast(`${name} is now ${targetRole === "ADMIN" ? "a Company Admin" : "a Recruiter"}`);
        await loadTeam();
      } else {
        toast(json.error || "Could not update role", { tone: "error" });
      }
    } finally {
      setBusyId(null);
    }
  };

  const viewerRole = (data?.viewer_org_role || user?.org_role || "RECRUITER").toUpperCase();
  const isOwner = viewerRole === "OWNER";

  if (forbidden || (!loading && viewerRole !== "OWNER" && viewerRole !== "ADMIN")) {
    return (
      <div className="mx-auto max-w-[900px] px-4 py-12 sm:px-6 lg:px-8">
        <div className="rounded-[24px] border border-[#e5e2d2] bg-[#fffdf7] p-8 text-center">
          <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-[#1c1a14] text-[#dde0b8]">
            <Lock className="size-5" />
          </div>
          <h2 className="mt-4 font-serif-display text-2xl text-[#1d1b15]">
            Company Owner & Admin Access Only
          </h2>
          <p className="mt-2 text-[13.5px] text-[#55524a]">
            Only the sole Company Owner and promoted Company Admins can approve join requests and monitor recruiters.
          </p>
        </div>
      </div>
    );
  }

  if (loading && !data) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 py-8 sm:px-6 lg:px-8">
        <div className="h-36 animate-pulse rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7]" />
        <div className="mt-6 h-80 animate-pulse rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7]" />
      </div>
    );
  }

  const team = data?.team ?? [];
  const pending = data?.pending_requests ?? [];

  return (
    <div className="mx-auto max-w-[1200px] space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Header Banner */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: EASE }}
        className="rounded-[24px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)]"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#1c1a14] px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#dde0b8]">
                <Crown className="size-3.5 text-[#dde0b8]" />
                {viewerRole} COMMAND CENTER
              </span>
              <span className="rounded-full border border-[#d8d5c4] bg-[#faf8ef] px-3 py-1 font-mono text-[11.5px] font-bold text-[#1d1b15]">
                {data?.company_id}
              </span>
            </div>
            <h2 className="mt-2.5 font-serif-display text-[26px] text-[#1d1b15]">
              {data?.company_name} — Team Governance & Recruiter Monitoring
            </h2>
            <p className="mt-1 text-[13.5px] text-[#55524a]">
              Strictly <strong>1 Company Owner</strong> and <strong>Multiple Admins</strong> with full 9-section
              visibility to approve recruiters and monitor every recruiter&apos;s pipeline activity.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] px-4 py-2.5 text-center">
              <span className="block text-[10.5px] font-semibold uppercase tracking-wider text-[#8a8578]">
                Owner
              </span>
              <span className="font-serif-display text-xl font-bold text-[#1d1b15]">1</span>
            </div>
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] px-4 py-2.5 text-center">
              <span className="block text-[10.5px] font-semibold uppercase tracking-wider text-[#8a8578]">
                Admins
              </span>
              <span className="font-serif-display text-xl font-bold text-[#4b5a26]">
                {team.filter((m) => m.org_role === "ADMIN" && m.company_membership_status === "APPROVED").length}
              </span>
            </div>
            <div className="rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] px-4 py-2.5 text-center">
              <span className="block text-[10.5px] font-semibold uppercase tracking-wider text-[#8a8578]">
                Recruiters
              </span>
              <span className="font-serif-display text-xl font-bold text-[#1d1b15]">
                {team.filter((m) => m.org_role === "RECRUITER" && m.company_membership_status === "APPROVED").length}
              </span>
            </div>
          </div>
        </div>
      </motion.div>

      {/* Pending Owner / Admin Approvals Section */}
      <div className="rounded-[24px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)]">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Clock className="size-5 text-[#b47b22]" />
            <div>
              <h3 className="font-serif-display text-[20px] text-[#1d1b15]">
                Pending Company Join Requests ({pending.length})
              </h3>
              <p className="text-[12.5px] text-[#716d63]">
                Recruiters who registered under variation names of {data?.company_name} (e.g.{" "}
                <code className="font-mono">{data?.company_name?.toLowerCase()}</code>,{" "}
                <code className="font-mono">{data?.company_domain}</code>,{" "}
                <code className="font-mono">{data?.company_name?.toUpperCase()}</code>) awaiting approval.
              </p>
            </div>
          </div>
        </div>

        {pending.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-[#d9d5c3] bg-[#faf8ef] p-5 text-center text-[13px] text-[#716d63]">
            <CheckCircle2 className="mx-auto mb-1.5 size-5 text-[#6f7c3d]" />
            No pending recruiter join requests. All company members are verified.
          </div>
        ) : (
          <div className="divide-y divide-[#ece9dc]">
            {pending.map((req) => (
              <div key={req.id} className="flex flex-wrap items-center justify-between gap-4 py-3.5">
                <div>
                  <div className="flex items-center gap-2">
                    <p className="text-[14px] font-semibold text-[#1d1b15]">{req.name}</p>
                    <span className="rounded-full bg-[#fcf6e8] px-2.5 py-0.5 text-[10.5px] font-bold text-[#9a5f1a] border border-[#e7d6ac]">
                      PENDING APPROVAL
                    </span>
                  </div>
                  <p className="text-[12.5px] text-[#6b675c]">
                    {req.email} · {req.designation} · {req.phone || "No phone"}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busyId === req.id}
                    onClick={() => handleApprove(req.id, req.name)}
                    className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[#6f7c3d] px-4 text-[12.5px] font-semibold text-white shadow-xs hover:bg-[#5a662f] disabled:opacity-50"
                  >
                    {busyId === req.id ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <UserCheck className="size-3.5" />
                    )}
                    Accept into Company
                  </button>
                  <button
                    type="button"
                    disabled={busyId === req.id}
                    onClick={() => handleReject(req.id, req.name)}
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#e5c9c1] bg-[#fbf4f1] px-4 text-[12.5px] font-semibold text-[#932724] hover:bg-[#f6e5df] disabled:opacity-50"
                  >
                    <UserX className="size-3.5" />
                    Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recruiter Activity & Performance Monitor Table */}
      <div className="rounded-[24px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)]">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="font-serif-display text-[20px] text-[#1d1b15]">
              Recruiter Monitoring & Hierarchy Roster ({team.length})
            </h3>
            <p className="text-[12.5px] text-[#716d63]">
              Live monitoring of each recruiter&apos;s personal jobs, candidates, assessments, and interviews.{" "}
              {isOwner
                ? "As the sole Company Owner, you can promote Recruiters to Admins or demote Admins."
                : "As a Company Admin, you can monitor all recruiters and approve new join requests."}
            </p>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead>
              <tr className="border-b border-[#e5e2d2] text-[11px] font-bold uppercase tracking-wider text-[#8a8578]">
                <th className="py-3 pr-4">Member & Work Email</th>
                <th className="px-3 py-3">Hierarchy Role</th>
                <th className="px-3 py-3">Status</th>
                <th className="px-3 py-3 text-center">Personal Jobs</th>
                <th className="px-3 py-3 text-center">Personal Candidates</th>
                <th className="px-3 py-3 text-center">Assessments</th>
                <th className="px-3 py-3 text-center">Interviews</th>
                <th className="py-3 pl-3 text-right">Governance Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ece9dc]">
              {team.map((m) => {
                const roleUpper = String(m.org_role || "RECRUITER").toUpperCase();
                const statusUpper = String(m.company_membership_status || "APPROVED").toUpperCase();
                return (
                  <tr key={m.id} className="hover:bg-[#faf8ef]/70">
                    <td className="py-3.5 pr-4">
                      <p className="font-semibold text-[#1d1b15]">{m.name}</p>
                      <p className="text-[12px] text-[#6b675c]">
                        {m.email} · {m.designation}
                      </p>
                    </td>
                    <td className="px-3 py-3.5">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10.5px] font-bold uppercase tracking-wider",
                          roleUpper === "OWNER"
                            ? "bg-[#1c1a14] text-[#dde0b8]"
                            : roleUpper === "ADMIN"
                              ? "bg-[#eef2df] text-[#4b5a26] border border-[#c8d4a6]"
                              : "bg-[#f4f2ea] text-[#55524a]"
                        )}
                      >
                        {roleUpper === "OWNER" && <Crown className="size-3" />}
                        {roleUpper === "ADMIN" && <ShieldCheck className="size-3" />}
                        {roleUpper} ({roleUpper === "RECRUITER" ? "6 sections" : "9 sections"})
                      </span>
                    </td>
                    <td className="px-3 py-3.5">
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-0.5 text-[10.5px] font-bold uppercase",
                          statusUpper === "APPROVED"
                            ? "bg-[#eef2df] text-[#4b5a26]"
                            : statusUpper === "PENDING"
                              ? "bg-[#fcf6e8] text-[#9a5f1a]"
                              : "bg-[#fbf4f1] text-[#932724]"
                        )}
                      >
                        {statusUpper}
                      </span>
                    </td>
                    <td className="px-3 py-3.5 text-center font-semibold text-[#1d1b15]">
                      <span className="inline-flex items-center gap-1">
                        <Briefcase className="size-3.5 text-[#6f7c3d]" />
                        {m.metrics.jobs_created}
                      </span>
                    </td>
                    <td className="px-3 py-3.5 text-center font-semibold text-[#1d1b15]">
                      <span className="inline-flex items-center gap-1">
                        <Users className="size-3.5 text-[#6f7c3d]" />
                        {m.metrics.candidates_in_pipeline}
                      </span>
                    </td>
                    <td className="px-3 py-3.5 text-center font-semibold text-[#1d1b15]">
                      <span className="inline-flex items-center gap-1">
                        <Code2 className="size-3.5 text-[#6f7c3d]" />
                        {m.metrics.assessments_issued}
                      </span>
                    </td>
                    <td className="px-3 py-3.5 text-center font-semibold text-[#1d1b15]">
                      <span className="inline-flex items-center gap-1">
                        <CalendarClock className="size-3.5 text-[#6f7c3d]" />
                        {m.metrics.interviews_conducted}
                      </span>
                    </td>
                    <td className="py-3.5 pl-3 text-right">
                      {roleUpper === "OWNER" ? (
                        <span className="text-[11.5px] font-medium text-[#8a8578]">Sole Company Owner</span>
                      ) : (
                        <div className="inline-flex items-center justify-end gap-2">
                          {statusUpper !== "APPROVED" && (
                            <button
                              type="button"
                              disabled={busyId === m.id}
                              onClick={() => handleApprove(m.id, m.name)}
                              className="rounded-full bg-[#6f7c3d] px-3 py-1 text-[11.5px] font-semibold text-white hover:bg-[#5a662f]"
                            >
                              Approve
                            </button>
                          )}
                          {isOwner && statusUpper === "APPROVED" && (
                            <button
                              type="button"
                              disabled={busyId === m.id}
                              onClick={() =>
                                handleRoleChange(m.id, m.name, roleUpper === "ADMIN" ? "RECRUITER" : "ADMIN")
                              }
                              className="inline-flex items-center gap-1 rounded-full border border-[#d8d5c4] bg-[#faf8ef] px-3 py-1 text-[11.5px] font-semibold text-[#1d1b15] hover:bg-[#eef2df]"
                            >
                              <ArrowUpDown className="size-3 text-[#6f7c3d]" />
                              {roleUpper === "ADMIN" ? "Demote to Recruiter" : "Promote to Admin"}
                            </button>
                          )}
                          {statusUpper === "APPROVED" && (isOwner || roleUpper === "RECRUITER") && (
                            <button
                              type="button"
                              disabled={busyId === m.id}
                              onClick={() => handleReject(m.id, m.name)}
                              className="rounded-full border border-[#e5c9c1] bg-[#fbf4f1] px-2.5 py-1 text-[11px] font-semibold text-[#932724] hover:bg-[#f6e5df]"
                            >
                              Revoke
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
