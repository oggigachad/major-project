"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Building2,
  Globe,
  ShieldCheck,
  Users,
  Briefcase,
  Target,
  Copy,
  Check,
  ArrowUpRight,
  Sparkles,
  UserCheck,
  Lock,
} from "lucide-react";
import { EASE } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";
import { useDashboard, type DashboardStats } from "./context";
import { AreaChart, FunnelBars } from "./charts";
import type { Job } from "./data";

interface CompanyMember {
  id: string;
  name: string;
  email: string;
  designation: string;
  org_role: "OWNER" | "ADMIN" | "RECRUITER" | string;
  location: string;
  joined_at?: string | null;
}

interface CompanyOverviewResponse {
  company: {
    company_id: string;
    canonical_brand: string;
    company_name: string;
    company_domain: string;
    website: string;
    company_description: string;
    company_logo_url: string;
    owner: {
      id: string;
      name: string;
      email: string;
      designation: string;
    };
    hierarchy_counts: {
      owner: number;
      admins: number;
      recruiters: number;
      pending_approvals: number;
      total_approved: number;
    };
  };
  viewer: {
    id: string;
    org_role: string;
    company_membership_status: string;
  };
  company_stats: DashboardStats;
  personal_stats: DashboardStats;
  company_jobs: Job[];
  members: CompanyMember[];
}

export function CompanyDataView() {
  const { user, toast } = useDashboard();
  const [data, setData] = useState<CompanyOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  const loadCompanyData = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/company/overview");
      if (res.ok) {
        const json = await res.json();
        setData(json);
      }
    } catch {
      /* ignore network hiccup */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadCompanyData();
    });
  }, [loadCompanyData]);

  const copyCompanyId = () => {
    const cid = data?.company.company_id || user?.company_id || "";
    if (!cid) return;
    navigator.clipboard.writeText(cid);
    setCopied(true);
    toast(`Copied Company ID: ${cid}`);
    setTimeout(() => setCopied(false), 2500);
  };

  if (loading && !data) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 py-8 sm:px-6 lg:px-8">
        <div className="h-44 animate-pulse rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7]" />
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-32 animate-pulse rounded-[20px] border border-[#e5e2d2] bg-[#fffdf7]" />
          ))}
        </div>
      </div>
    );
  }

  const comp = data?.company;
  const cStats = data?.company_stats;
  const pStats = data?.personal_stats;
  const orgRole = (data?.viewer.org_role || user?.org_role || "RECRUITER").toUpperCase();
  const isOwnerOrAdmin = orgRole === "OWNER" || orgRole === "ADMIN";

  const flowLabels = cStats?.flow.labels ?? ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"];
  const flowApplied = cStats?.flow.applied ?? [0, 0, 0, 0, 0, 0, 0, 0];
  const flowShortlisted = cStats?.flow.shortlisted ?? [0, 0, 0, 0, 0, 0, 0, 0];
  const funnelStages = cStats?.funnel ?? [
    { label: "Applied", value: 0 },
    { label: "AI-screened", value: 0 },
    { label: "Assessed", value: 0 },
    { label: "Interviewed", value: 0 },
    { label: "Offers", value: 0 },
    { label: "Hired", value: 0 },
  ];

  return (
    <div className="mx-auto max-w-[1200px] space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Top Organization Identity Card */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, ease: EASE }}
        className="rounded-[24px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_14px_34px_rgba(29,27,21,0.05)]"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-4">
            {comp?.company_logo_url ? (
              <img
                src={comp.company_logo_url}
                alt={comp.company_name}
                className="size-16 rounded-2xl border border-[#e5e2d2] bg-white object-contain p-1.5"
              />
            ) : (
              <div className="grid size-16 place-items-center rounded-2xl bg-[#1c1a14] font-serif-display text-2xl text-[#dde0b8]">
                {(comp?.company_name || "C")[0].toUpperCase()}
              </div>
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="font-serif-display text-[28px] leading-tight text-[#1d1b15]">
                  {comp?.company_name || user?.company_name || "Organization"}
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#eef2df] px-3 py-0.5 text-[11.5px] font-bold text-[#4b5a26]">
                  <ShieldCheck className="size-3.5" />
                  Canonical Brand: {comp?.canonical_brand || "verified"}
                </span>
                <span className="inline-flex items-center rounded-full bg-[#1c1a14] px-3 py-0.5 text-[11px] font-bold uppercase tracking-wider text-[#dde0b8]">
                  Your Role: {orgRole}
                </span>
              </div>
              <p className="mt-1.5 max-w-2xl text-[13.5px] text-[#55524a]">
                {comp?.company_description ||
                  "Unified multi-tenant organization workspace. Shared company analytics and open requisitions are aggregated here, while each recruiter's personal pipeline remains strictly isolated."}
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-4 text-[12.5px] text-[#6b675c]">
                {comp?.company_domain && (
                  <span className="inline-flex items-center gap-1.5 font-medium text-[#1d1b15]">
                    <Globe className="size-3.5 text-[#6f7c3d]" />@{comp.company_domain}
                  </span>
                )}
                {comp?.owner?.name && (
                  <span className="inline-flex items-center gap-1.5">
                    <UserCheck className="size-3.5 text-[#6f7c3d]" />
                    Sole Company Owner: <strong className="text-[#1d1b15]">{comp.owner.name}</strong> (
                    {comp.owner.email})
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Company ID Copy Pill + Governance CTA */}
          <div className="flex flex-col items-end gap-2">
            <div className="flex items-center gap-2 rounded-2xl border border-[#d8d5c4] bg-[#faf8ef] px-3.5 py-2">
              <div>
                <span className="block text-[10px] font-bold uppercase tracking-wider text-[#6b665b]">
                  Sign-In Company ID
                </span>
                <code className="font-mono text-[14px] font-bold text-[#1d1b15]">
                  {comp?.company_id || user?.company_id || "comp-evalix"}
                </code>
              </div>
              <button
                type="button"
                onClick={copyCompanyId}
                className="ml-2 grid size-8 place-items-center rounded-xl border border-[#e5e2d2] bg-white text-[#55524a] transition-colors hover:bg-[#eef2df] hover:text-[#454e1e]"
                title="Copy Company ID"
              >
                {copied ? <Check className="size-4 text-[#6f7c3d]" /> : <Copy className="size-4" />}
              </button>
            </div>

            {isOwnerOrAdmin && (
              <Link
                href="/dashboard/team"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#6f7c3d] px-4 py-2 text-[12.5px] font-semibold text-white shadow-xs transition-colors hover:bg-[#5a662f]"
              >
                <ShieldCheck className="size-3.5" />
                Manage Team & Approvals
                {(comp?.hierarchy_counts.pending_approvals || 0) > 0 && (
                  <span className="ml-1 rounded-full bg-[#dde0b8] px-2 py-0.2 text-[11px] font-bold text-[#1c1a14]">
                    {comp?.hierarchy_counts.pending_approvals} pending
                  </span>
                )}
              </Link>
            )}
          </div>
        </div>

        {/* Data Isolation Architecture Banner */}
        <div className="mt-5 grid gap-3 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 sm:grid-cols-2">
          <div className="flex items-start gap-3">
            <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#eef2df] text-[#4b5a26]">
              <Building2 className="size-4" />
            </div>
            <div>
              <p className="text-[13px] font-semibold text-[#1d1b15]">
                Shared Company Data & Analytics (This Section)
              </p>
              <p className="text-[12px] text-[#6b675c]">
                All approved members of <strong>{comp?.company_name}</strong> ({comp?.company_id}) view the same
                aggregated company-wide metrics: <strong>{cStats?.kpis.totalCandidates ?? 0}</strong> total company
                candidates across <strong>{cStats?.kpis.activeJobs ?? 0}</strong> active company roles.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#1c1a14] text-[#dde0b8]">
              <Lock className="size-4" />
            </div>
            <div>
              <p className="text-[13px] font-semibold text-[#1d1b15]">
                Strict Personal Pipeline Isolation (Your Overview)
              </p>
              <p className="text-[12px] text-[#6b675c]">
                Your personal pipeline is strictly isolated to your account ({user?.email}):{" "}
                <strong>{pStats?.kpis.totalCandidates ?? 0}</strong> personal candidates and{" "}
                <strong>{pStats?.kpis.activeJobs ?? 0}</strong> personal roles. Personal data is never shared across
                recruiters.
              </p>
            </div>
          </div>
        </div>
      </motion.div>

      {/* Shared Company KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-[20px] border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-[0_10px_26px_rgba(29,27,21,0.04)]">
          <div className="flex items-center justify-between">
            <span className="text-[12.5px] font-medium text-[#55524a]">Company candidates</span>
            <span className="rounded-full bg-[#eef2df] px-2.5 py-0.5 text-[11px] font-semibold text-[#4b5a26]">
              Shared
            </span>
          </div>
          <p className="mt-3 font-serif-display text-[34px] leading-none text-[#1d1b15]">
            {cStats?.kpis.totalCandidates ?? 0}
          </p>
          <p className="mt-2 text-[12px] text-[#6b665b]">
            Your personal pipeline: {pStats?.kpis.totalCandidates ?? 0}
          </p>
        </div>

        <div className="rounded-[20px] border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-[0_10px_26px_rgba(29,27,21,0.04)]">
          <div className="flex items-center justify-between">
            <span className="text-[12.5px] font-medium text-[#55524a]">Company active roles</span>
            <Briefcase className="size-4 text-[#6f7c3d]" />
          </div>
          <p className="mt-3 font-serif-display text-[34px] leading-none text-[#1d1b15]">
            {cStats?.kpis.activeJobs ?? 0}
          </p>
          <p className="mt-2 text-[12px] text-[#6b665b]">
            Your personal roles: {pStats?.kpis.activeJobs ?? 0}
          </p>
        </div>

        <div className="rounded-[20px] border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-[0_10px_26px_rgba(29,27,21,0.04)]">
          <div className="flex items-center justify-between">
            <span className="text-[12.5px] font-medium text-[#55524a]">Company avg. match</span>
            <Target className="size-4 text-[#6f7c3d]" />
          </div>
          <p className="mt-3 font-serif-display text-[34px] leading-none text-[#1d1b15]">
            {cStats?.kpis.avgMatch ?? 0}%
          </p>
          <p className="mt-2 text-[12px] text-[#6b665b]">
            Your personal avg. match: {pStats?.kpis.avgMatch ?? 0}%
          </p>
        </div>

        <div className="rounded-[20px] border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-[0_10px_26px_rgba(29,27,21,0.04)]">
          <div className="flex items-center justify-between">
            <span className="text-[12.5px] font-medium text-[#55524a]">3-Tier Organization Team</span>
            <Users className="size-4 text-[#6f7c3d]" />
          </div>
          <p className="mt-3 font-serif-display text-[34px] leading-none text-[#1d1b15]">
            {comp?.hierarchy_counts.total_approved ?? 1}
          </p>
          <p className="mt-2 text-[12px] text-[#6b665b]">
            1 Owner · {comp?.hierarchy_counts.admins ?? 0} Admins · {comp?.hierarchy_counts.recruiters ?? 0} Recruiters
          </p>
        </div>
      </div>

      {/* Shared Company Charts */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)] lg:col-span-8">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="font-serif-display text-[20px] text-[#1d1b15]">
                Company-Wide Candidate Flow
              </h3>
              <p className="text-[12.5px] text-[#6b665b]">
                Aggregated applications & AI shortlists across all approved recruiters in {comp?.company_name}
              </p>
            </div>
            <span className="rounded-full border border-[#d8d5c4] bg-[#faf8ef] px-3 py-1 text-[11.5px] font-medium text-[#55524a]">
              {comp?.company_id}
            </span>
          </div>
          <AreaChart
            labels={flowLabels}
            series={[
              { name: "Company Applied", values: flowApplied, color: "#9c9787" },
              { name: "Company Shortlisted by AI", values: flowShortlisted, color: "#6f7c3d" },
            ]}
          />
        </div>

        <div className="rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)] lg:col-span-4">
          <h3 className="font-serif-display text-[20px] text-[#1d1b15]">Company Hiring Funnel</h3>
          <p className="mb-4 text-[12.5px] text-[#6b665b]">
            Organization-wide conversion across all stages
          </p>
          <FunnelBars data={funnelStages} />
        </div>
      </div>

      {/* Company Directory & Shared Requisitions */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)] lg:col-span-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="font-serif-display text-[19px] text-[#1d1b15]">
                Approved Company Members ({data?.members.length ?? 0})
              </h3>
              <p className="text-[12px] text-[#6b665b]">
                1 Sole Company Owner · Multiple Admins · Approved Recruiters
              </p>
            </div>
            {isOwnerOrAdmin && (
              <Link
                href="/dashboard/team"
                className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-[#6f7c3d] hover:underline"
              >
                Open Governance <ArrowUpRight className="size-3.5" />
              </Link>
            )}
          </div>
          <div className="divide-y divide-[#ece9dc]">
            {(data?.members ?? []).map((m) => (
              <div key={m.id} className="flex items-center justify-between py-3">
                <div>
                  <p className="text-[13.5px] font-semibold text-[#1d1b15]">{m.name}</p>
                  <p className="text-[12px] text-[#716d63]">
                    {m.email} · {m.designation}
                  </p>
                </div>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-[10.5px] font-bold uppercase tracking-wider",
                    m.org_role === "OWNER"
                      ? "bg-[#1c1a14] text-[#dde0b8]"
                      : m.org_role === "ADMIN"
                        ? "bg-[#eef2df] text-[#4b5a26] border border-[#c8d4a6]"
                        : "bg-[#f4f2ea] text-[#55524a]"
                  )}
                >
                  {m.org_role}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-[22px] border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_12px_30px_rgba(29,27,21,0.04)] lg:col-span-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="font-serif-display text-[19px] text-[#1d1b15]">
                Company Requisitions ({data?.company_jobs.length ?? 0})
              </h3>
              <p className="text-[12px] text-[#6b665b]">
                All roles published under {comp?.company_name} ({comp?.company_id})
              </p>
            </div>
            <Sparkles className="size-4 text-[#6f7c3d]" />
          </div>
          {(data?.company_jobs.length ?? 0) === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d9d5c3] bg-[#faf8ef] p-6 text-center text-[13px] text-[#716d63]">
              No company roles published yet. Click <strong>New job</strong> in the top bar to publish a role.
            </div>
          ) : (
            <div className="divide-y divide-[#ece9dc]">
              {(data?.company_jobs ?? []).slice(0, 6).map((j) => (
                <div key={j.id} className="flex items-center justify-between py-3">
                  <div>
                    <p className="text-[13.5px] font-semibold text-[#1d1b15]">{j.title}</p>
                    <p className="text-[12px] text-[#716d63]">
                      {j.dept} · {j.location} · {j.pipeline?.[0] ?? 0} applicants
                    </p>
                  </div>
                  <span className="rounded-full bg-[#eef2df] px-2.5 py-0.5 text-[11px] font-semibold text-[#4b5a26]">
                    {j.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
