"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Briefcase,
  Building2,
  CheckCircle2,
  Clock,
  FileText,
  Loader2,
  MapPin,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { EvalixLogo } from "@/components/landing/shared";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { uploadFileToServer, type UploadResult } from "@/lib/upload";

interface JobDetail {
  id: string;
  title: string;
  dept: string;
  location: string;
  type: string;
  companyId: string;
  companyName: string;
  description: string;
  requiredSkills: string[];
  minExperience?: number | null;
}

export default function ApplyPage({
  params,
}: {
  params: Promise<{ jobId: string }>;
}) {
  const { jobId } = use(params);
  const router = useRouter();

  const [job, setJob] = useState<JobDetail | null>(null);
  const [loadingJob, setLoadingJob] = useState(true);
  const [jobError, setJobError] = useState<string | null>(null);

  // Auth state
  const [currentUser, setCurrentUser] = useState<{
    id: string;
    email: string;
    name: string;
    role: string;
    resume_url?: string;
  } | null>(null);
  const [resumeOption, setResumeOption] = useState<"previous" | "new">("previous");

  // Form fields (for non-authenticated applicants)
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");

  // Resume upload state
  const [file, setFile] = useState<File | null>(null);
  const [uploadResult, setUploadResult] = useState<UploadResult | null>(null);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{
    type: "error" | "success";
    text: string;
  } | null>(null);

  // Fetch job & current session
  useEffect(() => {
    let cancelled = false;

    // Load job info
    apiFetch(`/api/v1/jobs/public/${jobId}`)
      .then(async (res) => {
        if (cancelled) return;
        if (res.ok) {
          const data = await res.json();
          setJob(data.job);
        } else {
          setJobError("This position is no longer accepting applications.");
        }
      })
      .catch(() => {
        if (!cancelled) setJobError("Could not load position details.");
      })
      .finally(() => {
        if (!cancelled) setLoadingJob(false);
      });

    // Check signed-in user
    apiFetch("/api/v1/auth/me")
      .then(async (res) => {
        if (cancelled || !res.ok) return;
        const data = await res.json();
        if (data?.user) setCurrentUser(data.user);
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [jobId]);

  // Handle resume file selection & upload
  const handleFileChange = async (selected: File) => {
    setFile(selected);
    setStatusMessage(null);
    setUploading(true);

    try {
      const result = await uploadFileToServer(selected, "resumes");
      setUploadResult(result);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Upload failed";
      setStatusMessage({ type: "error", text: msg });
      setFile(null);
      setUploadResult(null);
    } finally {
      setUploading(false);
    }
  };

  // Submit application
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!job) return;
    setStatusMessage(null);
    setSubmitting(true);

    try {
      if (currentUser?.role === "CANDIDATE") {
        const chosenResume =
          resumeOption === "new" || !currentUser.resume_url
            ? uploadResult?.fileUrl
            : currentUser.resume_url;
        if (!chosenResume) {
          setStatusMessage({
            type: "error",
            text: "Please select your previous resume or upload a new resume before submitting.",
          });
          setSubmitting(false);
          return;
        }
        // Authenticated candidate flow
        const res = await apiFetch("/api/v1/candidates/apply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ job_id: job.id, resume_url: chosenResume }),
        });

        if (res.ok) {
          setStatusMessage({
            type: "success",
            text: "Application submitted successfully! Redirecting to your portal...",
          });
          setTimeout(() => router.push("/portal"), 1200);
        } else {
          const p = await apiProblem(res, "Could not submit application.");
          setStatusMessage({ type: "error", text: p.message });
        }
      } else {
        // Self-registration + application flow
        if (!name.trim() || !email.trim() || !password) {
          setStatusMessage({
            type: "error",
            text: "Please enter your full name, email address, and a secure password.",
          });
          setSubmitting(false);
          return;
        }

        const regRes = await apiFetch("/api/v1/auth/register/candidate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: name.trim(),
            email: email.trim().toLowerCase(),
            phone: phone.trim() || undefined,
            password,
            resume_url: uploadResult?.fileUrl,
            resume_key: uploadResult?.objectKey,
          }),
        });

        if (!regRes.ok) {
          const p = await apiProblem(regRes, "Registration could not be completed.");
          setStatusMessage({ type: "error", text: p.message });
          setSubmitting(false);
          return;
        }

        // Auto-apply to this job now that candidate session cookie is active
        const applyRes = await apiFetch("/api/v1/candidates/apply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ job_id: job.id }),
        });

        if (applyRes.ok) {
          setStatusMessage({
            type: "success",
            text: "Application submitted and account created! Taking you to your portal...",
          });
          setTimeout(() => router.push("/portal"), 1200);
        } else {
          // Registered but apply had a warning (e.g. already applied)
          router.push("/portal");
        }
      }
    } catch {
      setStatusMessage({
        type: "error",
        text: "Network error occurred. Please verify your connection.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (loadingJob) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f4f2ea]">
        <div className="flex items-center gap-2 text-[14px] text-[#716d63]">
          <Loader2 className="size-5 animate-spin text-[#6f7c3d]" />
          Loading position details...
        </div>
      </div>
    );
  }

  if (jobError || !job) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#f4f2ea] px-6 text-center">
        <EvalixLogo />
        <h1 className="mt-6 font-serif-display text-[26px] text-[#1d1b15]">
          {jobError || "Position Not Available"}
        </h1>
        <p className="mt-2 text-[14px] text-[#716d63]">
          Please browse our current open listings on the careers page.
        </p>
        <Link
          href="/careers"
          className="mt-6 inline-flex h-10 items-center rounded-full bg-[#6f7c3d] px-6 text-[13px] font-medium text-white shadow-sm hover:bg-[#5a662f]"
        >
          View All Positions
        </Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#f4f2ea] text-[#1d1b15]">
      {/* Top Header */}
      <header className="border-b border-[#e5e2d2] bg-[#fffdf7]">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-6 py-4">
          <Link href="/" aria-label="EvalixAI home">
            <EvalixLogo />
          </Link>
          <div className="flex items-center gap-4">
            <Link
              href="/careers"
              className="text-[13px] font-medium text-[#716d63] hover:text-[#1d1b15]"
            >
              All Openings
            </Link>
            {currentUser ? (
              <Link
                href="/portal"
                className="text-[13px] font-semibold text-[#6f7c3d] hover:underline"
              >
                Go to Portal
              </Link>
            ) : (
              <Link
                href={`/login?next=/apply/${job.id}`}
                className="text-[13px] font-medium text-[#55524a] hover:text-[#1d1b15]"
              >
                Sign In
              </Link>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-4xl px-6 py-10">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-12">
          {/* Left Column: Job Details */}
          <div className="lg:col-span-7">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#d9d5c3] bg-[#faf8ef] px-3 py-1 text-[12px] font-semibold text-[#55524a]">
                <Building2 className="size-3.5 text-[#6f7c3d]" />
                {job.companyName}
              </span>
              <span className="rounded-full bg-[#eef0da] px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#6f7c3d]">
                {job.type}
              </span>
            </div>

            <h1 className="mt-3 font-serif-display text-[32px] leading-tight text-[#1d1b15] sm:text-[36px]">
              {job.title}
            </h1>

            <div className="mt-3 flex flex-wrap items-center gap-4 text-[13.5px] text-[#716d63]">
              <span className="flex items-center gap-1.5">
                <Briefcase className="size-4" />
                {job.dept}
              </span>
              <span className="flex items-center gap-1.5">
                <MapPin className="size-4" />
                {job.location}
              </span>
              {typeof job.minExperience === "number" && (
                <span className="flex items-center gap-1.5">
                  <Clock className="size-4" />
                  {job.minExperience}+ years exp
                </span>
              )}
            </div>

            {/* Required Skills */}
            {job.requiredSkills && job.requiredSkills.length > 0 && (
              <div className="mt-6">
                <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[#8a8578]">
                  Key Qualifications & Skills
                </h3>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {job.requiredSkills.map((sk) => (
                    <span
                      key={sk}
                      className="rounded-lg border border-[#e5e2d2] bg-[#fffdf7] px-2.5 py-1 text-[12.5px] font-medium text-[#55524a]"
                    >
                      {sk}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Description */}
            <div className="mt-8">
              <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[#8a8578]">
                About the Role
              </h3>
              <div className="prose prose-sm mt-3 text-[14px] leading-relaxed text-[#55524a]">
                {job.description ? (
                  <p className="whitespace-pre-line">{job.description}</p>
                ) : (
                  <p>
                    As a {job.title} at {job.companyName}, you will contribute to
                    core engineering initiatives, collaborate with cross-functional
                    teams, and drive modern development best practices.
                  </p>
                )}
              </div>
            </div>

            {/* Highlights */}
            <div className="mt-8 rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5">
              <div className="flex items-start gap-3">
                <Sparkles className="mt-0.5 size-5 shrink-0 text-[#6f7c3d]" />
                <div>
                  <h4 className="text-[14px] font-semibold text-[#1d1b15]">
                    Real-Time AI Pipeline
                  </h4>
                  <p className="mt-1 text-[13px] text-[#716d63]">
                    Your resume is parsed and evaluated instantaneously against
                    role requirements. You will immediately access your Candidate
                    Portal to track your progress, practice with Cindy AI, and
                    complete interactive rounds.
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Application Form */}
          <div className="lg:col-span-5">
            <div className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
              <h2 className="font-serif-display text-[22px] text-[#1d1b15]">
                {currentUser?.role === "CANDIDATE"
                  ? "Submit Your Application"
                  : "Apply for this Position"}
              </h2>
              <p className="mt-1 text-[13px] text-[#716d63]">
                {currentUser?.role === "CANDIDATE"
                  ? `Applying as ${currentUser.name} (${currentUser.email})`
                  : "Complete your profile and upload your resume."}
              </p>

              {statusMessage && (
                <div
                  className={`mt-4 flex items-start gap-2 rounded-xl p-3 text-[13px] ${
                    statusMessage.type === "success"
                      ? "border border-[#c2d699] bg-[#f4faec] text-[#4d5e23]"
                      : "border border-[#e8c9c0] bg-[#fdf5f3] text-[#a15b48]"
                  }`}
                >
                  {statusMessage.type === "success" ? (
                    <CheckCircle2 className="mt-0.5 size-4 shrink-0" />
                  ) : (
                    <AlertCircle className="mt-0.5 size-4 shrink-0" />
                  )}
                  <span>{statusMessage.text}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-6 flex flex-col gap-4">
                {/* When not signed in: collect applicant identity */}
                {currentUser?.role !== "CANDIDATE" && (
                  <>
                    <div>
                      <label
                        htmlFor="applicant-name"
                        className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]"
                      >
                        Full Name *
                      </label>
                      <input
                        id="applicant-name"
                        type="text"
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Ada Lovelace"
                        className="mt-1.5 h-11 w-full rounded-xl border border-[#e5e2d2] bg-[#faf8ef] px-3.5 text-[13.5px] text-[#1d1b15] placeholder-[#a8a497] focus:border-[#6f7c3d] focus:bg-white focus:outline-none"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="applicant-email"
                        className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]"
                      >
                        Email Address *
                      </label>
                      <input
                        id="applicant-email"
                        type="email"
                        required
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="ada@example.com"
                        className="mt-1.5 h-11 w-full rounded-xl border border-[#e5e2d2] bg-[#faf8ef] px-3.5 text-[13.5px] text-[#1d1b15] placeholder-[#a8a497] focus:border-[#6f7c3d] focus:bg-white focus:outline-none"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="applicant-phone"
                        className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]"
                      >
                        Phone Number
                      </label>
                      <input
                        id="applicant-phone"
                        type="tel"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="+1 (555) 000-0000"
                        className="mt-1.5 h-11 w-full rounded-xl border border-[#e5e2d2] bg-[#faf8ef] px-3.5 text-[13.5px] text-[#1d1b15] placeholder-[#a8a497] focus:border-[#6f7c3d] focus:bg-white focus:outline-none"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="applicant-password"
                        className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]"
                      >
                        Password (for your portal account) *
                      </label>
                      <input
                        id="applicant-password"
                        type="password"
                        required
                        minLength={8}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="At least 8 characters"
                        className="mt-1.5 h-11 w-full rounded-xl border border-[#e5e2d2] bg-[#faf8ef] px-3.5 text-[13.5px] text-[#1d1b15] placeholder-[#a8a497] focus:border-[#6f7c3d] focus:bg-white focus:outline-none"
                      />
                    </div>
                  </>
                )}

                {/* Resume Upload Zone */}
                <div>
                  <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
                    Resume / CV (Locked Once Submitted)
                  </label>
                  {currentUser?.role === "CANDIDATE" && currentUser.resume_url && (
                    <div className="mt-2 grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => setResumeOption("previous")}
                        className={`rounded-xl border px-3 py-2 text-left text-[12px] font-semibold ${
                          resumeOption === "previous"
                            ? "border-[#6f7c3d] bg-[#eef0da] text-[#454e1e]"
                            : "border-[#e5e2d2] bg-[#faf8ef] text-[#55524a]"
                        }`}
                      >
                        Use Previous Resume
                      </button>
                      <button
                        type="button"
                        onClick={() => setResumeOption("new")}
                        className={`rounded-xl border px-3 py-2 text-left text-[12px] font-semibold ${
                          resumeOption === "new"
                            ? "border-[#6f7c3d] bg-[#eef0da] text-[#454e1e]"
                            : "border-[#e5e2d2] bg-[#faf8ef] text-[#55524a]"
                        }`}
                      >
                        Upload New Resume
                      </button>
                    </div>
                  )}
                  <p className="mt-1 text-[11.5px] text-[#932724]">
                    Once submitted for the screening round, this application&apos;s resume cannot be changed.
                  </p>

                  {uploadResult ? (
                    <div className="mt-1.5 flex items-center justify-between rounded-xl border border-[#c2d699] bg-[#f4faec] p-3 text-[13px] text-[#4d5e23]">
                      <div className="flex items-center gap-2 truncate">
                        <FileText className="size-4 shrink-0 text-[#6f7c3d]" />
                        <span className="truncate font-medium">
                          {uploadResult.filename}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setFile(null);
                          setUploadResult(null);
                        }}
                        className="grid size-6 place-items-center rounded-full hover:bg-black/5"
                        aria-label="Remove uploaded resume"
                      >
                        <X className="size-3.5 text-[#55524a]" />
                      </button>
                    </div>
                  ) : (
                    <label className="mt-1.5 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#d9d5c3] bg-[#faf8ef] px-4 py-6 text-center transition-colors hover:border-[#6f7c3d] hover:bg-[#fffdf7]">
                      <input
                        type="file"
                        accept=".pdf,.docx,.doc,.txt,.md"
                        className="hidden"
                        disabled={uploading}
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) void handleFileChange(f);
                        }}
                      />
                      {uploading ? (
                        <div className="flex flex-col items-center gap-2 text-[#6f7c3d]">
                          <Loader2 className="size-6 animate-spin" />
                          <span className="text-[13px] font-medium">
                            Uploading to MinIO storage...
                          </span>
                        </div>
                      ) : (
                        <>
                          <UploadCloud className="size-7 text-[#8a8578]" />
                          <span className="mt-2 text-[13px] font-medium text-[#1d1b15]">
                            Click to upload or drag & drop
                          </span>
                          <span className="mt-0.5 text-[11.5px] text-[#8a8578]">
                            PDF, DOCX, DOC up to 10MB
                          </span>
                        </>
                      )}
                    </label>
                  )}
                </div>

                {/* Submit CTA */}
                <button
                  type="submit"
                  disabled={submitting || uploading}
                  className="mt-3 inline-flex h-12 w-full items-center justify-center gap-2 rounded-2xl bg-[#6f7c3d] text-[14px] font-semibold text-white shadow-sm transition-all hover:bg-[#5a662f] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submitting ? (
                    <>
                      <Loader2 className="size-4 animate-spin" />
                      Submitting Application...
                    </>
                  ) : (
                    "Submit Application"
                  )}
                </button>

                <p className="text-center text-[12px] text-[#8a8578]">
                  By submitting, you agree to our{" "}
                  <Link href="/terms" className="underline hover:text-[#1d1b15]">
                    Terms
                  </Link>{" "}
                  and{" "}
                  <Link href="/privacy" className="underline hover:text-[#1d1b15]">
                    Privacy Policy
                  </Link>
                  .
                </p>
              </form>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
