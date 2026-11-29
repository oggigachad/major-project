"use client";

/* ------------------------------------------------------------------ */
/* Settings                                                            */
/* Only preferences that change behaviour are listed here.            */
/* ------------------------------------------------------------------ */

import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, Building, CheckCircle2, Image as ImageIcon, Loader2, RotateCcw, Save, Settings as SettingsIcon, Sliders, Trash2, Upload, Video } from "lucide-react";
import { cn } from "@/lib/utils";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { useDashboard } from "./context";
import { DeleteAccountCard } from "./delete-account";

interface WorkspaceSettings {
  organization_name: string;
  company_logo_url?: string;
  screening_threshold: number;
  interview_depth: "standard" | "deep" | "comprehensive";
  interview_modality: "text" | "audio" | "video";
  interview_share_feedback: boolean;
  notifications_email: boolean;
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={cn("relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors", checked ? "bg-[#6f7c3d]" : "bg-[#d4d0c5]")}
    >
      <span className={cn("pointer-events-none inline-block size-5 rounded-full bg-white shadow-sm transition", checked ? "translate-x-5" : "translate-x-0")} />
    </button>
  );
}

const selectCls =
  "mt-1.5 w-full rounded-xl border border-[#e5e2d2] bg-white px-3.5 py-2 text-[13.5px] text-[#1d1b15] focus:border-[#6f7c3d] focus:outline-none";

export function Settings() {
  const { toast, user, updateUser } = useDashboard();
  const [settings, setSettings] = useState<WorkspaceSettings | null>(null);
  const [defaults, setDefaults] = useState<WorkspaceSettings | null>(null);
  const [emailDelivery, setEmailDelivery] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uploadingLogo, setUploadingLogo] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleLogoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingLogo(true);
    try {
      const { uploadFileToServer } = await import("@/lib/upload");
      const result = await uploadFileToServer(file, "logos");
      const updated = { ...settings!, company_logo_url: result.fileUrl };
      setSettings(updated);
      updateUser?.({ company_logo_url: result.fileUrl });
      await save(updated, "Company logo uploaded and updated.");
    } catch (err: any) {
      toast(err.message || "Logo upload failed.", { tone: "error" });
    } finally {
      setUploadingLogo(false);
    }
  };

  const load = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/settings");
      if (!res.ok) throw new Error((await apiProblem(res, "Settings could not be loaded.")).message);
      const data = await res.json();
      setSettings(data.settings);
      setDefaults(data.defaults);
      setEmailDelivery(Boolean(data.email_delivery));
      setLoadError(null);
    } catch (err: any) {
      setLoadError(err?.message || "Settings could not be loaded.");
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => void load());
  }, [load]);

  const save = async (values: WorkspaceSettings, message: string) => {
    setSaving(true);
    try {
      const res = await apiFetch("/api/v1/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(values),
      });
      if (res.ok) {
        const data = await res.json();
        setSettings(data.settings);
        if (data.settings?.organization_name) {
          updateUser?.({
            company_name: data.settings.organization_name,
            company_logo_url: data.settings.company_logo_url,
          });
        }
        toast(message, { tone: "success" });
      } else toast((await apiProblem(res, "Settings could not be saved.")).message, { tone: "error" });
    } catch {
      toast("The server could not be reached.", { tone: "error" });
    } finally {
      setSaving(false);
    }
  };

  if (loadError) {
    return (
      <div className="max-w-xl rounded-2xl border border-[#f2e2da] bg-[#fbf4f1] p-6 text-[#a15b48]">
        <p className="text-[14px]">{loadError}</p>
        <button type="button" onClick={() => void load()} className="mt-3 rounded-full bg-[#6f7c3d] px-4 py-1.5 text-[12px] font-semibold text-white">
          Try again
        </button>
      </div>
    );
  }
  if (!settings || !defaults) {
    return (
      <div className="flex items-center gap-2 text-[14px] text-[#716d63]">
        <Loader2 className="size-4 animate-spin" aria-hidden /> Loading settings
      </div>
    );
  }

  const set = <K extends keyof WorkspaceSettings>(k: K, v: WorkspaceSettings[K], autoPersist = false) => {
    const next = { ...settings, [k]: v };
    setSettings(next);
    if (autoPersist) {
      void save(next, "Preference saved.");
    }
  };

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5e2d2] pb-6">
        <div>
          <span className="inline-flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.14em] text-[#6f7c3d]">
            <SettingsIcon className="size-4" aria-hidden /> Workspace
          </span>
          <h2 className="mt-2 font-serif-display text-[28px] leading-tight text-[#1d1b15] sm:text-[32px]">Settings</h2>
          <p className="mt-1 text-[14px] text-[#716d63]">Assessment rules are set on the Assessments tab. These preferences cover screening, interviews and alerts.</p>
        </div>
        <div className="flex items-center gap-2.5">
          <button type="button" disabled={saving} onClick={() => save(defaults, "Settings restored to the defaults.")} className="inline-flex items-center gap-2 rounded-full border border-[#e5e2d2] bg-white px-4 py-2.5 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef] disabled:opacity-50">
            <RotateCcw className="size-4" aria-hidden /> Restore defaults
          </button>
          <button type="button" disabled={saving} onClick={() => save(settings, "Settings saved.")} className="inline-flex items-center gap-2 rounded-full bg-[#6f7c3d] px-6 py-2.5 text-[13.5px] font-semibold text-[#f4f2ea] hover:bg-[#5a662f] disabled:opacity-50">
            {saving ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Save className="size-4" aria-hidden />} Save changes
          </button>
        </div>
      </div>

      <section className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
        <div className="flex items-center gap-3 border-b border-[#eeece1] pb-4">
          <Building className="size-5 text-[#6f7c3d]" aria-hidden />
          <div>
            <h3 className="text-[16px] font-semibold">Organization</h3>
            <p className="text-[12.5px] text-[#6b665b]">Signed in as {user?.email}</p>
          </div>
        </div>
        <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2">
          <label className="block text-[12.5px] font-medium text-[#55524a]">
            Company name
            <input value={settings.organization_name} onChange={(e) => set("organization_name", e.target.value)} className={selectCls} />
          </label>

          <div>
            <span className="block text-[12.5px] font-medium text-[#55524a]">Company Logo</span>
            <div className="mt-1.5 flex items-center gap-4">
              <div className="relative grid size-12 place-items-center overflow-hidden rounded-xl border border-[#e5e2d2] bg-white shadow-xs">
                {settings.company_logo_url ? (
                  <img
                    src={settings.company_logo_url}
                    alt="Company logo"
                    className="size-full object-contain p-1"
                  />
                ) : (
                  <ImageIcon className="size-5 text-[#6b665b]" />
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={uploadingLogo}
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#e5e2d2] bg-white px-3.5 py-1.5 text-[12.5px] font-medium text-[#55524a] hover:bg-[#faf8ef] disabled:opacity-50"
                >
                  {uploadingLogo ? (
                    <>
                      <Loader2 className="size-3.5 animate-spin" /> Uploading…
                    </>
                  ) : (
                    <>
                      <Upload className="size-3.5" /> Upload logo
                    </>
                  )}
                </button>
                {settings.company_logo_url && (
                  <button
                    type="button"
                    onClick={() => {
                      const updated = { ...settings, company_logo_url: "" };
                      setSettings(updated);
                      updateUser?.({ company_logo_url: "" });
                      void save(updated, "Logo removed.");
                    }}
                    className="inline-flex size-8 items-center justify-center rounded-full border border-[#f5c7c5] bg-[#fff5f5] text-[#932724] hover:bg-[#fbeeed]"
                    title="Remove logo"
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                )}
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/svg+xml"
                className="hidden"
                onChange={handleLogoUpload}
              />
            </div>
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
        <div className="flex items-center gap-3 border-b border-[#eeece1] pb-4">
          <Sliders className="size-5 text-[#6f7c3d]" aria-hidden />
          <div>
            <h3 className="text-[16px] font-semibold">Screening</h3>
            <p className="text-[12.5px] text-[#6b665b]">Used as the starting point for Cindy&apos;s resume match cutoff.</p>
          </div>
        </div>
        <div className="mt-5">
          <div className="flex items-center justify-between text-[13px]">
            <label htmlFor="threshold" className="font-medium">Resume match cutoff</label>
            <span className="font-bold text-[#6f7c3d]">{settings.screening_threshold}%</span>
          </div>
          <input id="threshold" type="range" min={30} max={95} step={5} value={settings.screening_threshold} onChange={(e) => set("screening_threshold", Number(e.target.value))} className="mt-3 w-full accent-[#6f7c3d]" />
        </div>
      </section>

      <section className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
        <div className="flex items-center gap-3 border-b border-[#eeece1] pb-4">
          <Video className="size-5 text-[#6f7c3d]" aria-hidden />
          <div>
            <h3 className="text-[16px] font-semibold">Interviews</h3>
            <p className="text-[12.5px] text-[#6b665b]">Applies to interview links you create from now on.</p>
          </div>
        </div>
        <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2">
          <label className="block text-[12.5px] font-medium text-[#55524a]">
            Number of questions
            <select value={settings.interview_depth} onChange={(e) => set("interview_depth", e.target.value as WorkspaceSettings["interview_depth"], true)} className={selectCls}>
              <option value="standard">Short</option>
              <option value="deep">Standard</option>
              <option value="comprehensive">Extended</option>
            </select>
          </label>
          <label className="block text-[12.5px] font-medium text-[#55524a]">
            How candidates answer
            <select value={settings.interview_modality} onChange={(e) => set("interview_modality", e.target.value as WorkspaceSettings["interview_modality"], true)} className={selectCls}>
              <option value="text">Typed answers only</option>
              <option value="audio">Voice call, microphone on</option>
              <option value="video">Video & voice call, camera and microphone on</option>
            </select>
          </label>
        </div>
        <div className="mt-5 flex items-center justify-between gap-4 rounded-xl border border-[#eeece1] bg-[#faf8ef] p-4">
          <div>
            <span className="block text-[13.5px] font-semibold">Share feedback with candidates</span>
            <span className="block text-[12px] text-[#716d63]">After the interview, the candidate sees their scores, summary and areas to grow.</span>
          </div>
          <Toggle checked={settings.interview_share_feedback} onChange={(v) => set("interview_share_feedback", v, true)} label="Share feedback with candidates" />
        </div>
      </section>

      <section className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm">
        <div className="flex items-center gap-3 border-b border-[#eeece1] pb-4">
          <Bell className="size-5 text-[#6f7c3d]" aria-hidden />
          <div>
            <h3 className="text-[16px] font-semibold">Email alerts</h3>
            <p className="text-[12.5px] text-[#6b665b]">
              {emailDelivery ? "Sent to your account email." : "Email delivery is not configured on this server, so alerts appear in the dashboard only."}
            </p>
          </div>
        </div>
        <label className="mt-5 flex cursor-pointer items-center gap-3">
          <input type="checkbox" checked={settings.notifications_email} onChange={(e) => set("notifications_email", e.target.checked, true)} className="size-4 rounded accent-[#6f7c3d]" />
          <span className="text-[13.5px]">Email me when an assessment or interview I issued is finished</span>
        </label>
      </section>

      <DeleteAccountCard />
    </div>
  );
}
