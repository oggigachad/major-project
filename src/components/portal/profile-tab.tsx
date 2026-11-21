"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal — Profile & Resume Tab                             */
/* ------------------------------------------------------------------ */

import { useState, useRef, useEffect } from "react";
import {
  User,
  Mail,
  Phone,
  MapPin,
  FileText,
  Upload,
  Check,
  Plus,
  X,
  Loader2,
  ExternalLink,
  Award,
  BookOpen,
  Briefcase,
} from "lucide-react";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { PortalProfile } from "./types";

export function ProfileTab({
  profile,
  onSaved,
}: {
  profile: PortalProfile | null;
  onSaved: () => void;
}) {
  const candidate = profile?.candidate;
  const user = profile?.user;

  // Initial values derived from candidate or user record
  const [name, setName] = useState(candidate?.name || user?.name || "");
  const [email] = useState(candidate?.email || user?.email || "");
  const [phone, setPhone] = useState(candidate?.phone || user?.phone || "");
  const [location, setLocation] = useState(candidate?.location || user?.location || "");
  const [education, setEducation] = useState(user?.education || "");
  const [experience, setExperience] = useState(user?.experience || candidate?.summary || "");
  const [resumeUrl, setResumeUrl] = useState(candidate?.resumeUrl || user?.resume_url || "");

  // Skills tag array
  const initialSkills = Array.from(
    new Set([
      ...(candidate?.matched || []),
      ...(user?.skills ? user.skills.split(",").map((s) => s.trim()) : []),
    ])
  ).filter(Boolean);

  const [skills, setSkills] = useState<string[]>(initialSkills);
  const [newSkillInput, setNewSkillInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [uploadingResume, setUploadingResume] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleAddSkill = () => {
    const trimmed = newSkillInput.trim();
    if (trimmed && !skills.some((s) => s.toLowerCase() === trimmed.toLowerCase())) {
      setSkills((prev) => [...prev, trimmed]);
      setNewSkillInput("");
    }
  };

  const handleRemoveSkill = (skillToRemove: string) => {
    setSkills((prev) => prev.filter((s) => s !== skillToRemove));
  };

  const handleResumeUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploadingResume(true);
    setFeedback(null);

    try {
      const { uploadFileToServer } = await import("@/lib/upload");
      const result = await uploadFileToServer(file, "resumes");
      setResumeUrl(result.fileUrl);

      // Auto-save resume URL to profile to immediately trigger automated AI screening
      const patchRes = await apiFetch("/api/v1/candidates/profile/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim() || undefined,
          phone: phone.trim() || undefined,
          location: location.trim() || undefined,
          skills: skills.join(", "),
          resume_url: result.fileUrl,
        }),
      });

      if (!patchRes.ok) {
        throw new Error((await apiProblem(patchRes, "Resume update failed.")).message);
      }

      const patchData = await patchRes.json().catch(() => ({}));
      if (patchData.candidate?.stage === "rejected") {
        setFeedback({
          type: "error",
          message:
            patchData.candidate?.summary ||
            "The uploaded document does not appear to be a valid candidate resume and was rejected.",
        });
      } else {
        setFeedback({
          type: "success",
          message:
            "Resume uploaded & screened in real time! Check your overview tab for the updated score.",
        });
      }
      onSaved();
    } catch (err: any) {
      setFeedback({
        type: "error",
        message: err?.message || "Resume upload failed. Please try again.",
      });
    } finally {
      setUploadingResume(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);

    try {
      const res = await apiFetch("/api/v1/candidates/profile/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          phone: phone.trim(),
          location: location.trim(),
          skills: skills.join(", "),
          experience: experience.trim(),
          education: education.trim(),
          resume_url: resumeUrl || undefined,
        }),
      });

      if (!res.ok) {
        throw new Error((await apiProblem(res, "Failed to update profile.")).message);
      }

      setFeedback({
        type: "success",
        message: "Your profile has been updated and synchronized with the recruitment team.",
      });
      onSaved();
    } catch (err: any) {
      setFeedback({
        type: "error",
        message: err?.message || "Could not save profile changes.",
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="flex flex-col gap-8">
      {/* Feedback banner */}
      {feedback && (
        <div
          role="status"
          className={cn(
            "rounded-2xl p-4 text-[13.5px] font-medium transition-all",
            feedback.type === "success"
              ? "border border-[#dde0b8] bg-[#eef0da] text-[#454e1e]"
              : "border border-[#f5c7c5] bg-[#fff5f5] text-[#932724]"
          )}
        >
          {feedback.message}
        </div>
      )}

      {/* Personal Contact Details */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
          Personal Information
        </h2>
        <p className="mt-1 text-[13.5px] text-[#8a8578]">
          Recruiters use these details for communication, invitation links, and scheduling.
        </p>

        <div className="mt-6 grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div>
            <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Full Name
            </label>
            <div className="relative mt-2">
              <User className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#8a8578]" />
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="h-10 w-full rounded-full border border-[#e5e2d2] bg-[#faf8ef] pl-10 pr-4 text-[13.5px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d]"
              />
            </div>
          </div>

          <div>
            <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Email Address
            </label>
            <div className="relative mt-2">
              <Mail className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#8a8578]" />
              <input
                type="email"
                disabled
                value={email}
                title="Email is bound to your account login"
                className="h-10 w-full rounded-full border border-[#e5e2d2] bg-[#eeece1] pl-10 pr-4 text-[13.5px] text-[#716d63] cursor-not-allowed"
              />
            </div>
          </div>

          <div>
            <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Phone Number
            </label>
            <div className="relative mt-2">
              <Phone className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#8a8578]" />
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+1 (555) 000-0000"
                className="h-10 w-full rounded-full border border-[#e5e2d2] bg-[#faf8ef] pl-10 pr-4 text-[13.5px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d]"
              />
            </div>
          </div>

          <div>
            <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Location
            </label>
            <div className="relative mt-2">
              <MapPin className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#8a8578]" />
              <input
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="City, State / Country"
                className="h-10 w-full rounded-full border border-[#e5e2d2] bg-[#faf8ef] pl-10 pr-4 text-[13.5px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d]"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Skills Management */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
          Verified Technical Skills
        </h2>
        <p className="mt-1 text-[13.5px] text-[#8a8578]">
          Add skills and frameworks that match your technical expertise. These power your profile match percentage.
        </p>

        {/* Existing tags */}
        <div className="mt-5 flex flex-wrap gap-2">
          {skills.map((skill) => (
            <span
              key={skill}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#d3d8ae] bg-[#eef0da] py-1 pl-3 pr-2 text-[12.5px] font-medium text-[#454e1e]"
            >
              <span>{skill}</span>
              <button
                type="button"
                onClick={() => handleRemoveSkill(skill)}
                aria-label={`Remove skill ${skill}`}
                className="grid size-4 place-items-center rounded-full text-[#454e1e] hover:bg-black/10"
              >
                <X className="size-3" />
              </button>
            </span>
          ))}
          {skills.length === 0 && (
            <p className="text-[13px] text-[#8a8578]">No skills added yet. Type below to add skills.</p>
          )}
        </div>

        {/* Add skill input */}
        <div className="mt-4 flex max-w-md items-center gap-2">
          <input
            type="text"
            value={newSkillInput}
            onChange={(e) => setNewSkillInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                handleAddSkill();
              }
            }}
            placeholder="Add skill (e.g. Next.js, Docker, PyTorch)..."
            className="h-9 flex-1 rounded-full border border-[#e5e2d2] bg-[#faf8ef] px-4 text-[13px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none"
          />
          <button
            type="button"
            onClick={handleAddSkill}
            className="inline-flex h-9 items-center gap-1 rounded-full bg-[#f4f2ea] px-3.5 text-[12px] font-semibold text-[#55524a] hover:bg-[#e8e6d9]"
          >
            <Plus className="size-3.5" /> Add
          </button>
        </div>
      </section>

      {/* Qualifications & Experience */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
          Education & Background
        </h2>
        <p className="mt-1 text-[13.5px] text-[#8a8578]">
          Summarize your degrees, universities, internships, and work history.
        </p>

        <div className="mt-6 flex flex-col gap-5">
          <div>
            <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Education Details
            </label>
            <textarea
              rows={3}
              value={education}
              onChange={(e) => setEducation(e.target.value)}
              placeholder="e.g. B.S. in Computer Science, Stanford University (2020 - 2024)"
              className="mt-2 w-full rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-[13.5px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d]"
            />
          </div>

          <div>
            <label className="block text-[12px] font-semibold uppercase tracking-wider text-[#55524a]">
              Experience & Projects Summary
            </label>
            <textarea
              rows={4}
              value={experience}
              onChange={(e) => setExperience(e.target.value)}
              placeholder="e.g. 2 years software engineering internship focusing on backend API architecture, database optimization, and cloud services."
              className="mt-2 w-full rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-4 text-[13.5px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d]"
            />
          </div>
        </div>
      </section>

      {/* Resume Section */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
          Curriculum Vitae (Resume)
        </h2>
        <p className="mt-1 text-[13.5px] text-[#8a8578]">
          Your default profile resume is stored in object storage. Note: once a resume is submitted for an active job application, that application&apos;s resume is permanently locked and will not change even if you upload a new default resume here.
        </p>
        {candidate?.resumeUrl && (
          <div className="mt-3 rounded-xl border border-[#d6e0aa] bg-[#eef3db] px-4 py-2.5 text-[12.5px] font-medium text-[#454e1e]">
            Active Application ({candidate.role}): Your submitted resume for this application is permanently locked for the screening round.
          </div>
        )}

        <div className="mt-5 flex flex-col items-start justify-between gap-4 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] p-5 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-[#eeece1] text-[#6f7c3d]">
              <FileText className="size-5" />
            </span>
            <div>
              <p className="font-medium text-[14px] text-[#1d1b15]">
                {resumeUrl ? "Resume Attached" : "No resume on file"}
              </p>
              <p className="text-[12px] text-[#8a8578]">
                {resumeUrl ? "Stored in MinIO/S3 object storage" : "Upload a PDF or DOCX file (max 10MB)"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {resumeUrl && (
              <a
                href={resumeUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#e5e2d2] bg-white px-4 text-[12px] font-medium text-[#55524a] hover:bg-[#faf8ef]"
              >
                View Document <ExternalLink className="size-3.5" />
              </a>
            )}

            <input
              type="file"
              ref={fileInputRef}
              onChange={handleResumeUpload}
              accept=".pdf,.doc,.docx"
              className="hidden"
            />

            <button
              type="button"
              disabled={uploadingResume}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex h-9 items-center gap-1.5 rounded-full bg-[#f4f2ea] px-4 text-[12px] font-semibold text-[#55524a] hover:bg-[#e8e6d9] disabled:opacity-60"
            >
              {uploadingResume ? (
                <>
                  <Loader2 className="size-3.5 animate-spin" /> Uploading...
                </>
              ) : (
                <>
                  <Upload className="size-3.5" /> {resumeUrl ? "Replace Resume" : "Upload Resume"}
                </>
              )}
            </button>
          </div>
        </div>
      </section>

      {/* Save Button */}
      <div className="flex justify-end pt-2">
        <button
          type="submit"
          disabled={saving}
          className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-8 text-[13.5px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f] disabled:opacity-60"
        >
          {saving ? (
            <>
              <Loader2 className="size-4 animate-spin" /> Saving Changes...
            </>
          ) : (
            <>
              <Check className="size-4" /> Save Profile Changes
            </>
          )}
        </button>
      </div>
    </form>
  );
}
