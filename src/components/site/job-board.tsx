"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Briefcase, Loader2, MapPin } from "lucide-react";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { useLive } from "@/lib/live";

interface OpenJob {
  id: string;
  title: string;
  dept: string;
  location: string;
  type: string;
  description: string;
  requiredSkills: string[];
  minExperience?: number | null;
}

/** Open positions straight from the server. Applying needs a candidate account. */
export function JobBoard({ canApply, onApplied }: { canApply: boolean; onApplied?: () => void }) {
  const [jobs, setJobs] = useState<OpenJob[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [applied, setApplied] = useState<Record<string, boolean>>({});
  const [notice, setNotice] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/jobs/public");
      if (res.ok) {
        setJobs((await res.json()).jobs ?? []);
        setError(null);
      }
    } catch {
      setError("Open positions could not be loaded. Please try again shortly.");
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => void loadJobs());
  }, [loadJobs]);

  useLive((type) => {
    if (type === "job:created" || type === "job:updated" || type === "job:deleted") {
      void loadJobs();
    }
  });

  const apply = async (id: string) => {
    setBusy(id);
    setNotice(null);
    try {
      const res = await apiFetch("/api/v1/candidates/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: id }),
      });
      if (res.ok) {
        setApplied((p) => ({ ...p, [id]: true }));
        setNotice("Your application was submitted.");
        onApplied?.();
      } else {
        const p = await apiProblem(res, "Your application could not be submitted.");
        if (p.code === "DUPLICATE_APPLICATION") setApplied((prev) => ({ ...prev, [id]: true }));
        setNotice(p.message);
      }
    } catch {
      setNotice("The server could not be reached.");
    } finally {
      setBusy(null);
    }
  };

  if (error) return <p className="text-[14px] text-[#a15b48]">{error}</p>;
  if (!jobs) {
    return (
      <div className="flex items-center gap-2 text-[14px] text-[#716d63]">
        <Loader2 className="size-4 animate-spin" aria-hidden /> Loading open positions
      </div>
    );
  }
  if (jobs.length === 0) {
    return <p className="text-[14px] text-[#716d63]">There are no open positions at the moment. Please check back soon.</p>;
  }

  return (
    <div className="flex flex-col gap-4">
      {notice && (
        <p role="status" className="rounded-xl border border-[#d3d8ae] bg-[#eef0da] px-4 py-2.5 text-[13px] text-[#3f4821]">
          {notice}
        </p>
      )}
      {jobs.map((job) => (
        <article key={job.id} className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-serif-display text-[19px] text-[#1d1b15]">{job.title}</h3>
              <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-[#716d63]">
                <span className="inline-flex items-center gap-1">
                  <Briefcase className="size-3.5" aria-hidden /> {job.dept} - {job.type}
                </span>
                <span className="inline-flex items-center gap-1">
                  <MapPin className="size-3.5" aria-hidden /> {job.location}
                </span>
                {job.minExperience ? <span>{job.minExperience}+ years</span> : null}
              </p>
            </div>
            {canApply ? (
              <button
                type="button"
                disabled={busy === job.id || applied[job.id]}
                onClick={() => apply(job.id)}
                className="inline-flex h-10 items-center gap-2 rounded-full bg-[#6f7c3d] px-5 text-[13px] font-semibold text-white transition-colors hover:bg-[#5a662f] disabled:opacity-60"
              >
                {busy === job.id && <Loader2 className="size-4 animate-spin" aria-hidden />}
                {applied[job.id] ? "Applied" : "Apply"}
              </button>
            ) : (
              <Link
                href={`/signup?next=${encodeURIComponent("/careers")}`}
                className="inline-flex h-10 items-center gap-2 rounded-full border border-[#e5e2d2] px-5 text-[13px] font-semibold text-[#1d1b15] hover:bg-[#faf8ef]"
              >
                Sign in to apply <ArrowRight className="size-4" aria-hidden />
              </Link>
            )}
          </div>
          {job.description && <p className="mt-3 line-clamp-3 text-[13.5px] leading-relaxed text-[#55524a]">{job.description}</p>}
          {job.requiredSkills.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {job.requiredSkills.map((s) => (
                <span key={s} className="rounded-full border border-[#e5e2d2] bg-[#faf8ef] px-2.5 py-0.5 text-[11.5px] font-medium text-[#454e1e]">
                  {s}
                </span>
              ))}
            </div>
          )}
        </article>
      ))}
    </div>
  );
}
