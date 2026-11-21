"use client";

/* ------------------------------------------------------------------ */
/* Danger zone — permanent account deletion (GDPR right to erasure)    */
/* ------------------------------------------------------------------ */

import { useState } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { apiError, apiFetch } from "@/lib/api-client";

export function DeleteAccountCard() {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = password.length > 0 && confirmText === "DELETE" && !busy;

  const handleDelete = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch("/api/v1/auth/me", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      if (!res.ok) {
        setError(await apiError(res, "Could not delete your account. Please try again."));
        setBusy(false);
        return;
      }
      // Full reload on purpose: drops every bit of signed-in client state.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = "/";
    } catch {
      setError("Network error — your account was not deleted. Please try again.");
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-[#e8c9c0] bg-[#fffdf7] p-6 shadow-sm">
      <div className="flex items-start gap-3">
        <Trash2 className="mt-0.5 size-5 text-[#a8432c]" aria-hidden />
        <div className="flex-1">
          <h3 className="text-[16px] font-semibold text-[#1d1b15]">Delete account</h3>
          <p className="mt-1 text-[13px] leading-relaxed text-[#55524a]">
            Permanently deletes your account, sign-in sessions, activity history and the
            files you uploaded at sign-up. Candidate accounts also lose their application,
            assessments and interview records. This cannot be undone.
          </p>
          {!open ? (
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="mt-4 inline-flex min-h-10 items-center gap-1.5 rounded-full border border-[#a8432c]/40 px-4 text-[13px] font-medium text-[#a8432c] transition-colors hover:bg-[#a8432c]/[0.06]"
            >
              Delete my account…
            </button>
          ) : (
            <form onSubmit={handleDelete} className="mt-4 grid max-w-md gap-3">
              <label className="text-[13px] font-medium text-[#1d1b15]">
                Current password
                <input
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#e5e2d2] bg-white px-3.5 py-2 text-[13.5px] text-[#1d1b15] focus:border-[#a8432c] focus:outline-none"
                />
              </label>
              <label className="text-[13px] font-medium text-[#1d1b15]">
                Type <span className="font-mono">DELETE</span> to confirm
                <input
                  type="text"
                  value={confirmText}
                  onChange={(e) => setConfirmText(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#e5e2d2] bg-white px-3.5 py-2 text-[13.5px] text-[#1d1b15] focus:border-[#a8432c] focus:outline-none"
                />
              </label>
              {error && (
                <p role="alert" className="text-[13px] text-[#a8432c]">
                  {error}
                </p>
              )}
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={!canSubmit}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-full bg-[#a8432c] px-4 text-[13px] font-medium text-white transition-opacity disabled:opacity-50"
                >
                  {busy && <Loader2 className="size-3.5 animate-spin" aria-hidden />}
                  Permanently delete
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    setPassword("");
                    setConfirmText("");
                    setError(null);
                  }}
                  className="inline-flex min-h-10 items-center rounded-full border border-[#e5e2d2] px-4 text-[13px] font-medium text-[#55524a] hover:bg-[#faf8ef]"
                >
                  Cancel
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
