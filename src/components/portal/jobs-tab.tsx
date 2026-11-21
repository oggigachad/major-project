"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal — Explore Jobs Tab                                 */
/* ------------------------------------------------------------------ */

import { useCallback, useEffect, useState } from "react";
import {
  Briefcase,
  MapPin,
  Search,
  CheckCircle2,
  ArrowRight,
  Clock,
  Loader2,
  AlertCircle,
  Building2,
} from "lucide-react";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { useLive } from "@/lib/live";
import { cn } from "@/lib/utils";
import type { PortalProfile, PortalTab } from "./types";

interface OpenJob {
  id: string;
  title: string;
  dept: string;
  location: string;
  type: string;
  companyId?: string;
  companyName?: string;
  companyLogoUrl?: string;
  description: string;
  requiredSkills: string[];
  minExperience?: number | null;
}

export function JobsTab({
  profile,
  onTabChange,
  onApplied,
}: {
  profile: PortalProfile | null;
  onTabChange: (tab: PortalTab) => void;
  onApplied: () => void;
}) {
  const [jobs, setJobs] = useState<OpenJob[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [deptFilter, setDeptFilter] = useState("all");
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [applyModalJob, setApplyModalJob] = useState<OpenJob | null>(null);
  const [resumeChoice, setResumeChoice] = useState<"previous" | "new">("previous");
  const [newResumeUrl, setNewResumeUrl] = useState<string>("");
  const [uploadingResume, setUploadingResume] = useState(false);

  const candidate = profile?.candidate;
  const previousResumeUrl = profile?.user?.resume_url || candidate?.resumeUrl || "";

  const fetchJobs = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const res = await apiFetch("/api/v1/jobs/public");
      if (!res.ok) throw new Error((await apiProblem(res)).message);
      const data = await res.json();
      setJobs(data.jobs ?? []);
      setError(null);
    } catch (err: any) {
      setError(err?.message || "Failed to load open positions.");
    } finally {
      if (!quiet) setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => void fetchJobs());
  }, [fetchJobs]);

  useLive((type) => {
    if (type === "job:created" || type === "job:updated" || type === "job:deleted") {
      void fetchJobs(true);
    }
  });

  const openApplyModal = (job: OpenJob) => {
    setApplyModalJob(job);
    setResumeChoice(previousResumeUrl ? "previous" : "new");
    setNewResumeUrl("");
  };

  const handleModalFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setUploadingResume(true);
    setNotice(null);
    try {
      const { uploadFileToServer } = await import("@/lib/upload");
      const res = await uploadFileToServer(f, "resumes");
      setNewResumeUrl(res.fileUrl);
      setResumeChoice("new");
    } catch (err: any) {
      setNotice(err?.message || "Resume upload failed.");
    } finally {
      setUploadingResume(false);
    }
  };

  const handleApply = async (jobId: string, chosenResumeUrl?: string) => {
    const finalResume =
      chosenResumeUrl !== undefined
        ? chosenResumeUrl
        : resumeChoice === "new"
          ? newResumeUrl
          : previousResumeUrl;
    if (!finalResume) {
      setNotice("Please select your previously uploaded resume or upload a new resume before submitting.");
      return;
    }
    setBusyJobId(jobId);
    setNotice(null);
    try {
      const res = await apiFetch("/api/v1/candidates/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: jobId, resume_url: finalResume }),
      });
      if (res.ok) {
        setApplyModalJob(null);
        setNotice("Your application & resume have been permanently submitted for AI screening!");
        onApplied();
        setTimeout(() => onTabChange("overview"), 1000);
      } else {
        const p = await apiProblem(res, "Could not submit application.");
        setNotice(p.message);
      }
    } catch {
      setNotice("Server could not be reached. Please try again.");
    } finally {
      setBusyJobId(null);
    }
  };

  const departments = Array.from(new Set((jobs || []).map((j) => j.dept).filter(Boolean)));

  const filteredJobs = (jobs || []).filter((job) => {
    const matchesQuery =
      query.trim() === "" ||
      job.title.toLowerCase().includes(query.toLowerCase()) ||
      job.dept.toLowerCase().includes(query.toLowerCase()) ||
      (job.requiredSkills || []).some((s) => s.toLowerCase().includes(query.toLowerCase()));
    const matchesDept = deptFilter === "all" || job.dept.toLowerCase() === deptFilter.toLowerCase();
    return matchesQuery && matchesDept;
  });

  return (
    <div className="flex flex-col gap-6">
      {/* Notice Alert */}
      {notice && (
        <div className="rounded-2xl border border-[#dde0b8] bg-[#eef0da] p-4 text-[13.5px] font-medium text-[#454e1e]">
          {notice}
        </div>
      )}

      {/* Header & Search Bar */}
      <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
          Explore Active Opportunities
        </h2>
        <p className="mt-1 text-[13.5px] text-[#8a8578]">
          Find positions tailored to your skill set and submit applications with instant recruiter synchronization.
        </p>

        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#8a8578]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by role, department or skills (e.g. Python, React)..."
              className="h-10 w-full rounded-full border border-[#e5e2d2] bg-[#faf8ef] pl-10 pr-4 text-[13px] text-[#1d1b15] placeholder-[#8a8578] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d]"
            />
          </div>

          <select
            value={deptFilter}
            onChange={(e) => setDeptFilter(e.target.value)}
            className="h-10 rounded-full border border-[#e5e2d2] bg-[#faf8ef] px-4 text-[13px] text-[#55524a] focus:border-[#6f7c3d] focus:outline-none"
          >
            <option value="all">All Departments</option>
            {departments.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Job Listings */}
      {loading ? (
        <div className="flex flex-col items-center justify-center py-16 text-center">
          <Loader2 className="size-8 animate-spin text-[#6f7c3d]" />
          <p className="mt-3 text-[14px] text-[#55524a]">Loading open positions...</p>
        </div>
      ) : error ? (
        <div className="rounded-2xl border border-[#f2e2da] bg-[#fbf4f1] p-6 text-center text-[#a15b48]">
          <AlertCircle className="mx-auto size-7" />
          <p className="mt-2 text-[14px] font-medium">{error}</p>
        </div>
      ) : filteredJobs.length === 0 ? (
        <div className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-8 text-center text-[#8a8578]">
          <Briefcase className="mx-auto size-8 text-[#8a8578]" />
          <p className="mt-2 text-[14px]">No positions found matching your filter criteria.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {filteredJobs.map((job) => {
            const isCurrentJob =
              candidate &&
              (candidate.role.toLowerCase() === job.title.toLowerCase() ||
                (candidate as any).jobId === job.id);

            return (
              <article
                key={job.id}
                className={cn(
                  "flex flex-col justify-between gap-4 rounded-3xl border p-6 transition-all sm:flex-row sm:items-center sm:p-7",
                  isCurrentJob
                    ? "border-[#6f7c3d] bg-white shadow-md ring-2 ring-[#dde0b8]/40"
                    : "border-[#e5e2d2] bg-[#fffdf7] hover:border-[#cfcbb8]"
                )}
              >
                <div className="flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-serif-display text-[19px] font-semibold text-[#1d1b15]">
                      {job.title}
                    </h3>
                    {job.companyName && (
                      <span className="inline-flex items-center gap-1.5 rounded-md bg-[#eeece1] px-2.5 py-0.5 text-[11px] font-semibold text-[#454e1e]">
                        {job.companyLogoUrl && (
                          <img
                            src={job.companyLogoUrl}
                            alt={job.companyName}
                            className="size-4 rounded object-contain"
                          />
                        )}
                        {job.companyName}
                        {job.companyId && (
                          <span className="font-mono text-[9.5px] text-[#6b5d21]">({job.companyId})</span>
                        )}
                      </span>
                    )}
                    {isCurrentJob && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#dde0b8] px-2.5 py-0.5 text-[11px] font-semibold text-[#454e1e]">
                        <CheckCircle2 className="size-3" /> Current Application
                      </span>
                    )}
                  </div>

                  <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-[#55524a]">
                    <span className="flex items-center gap-1">
                      <Building2 className="size-3.5 text-[#8a8578]" /> {job.dept}
                    </span>
                    <span className="flex items-center gap-1">
                      <MapPin className="size-3.5 text-[#8a8578]" /> {job.location}
                    </span>
                    <span className="flex items-center gap-1">
                      <Clock className="size-3.5 text-[#8a8578]" /> {job.type}
                    </span>
                    {job.minExperience ? (
                      <span>{job.minExperience}+ years exp.</span>
                    ) : null}
                  </div>

                  {job.description && (
                    <p className="mt-2 text-[13px] leading-relaxed text-[#55524a] line-clamp-2">
                      {job.description}
                    </p>
                  )}

                  {job.requiredSkills && job.requiredSkills.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {job.requiredSkills.map((s) => (
                        <span
                          key={s}
                          className="rounded-full border border-[#e5e2d2] bg-[#faf8ef] px-2.5 py-0.5 text-[11px] font-medium text-[#454e1e]"
                        >
                          {s}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="shrink-0 pt-2 sm:pt-0">
                  {isCurrentJob ? (
                    <button
                      type="button"
                      onClick={() => onTabChange("overview")}
                      className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#6f7c3d] bg-[#f4f2ea] px-4 text-[12.5px] font-semibold text-[#454e1e] hover:bg-[#e8e6d9]"
                    >
                      View Status <ArrowRight className="size-3.5" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busyJobId === job.id}
                      onClick={() => openApplyModal(job)}
                      className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[#6f7c3d] px-5 text-[12.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f] disabled:opacity-60"
                    >
                      {busyJobId === job.id ? (
                        <>
                          <Loader2 className="size-3.5 animate-spin" /> Submitting...
                        </>
                      ) : (
                        <>
                          Apply Now <ArrowRight className="size-3.5" />
                        </>
                      )}
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Resume Selection Modal before Resume Screening Round */}
      {applyModalJob && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4"
          role="dialog"
          aria-modal="true"
          onClick={() => setApplyModalJob(null)}
        >
          <div
            className="w-full max-w-lg rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-2xl sm:p-7"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
              Select Resume for {applyModalJob.title}
            </h3>
            <p className="mt-1 text-[13px] leading-relaxed text-[#55524a]">
              Choose whether to use your previously uploaded resume or upload a new resume before entering the AI Resume Screening round.{" "}
              <strong className="text-[#932724]">
                Once submitted, your resume for this application is permanently locked and cannot be changed.
              </strong>
            </p>

            <div className="mt-5 space-y-3">
              {previousResumeUrl && (
                <label
                  className={cn(
                    "flex cursor-pointer items-start gap-3 rounded-2xl border p-4 transition-colors",
                    resumeChoice === "previous"
                      ? "border-[#6f7c3d] bg-[#eef0da]/70"
                      : "border-[#e5e2d2] bg-[#faf8ef]"
                  )}
                >
                  <input
                    type="radio"
                    name="resume_choice"
                    checked={resumeChoice === "previous"}
                    onChange={() => setResumeChoice("previous")}
                    className="mt-1 size-4 accent-[#6f7c3d]"
                  />
                  <div className="flex-1 text-[13px]">
                    <span className="font-semibold text-[#1d1b15]">Use my previously uploaded resume</span>
                    <p className="mt-0.5 text-[12px] text-[#55524a]">
                      Submit your existing profile CV stored in object storage.
                    </p>
                    <a
                      href={previousResumeUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 inline-block text-[12px] font-semibold text-[#6f7c3d] underline"
                    >
                      Preview previous resume
                    </a>
                  </div>
                </label>
              )}

              <label
                className={cn(
                  "flex cursor-pointer items-start gap-3 rounded-2xl border p-4 transition-colors",
                  resumeChoice === "new"
                    ? "border-[#6f7c3d] bg-[#eef0da]/70"
                    : "border-[#e5e2d2] bg-[#faf8ef]"
                )}
              >
                <input
                  type="radio"
                  name="resume_choice"
                  checked={resumeChoice === "new"}
                  onChange={() => setResumeChoice("new")}
                  className="mt-1 size-4 accent-[#6f7c3d]"
                />
                <div className="flex-1 text-[13px]">
                  <span className="font-semibold text-[#1d1b15]">Upload a new resume for this role</span>
                  <p className="mt-0.5 text-[12px] text-[#55524a]">
                    Upload a tailored PDF or DOCX resume (max 10MB).
                  </p>
                  <input
                    type="file"
                    accept=".pdf,.doc,.docx"
                    disabled={uploadingResume}
                    onChange={handleModalFileUpload}
                    className="mt-2 block w-full text-[12px] text-[#55524a] file:mr-3 file:rounded-full file:border-0 file:bg-[#6f7c3d] file:px-3.5 file:py-1.5 file:text-[12px] file:font-semibold file:text-white hover:file:bg-[#5a662f]"
                  />
                  {uploadingResume && (
                    <span className="mt-1.5 inline-flex items-center gap-1.5 text-[12px] text-[#6f7c3d]">
                      <Loader2 className="size-3.5 animate-spin" /> Uploading to MinIO…
                    </span>
                  )}
                  {newResumeUrl && !uploadingResume && (
                    <span className="mt-1.5 inline-flex items-center gap-1 text-[12px] font-semibold text-[#454e1e]">
                      <CheckCircle2 className="size-3.5" /> New resume uploaded and ready
                    </span>
                  )}
                </div>
              </label>
            </div>

            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setApplyModalJob(null)}
                className="rounded-full border border-[#e5e2d2] px-4 py-2 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={
                  busyJobId === applyModalJob.id ||
                  uploadingResume ||
                  (resumeChoice === "previous" ? !previousResumeUrl : !newResumeUrl)
                }
                onClick={() => handleApply(applyModalJob.id)}
                className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-6 py-2 text-[13px] font-semibold text-white hover:bg-[#5a662f] disabled:opacity-50"
              >
                {busyJobId === applyModalJob.id ? (
                  <>
                    <Loader2 className="size-3.5 animate-spin" /> Submitting…
                  </>
                ) : (
                  <>Lock Resume & Submit Application</>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

