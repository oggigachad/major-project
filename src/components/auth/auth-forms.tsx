"use client";

import { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { motion, AnimatePresence, useAnimationControls } from "framer-motion";
import {
  Mail,
  Lock,
  UserRound,
  Eye,
  EyeOff,
  Loader2,
  ArrowRight,
  Check,
  Building,
  Phone,
  Briefcase,
  GraduationCap,
  MapPin,
  Globe,
  Upload,
  FileText,
  Image as ImageIcon,
  CheckCircle2,
  AlertCircle,
  Sparkles,
} from "lucide-react";
import { EASE } from "@/components/landing/shared";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";

export type UserRole = "RECRUITER" | "CANDIDATE";
export type AuthMode = "login" | "signup";
export type Notice = { kind: "info" | "success"; text: string } | null;

export type FormProps = {
  role: UserRole;
  onRoleChange: (r: UserRole) => void;
  onToggle: () => void;
  onSuccess: (name?: string, role?: string) => void;
  onNotice: (notice: Notice) => void;
  initialEmail?: string;
};

type FieldErrors = Record<string, string | undefined>;

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const FREE_PERSONAL_DOMAINS = new Set([
  "gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.uk", "yahoo.co.in",
  "hotmail.com", "hotmail.co.uk", "outlook.com", "live.com", "msn.com", "icloud.com",
  "me.com", "mac.com", "proton.me", "protonmail.com", "mail.com", "zoho.com",
  "zohomail.in", "aol.com", "rediffmail.com", "gmx.com", "yandex.com",
]);

function extractCanonicalBrandClient(raw?: string): string {
  if (!raw) return "";
  let s = raw.trim().toLowerCase();
  s = s.replace(/^https?:\/\//, "").split("/")[0].split("?")[0].split(":")[0];
  if (s.startsWith("www.")) s = s.slice(4);
  if (s.startsWith("comp-")) s = s.slice(5);
  s = s.replace(/(\.com\.in|\.co\.in|\.co\.uk|\.com\.au|\.org\.in|\.com|\.in|\.io|\.ai|\.org|\.net|\.co|\.tech|\.dev|\.app)+$/, "");
  s = s.replace(/(-com-in|-co-in|-co-uk|-com|-in|-io|-ai|-org|-net|-co|-tech|-dev|-app)+$/, "");
  const tokens = s.split(/[^a-z0-9]+/).filter(Boolean);
  const suffixes = new Set(["inc", "incorporated", "llc", "ltd", "limited", "pvt", "private", "corp", "corporation", "co", "company", "group"]);
  while (tokens.length > 1 && suffixes.has(tokens[tokens.length - 1])) {
    tokens.pop();
  }
  return tokens.join("");
}
const inputCls =
  "h-full w-full bg-transparent text-[14.5px] text-[#1d1b15] outline-none placeholder:text-[#666157]";

export interface CountryDialOption {
  iso: string;
  name: string;
  dial: string;
  flag: string;
  minDigits: number;
  maxDigits: number;
  keywords: string[];
}

export const COUNTRY_CODES: CountryDialOption[] = [
  { iso: "IN", name: "India", dial: "+91", flag: "🇮🇳", minDigits: 10, maxDigits: 10, keywords: ["india", "bharat", "mumbai", "delhi", "bengaluru", "bangalore", "bhopal", "pune", "hyderabad", "chennai", "kolkata", "noida", "gurgaon", "gurugram", "ahmedabad", "jaipur", "indore", "lucknow"] },
  { iso: "US", name: "United States", dial: "+1", flag: "🇺🇸", minDigits: 10, maxDigits: 10, keywords: ["united states", "usa", "new york", "san francisco", "california", "seattle", "austin", "boston", "chicago", "texas"] },
  { iso: "CA", name: "Canada", dial: "+1", flag: "🇨🇦", minDigits: 10, maxDigits: 10, keywords: ["canada", "toronto", "vancouver", "montreal", "ottawa"] },
  { iso: "GB", name: "United Kingdom", dial: "+44", flag: "🇬🇧", minDigits: 10, maxDigits: 10, keywords: ["united kingdom", "uk", "england", "london", "manchester", "edinburgh", "birmingham"] },
  { iso: "AE", name: "United Arab Emirates", dial: "+971", flag: "🇦🇪", minDigits: 9, maxDigits: 9, keywords: ["uae", "united arab emirates", "dubai", "abu dhabi", "sharjah"] },
  { iso: "SG", name: "Singapore", dial: "+65", flag: "🇸🇬", minDigits: 8, maxDigits: 8, keywords: ["singapore"] },
  { iso: "AU", name: "Australia", dial: "+61", flag: "🇦🇺", minDigits: 9, maxDigits: 9, keywords: ["australia", "sydney", "melbourne", "brisbane", "perth"] },
  { iso: "DE", name: "Germany", dial: "+49", flag: "🇩🇪", minDigits: 10, maxDigits: 11, keywords: ["germany", "berlin", "munich", "frankfurt", "hamburg"] },
  { iso: "FR", name: "France", dial: "+33", flag: "🇫🇷", minDigits: 9, maxDigits: 9, keywords: ["france", "paris", "lyon"] },
  { iso: "JP", name: "Japan", dial: "+81", flag: "🇯🇵", minDigits: 10, maxDigits: 10, keywords: ["japan", "tokyo", "osaka"] },
  { iso: "CN", name: "China", dial: "+86", flag: "🇨🇳", minDigits: 11, maxDigits: 11, keywords: ["china", "beijing", "shanghai", "shenzhen"] },
  { iso: "BR", name: "Brazil", dial: "+55", flag: "🇧🇷", minDigits: 10, maxDigits: 11, keywords: ["brazil", "sao paulo", "rio"] },
  { iso: "ZA", name: "South Africa", dial: "+27", flag: "🇿🇦", minDigits: 9, maxDigits: 9, keywords: ["south africa", "johannesburg", "cape town"] },
  { iso: "NL", name: "Netherlands", dial: "+31", flag: "🇳🇱", minDigits: 9, maxDigits: 9, keywords: ["netherlands", "amsterdam", "rotterdam"] },
  { iso: "CH", name: "Switzerland", dial: "+41", flag: "🇨🇭", minDigits: 9, maxDigits: 9, keywords: ["switzerland", "zurich", "geneva"] },
  { iso: "SE", name: "Sweden", dial: "+46", flag: "🇸🇪", minDigits: 9, maxDigits: 9, keywords: ["sweden", "stockholm"] },
  { iso: "ES", name: "Spain", dial: "+34", flag: "🇪🇸", minDigits: 9, maxDigits: 9, keywords: ["spain", "madrid", "barcelona"] },
  { iso: "IT", name: "Italy", dial: "+39", flag: "🇮🇹", minDigits: 9, maxDigits: 10, keywords: ["italy", "milan", "rome"] },
  { iso: "KR", name: "South Korea", dial: "+82", flag: "🇰🇷", minDigits: 9, maxDigits: 10, keywords: ["south korea", "korea", "seoul"] },
  { iso: "ID", name: "Indonesia", dial: "+62", flag: "🇮🇩", minDigits: 9, maxDigits: 12, keywords: ["indonesia", "jakarta", "bali"] },
  { iso: "MY", name: "Malaysia", dial: "+60", flag: "🇲🇾", minDigits: 9, maxDigits: 10, keywords: ["malaysia", "kuala lumpur"] },
  { iso: "PH", name: "Philippines", dial: "+63", flag: "🇵🇭", minDigits: 10, maxDigits: 10, keywords: ["philippines", "manila"] },
  { iso: "VN", name: "Vietnam", dial: "+84", flag: "🇻🇳", minDigits: 9, maxDigits: 10, keywords: ["vietnam", "hanoi", "ho chi minh"] },
  { iso: "TH", name: "Thailand", dial: "+66", flag: "🇹🇭", minDigits: 9, maxDigits: 9, keywords: ["thailand", "bangkok"] },
  { iso: "SA", name: "Saudi Arabia", dial: "+966", flag: "🇸🇦", minDigits: 9, maxDigits: 9, keywords: ["saudi arabia", "riyadh", "jeddah"] },
  { iso: "QA", name: "Qatar", dial: "+974", flag: "🇶🇦", minDigits: 8, maxDigits: 8, keywords: ["qatar", "doha"] },
  { iso: "IL", name: "Israel", dial: "+972", flag: "🇮🇱", minDigits: 9, maxDigits: 9, keywords: ["israel", "tel aviv"] },
  { iso: "IE", name: "Ireland", dial: "+353", flag: "🇮🇪", minDigits: 9, maxDigits: 9, keywords: ["ireland", "dublin"] },
  { iso: "NZ", name: "New Zealand", dial: "+64", flag: "🇳🇿", minDigits: 8, maxDigits: 10, keywords: ["new zealand", "auckland"] },
  { iso: "MX", name: "Mexico", dial: "+52", flag: "🇲🇽", minDigits: 10, maxDigits: 10, keywords: ["mexico", "mexico city"] },
  { iso: "AR", name: "Argentina", dial: "+54", flag: "🇦🇷", minDigits: 10, maxDigits: 10, keywords: ["argentina", "buenos aires"] },
  { iso: "NG", name: "Nigeria", dial: "+234", flag: "🇳🇬", minDigits: 10, maxDigits: 10, keywords: ["nigeria", "lagos"] },
  { iso: "KE", name: "Kenya", dial: "+254", flag: "🇰🇪", minDigits: 9, maxDigits: 9, keywords: ["kenya", "nairobi"] },
  { iso: "EG", name: "Egypt", dial: "+20", flag: "🇪🇬", minDigits: 10, maxDigits: 10, keywords: ["egypt", "cairo"] },
  { iso: "PK", name: "Pakistan", dial: "+92", flag: "🇵🇰", minDigits: 10, maxDigits: 10, keywords: ["pakistan", "karachi", "lahore"] },
  { iso: "BD", name: "Bangladesh", dial: "+880", flag: "🇧🇩", minDigits: 10, maxDigits: 10, keywords: ["bangladesh", "dhaka"] },
  { iso: "LK", name: "Sri Lanka", dial: "+94", flag: "🇱🇰", minDigits: 9, maxDigits: 9, keywords: ["sri lanka", "colombo"] },
  { iso: "NP", name: "Nepal", dial: "+977", flag: "🇳🇵", minDigits: 10, maxDigits: 10, keywords: ["nepal", "kathmandu"] },
  { iso: "PL", name: "Poland", dial: "+48", flag: "🇵🇱", minDigits: 9, maxDigits: 9, keywords: ["poland", "warsaw"] },
  { iso: "TR", name: "Turkey", dial: "+90", flag: "🇹🇷", minDigits: 10, maxDigits: 10, keywords: ["turkey", "istanbul"] },
];

export function inferCountryFromLocation(locationText?: string): CountryDialOption {
  if (locationText && locationText.trim()) {
    const loc = locationText.trim().toLowerCase();
    for (const c of COUNTRY_CODES) {
      if (c.keywords.some((kw) => loc.includes(kw))) {
        return c;
      }
    }
  }
  return COUNTRY_CODES[0]; // Default: India (+91)
}

export function validateAndFormatPhone(
  localDigits: string,
  country: CountryDialOption
): { valid: boolean; formatted: string; error?: string } {
  let digits = localDigits.replace(/\D/g, "");
  if (country.dial === "+91") {
    if (digits.length === 11 && digits.startsWith("0")) {
      digits = digits.slice(1);
    } else if (digits.length === 12 && digits.startsWith("91")) {
      digits = digits.slice(2);
    }
    if (digits.length !== 10) {
      return {
        valid: false,
        formatted: `+91${digits}`,
        error: "Indian phone number (+91) must be exactly 10 digits",
      };
    }
    return { valid: true, formatted: `+91${digits}` };
  }

  if (digits.length < country.minDigits || digits.length > country.maxDigits) {
    const req =
      country.minDigits === country.maxDigits
        ? `${country.minDigits} digits`
        : `${country.minDigits}–${country.maxDigits} digits`;
    return {
      valid: false,
      formatted: `${country.dial}${digits}`,
      error: `${country.name} (${country.dial}) phone number requires ${req}`,
    };
  }
  return { valid: true, formatted: `${country.dial}${digits}` };
}

const STAGGER = {
  hidden: {},
  show: { transition: { staggerChildren: 0.05, delayChildren: 0.04 } },
};

const ITEM = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.4, ease: EASE } },
};

/* ------------------------------------------------------------------ */
/* Field Component                                                    */
/* ------------------------------------------------------------------ */

function AuthField({
  id,
  label,
  icon: Icon,
  error,
  right,
  children,
  className,
}: {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  error?: string;
  right?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-[12.5px] font-medium text-[#55524a]">
        {label}
      </label>
      <div
        className={cn(
          "group mt-1 flex h-11 items-center gap-2.5 rounded-xl border bg-white px-3 transition-all duration-200",
          error
            ? "border-[#c0563f] shadow-[0_0_0_3px_rgba(192,86,63,0.1)]"
            : "border-[#e5e2d2] hover:border-[#d9d5c3] focus-within:border-[#6f7c3d] focus-within:shadow-[0_0_0_3px_rgba(111,124,61,0.12)]"
        )}
      >
        <Icon
          aria-hidden
          className="size-[16px] shrink-0 text-[#b7b2a2] transition-colors duration-200 group-focus-within:text-[#4d5726]"
        />
        {children}
        {right}
      </div>
      <AnimatePresence initial={false}>
        {error ? (
          <motion.p
            key={error}
            initial={{ opacity: 0, y: -4, height: 0 }}
            animate={{ opacity: 1, y: 0, height: "auto" }}
            exit={{ opacity: 0, y: -4, height: 0 }}
            transition={{ duration: 0.22, ease: EASE }}
            className="overflow-hidden text-[12px] font-medium text-[#c0563f]"
          >
            <span className="block pt-1">{error}</span>
          </motion.p>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* File Upload Field Component                                         */
/* ------------------------------------------------------------------ */

interface FileUploadProps {
  label: string;
  accept: string;
  folder: "resumes" | "photos" | "logos" | "documents";
  icon: React.ComponentType<{ className?: string }>;
  uploadedUrl?: string;
  onUploaded: (url: string, key: string, filename: string) => void;
  error?: string;
}

function FileUploadField({
  label,
  accept,
  folder,
  icon: Icon,
  uploadedUrl,
  onUploaded,
  error,
}: FileUploadProps) {
  const [uploading, setUploading] = useState(false);
  const [fileName, setFileName] = useState("");
  const [localErr, setLocalErr] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setLocalErr(null);
    setUploading(true);
    setFileName(file.name);

    // Instant realtime preview for images (company logo, profile photo)
    if (file.type.startsWith("image/") || folder === "logos" || folder === "photos") {
      try {
        setPreviewUrl(URL.createObjectURL(file));
      } catch {
        /* fallback to remote url once uploaded */
      }
    }

    try {
      const { uploadFileToServer } = await import("@/lib/upload");
      const result = await uploadFileToServer(file, folder);
      onUploaded(result.fileUrl, result.objectKey, file.name);
    } catch (err: any) {
      setLocalErr(err.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const isImageField = folder === "logos" || folder === "photos";
  const displayImage = previewUrl || (uploadedUrl && isImageField ? uploadedUrl : null);

  return (
    <div>
      <span className="block text-[12.5px] font-medium text-[#55524a]">
        {label}
      </span>
      <div
        onClick={() => fileInputRef.current?.click()}
        className={cn(
          "mt-1 flex cursor-pointer items-center justify-between rounded-xl border border-dashed bg-white/70 px-3 py-2.5 transition-all hover:bg-white hover:border-[#6f7c3d]",
          error || localErr
            ? "border-[#c0563f] bg-[#fbf5f4]"
            : uploadedUrl
            ? "border-[#6f7c3d] bg-[#f7f9ee]"
            : "border-[#d9d5c3]"
        )}
      >
        <div className="flex items-center gap-2.5 overflow-hidden">
          <Icon className="size-4 shrink-0 text-[#5c584f]" />
          {displayImage ? (
            <img
              src={displayImage}
              alt={label}
              className="size-8 shrink-0 rounded-lg object-contain border border-[#d9d5c3] bg-white p-0.5 shadow-xs"
            />
          ) : (
            <Icon className="size-4 shrink-0 text-[#5c584f]" />
          )}
          <div className="truncate text-left">
            {uploading ? (
              <span className="flex items-center gap-1.5 text-[12.5px] text-[#5a662f]">
                <Loader2 className="size-3.5 animate-spin" /> Uploading…
              </span>
            ) : fileName ? (
              <span className="truncate text-[12.5px] font-medium text-[#1d1b15]">
                {fileName}
              </span>
            ) : (
              <span className="text-[12.5px] text-[#6b675c]">Click to select & upload</span>
            )}
          </div>
        </div>

        {uploadedUrl && !uploading && (
          <span className="flex shrink-0 items-center gap-1 text-[11.5px] font-semibold text-[#5a662f]">
            <CheckCircle2 className="size-3.5" /> Uploaded
          </span>
        )}
        {!uploadedUrl && !uploading && (
          <Upload className="size-3.5 shrink-0 text-[#5c584f]" />
        )}
      </div>

      <input
        ref={fileInputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={handleFileChange}
      />

      {(error || localErr) && (
        <p className="mt-1 text-[11.5px] font-medium text-[#c0563f]">
          {error || localErr}
        </p>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Role Selector Tabs                                                 */
/* ------------------------------------------------------------------ */

export function RoleTabs({
  role,
  onChange,
}: {
  role: UserRole;
  onChange: (r: UserRole) => void;
}) {
  return (
    <div className="relative flex rounded-xl bg-[#eeece1]/80 p-1">
      <button
        type="button"
        onClick={() => onChange("RECRUITER")}
        className={cn(
          "relative flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-[13px] font-semibold transition-colors duration-200",
          role === "RECRUITER" ? "text-[#1d1b15]" : "text-[#59554c] hover:text-[#1d1b15]"
        )}
      >
        {role === "RECRUITER" && (
          <motion.div
            layoutId="role-pill"
            className="absolute inset-0 rounded-lg bg-white shadow-xs"
            transition={{ type: "spring", stiffness: 450, damping: 35 }}
          />
        )}
        <span className="relative z-10 flex items-center gap-1.5">
          <Building className="size-3.5 text-[#4d5726]" />
          Recruiter
        </span>
      </button>

      <button
        type="button"
        onClick={() => onChange("CANDIDATE")}
        className={cn(
          "relative flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-[13px] font-semibold transition-colors duration-200",
          role === "CANDIDATE" ? "text-[#1d1b15]" : "text-[#59554c] hover:text-[#1d1b15]"
        )}
      >
        {role === "CANDIDATE" && (
          <motion.div
            layoutId="role-pill"
            className="absolute inset-0 rounded-lg bg-white shadow-xs"
            transition={{ type: "spring", stiffness: 450, damping: 35 }}
          />
        )}
        <span className="relative z-10 flex items-center gap-1.5">
          <UserRound className="size-3.5 text-[#4d5726]" />
          Candidate
        </span>
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Submit Button                                                      */
/* ------------------------------------------------------------------ */

function SubmitButton({
  busy,
  busyLabel,
  children,
}: {
  busy: boolean;
  busyLabel: string;
  children: React.ReactNode;
}) {
  return (
    <motion.button
      type="submit"
      disabled={busy}
      whileHover={busy ? undefined : { scale: 1.015 }}
      whileTap={busy ? undefined : { scale: 0.985 }}
      transition={{ type: "spring", stiffness: 380, damping: 22 }}
      className="flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#58632e] text-[14.5px] font-semibold text-white shadow-xs transition-colors hover:bg-[#5a662f] disabled:cursor-wait"
    >
      {busy ? <Loader2 className="size-4 animate-spin" /> : null}
      {busy ? busyLabel : children}
    </motion.button>
  );
}

/* ------------------------------------------------------------------ */
/* Password Strength                                                  */
/* ------------------------------------------------------------------ */

function PasswordStrength({ value }: { value: string }) {
  const score = [
    value.length >= 8,
    value.length >= 12,
    /[a-z]/.test(value) && /[A-Z]/.test(value),
    /\d/.test(value) && /[^A-Za-z0-9]/.test(value),
  ].filter(Boolean).length;

  const colors = ["#6b665b", "#c0563f", "#d9a55c", "#8a9a4a", "#6f7c3d"];
  const labels = ["", "Weak", "Fair", "Good", "Strong"];

  return (
    <div className="mt-1.5 flex items-center gap-2">
      <div className="flex flex-1 gap-1">
        {[1, 2, 3, 4].map((i) => (
          <span
            key={i}
            className="h-[3px] flex-1 rounded-full transition-colors duration-300"
            style={{ backgroundColor: i <= score ? colors[score] : "#eeece1" }}
          />
        ))}
      </div>
      <span className="w-10 text-right text-[11px] font-semibold" style={{ color: colors[score] }}>
        {labels[score]}
      </span>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* SIGNUP LINK SENT VIEW (FR-7.2: Email link verification on signup)  */
/* ------------------------------------------------------------------ */

function getEmailProvider(email: string) {
  const domain = email.split("@")[1]?.toLowerCase() || "";
  if (domain.includes("gmail") || domain.includes("google")) {
    return { name: "Open Gmail", url: "https://mail.google.com" };
  }
  if (
    domain.includes("outlook") ||
    domain.includes("hotmail") ||
    domain.includes("live") ||
    domain.includes("microsoft")
  ) {
    return { name: "Open Outlook", url: "https://outlook.live.com/mail" };
  }
  if (domain.includes("yahoo")) {
    return { name: "Open Yahoo Mail", url: "https://mail.yahoo.com" };
  }
  if (domain.includes("icloud") || domain.includes("apple")) {
    return { name: "Open iCloud Mail", url: "https://www.icloud.com/mail" };
  }
  if (domain.includes("proton")) {
    return { name: "Open Proton Mail", url: "https://mail.proton.me" };
  }
  if (domain.includes("zoho")) {
    return { name: "Open Zoho Mail", url: "https://mail.zoho.com" };
  }
  return { name: "Open Email App", url: `mailto:${email}` };
}

export function SignupLinkSentView({
  email,
  role,
  onBackToLogin,
  onVerifiedSuccess,
  title = "Check your email",
  badge = "VERIFICATION LINK SENT",
  message,
  companyId,
  companyName,
  orgRole,
  membershipStatus,
}: {
  email: string;
  role: UserRole;
  onBackToLogin: () => void;
  onVerifiedSuccess?: (name?: string, role?: string) => void;
  title?: string;
  badge?: string;
  message?: string;
  companyId?: string;
  companyName?: string;
  orgRole?: string;
  membershipStatus?: string;
}) {
  const [resending, setResending] = useState(false);
  const [resent, setResent] = useState(false);
  const [codeOrLink, setCodeOrLink] = useState("");
  const [verifyingCode, setVerifyingCode] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const provider = getEmailProvider(email);

  const resendLink = async () => {
    if (resending) return;
    setResending(true);
    setErr(null);
    try {
      await apiFetch("/api/v1/auth/send-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, action: "signup" }),
      });
      setResent(true);
      setTimeout(() => setResent(false), 5000);
    } catch {
      setErr("Failed to resend confirmation link.");
    } finally {
      setResending(false);
    }
  };

  const handleManualVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    const raw = codeOrLink.trim();
    if (!raw || verifyingCode) return;
    setVerifyingCode(true);
    setErr(null);

    try {
      let tokenVal = raw;
      if (raw.includes("token=")) {
        try {
          const u = new URL(raw);
          tokenVal = u.searchParams.get("token") || u.searchParams.get("token_hash") || raw;
        } catch {
          const m = raw.match(/token=([^&]+)/);
          if (m) tokenVal = m[1];
        }
      }
      const res = await apiFetch("/api/v1/auth/verify-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email,
          otp: tokenVal.length <= 12 ? tokenVal : undefined,
          token: tokenVal.length > 12 ? tokenVal : undefined,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && (data.status === "ok" || data.verified)) {
        if (onVerifiedSuccess) {
          onVerifiedSuccess(data.user?.name?.split(/\s+/)[0] || email.split("@")[0], data.user?.role || role);
        } else {
          const dest = data.redirect_url || (role === "CANDIDATE" ? "/portal" : "/dashboard");
          window.location.assign(dest);
        }
      } else {
        setErr(data.error || "Invalid verification code or link. Please click the link in your email.");
      }
    } catch {
      setErr("Could not reach verification server.");
    } finally {
      setVerifyingCode(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="font-serif-display text-[26px] font-medium leading-tight text-[#1d1b15]">
          {title}
        </h1>
        <span className="rounded-full bg-[#dde0b8] px-2.5 py-0.5 text-[11px] font-bold text-[#454e1e]">
          {badge}
        </span>
      </div>

      <div className="flex items-center gap-3 rounded-2xl border border-[#d3d8ae] bg-[#eef0da]/50 p-4">
        <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-[#58632e] text-white shadow-xs">
          <Mail className="size-5" />
        </div>
        <p className="text-[13px] leading-relaxed text-[#3f4821]">
          We sent a verification link to <strong className="font-semibold text-[#1d1b15]">{email}</strong>.
        </p>
      </div>

      {companyId && (
        <div className="rounded-2xl border border-[#d9d5c3] bg-[#faf8ef] p-3.5 text-[12.5px]">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[#55524a]">Company ID (required for sign-in):</span>
            <span className="rounded-lg bg-[#1d1b15] px-2.5 py-1 font-mono text-[12px] font-bold text-[#dde0b8]">
              {companyId}
            </span>
          </div>
          <p className="mt-1.5 text-[11.5px] text-[#59554c]">
            {orgRole === "OWNER" ? (
              <>
                You are registered as the sole <strong className="text-[#454e1e]">Company Owner</strong> of{" "}
                <strong>{companyName || companyId}</strong>. Save your Company ID to sign in and approve recruiters.
              </>
            ) : membershipStatus === "PENDING" ? (
              <>
                Your account is linked to <strong>{companyName || companyId}</strong> and is{" "}
                <strong className="text-[#9a5f1a]">Pending Company Owner Approval</strong>. Once approved, sign in using Company ID{" "}
                <code className="font-mono font-semibold">{companyId}</code>.
              </>
            ) : (
              <>Save this Company ID to sign in to the Recruiter Portal.</>
            )}
          </p>
        </div>
      )}

      <p className="text-[13.5px] leading-relaxed text-[#55524a]">
        {message || `Click the confirmation link in your email to activate your ${role === "RECRUITER" ? "recruiter" : "candidate"} account and open your dashboard.`}
      </p>

      {err && <p className="text-[12px] font-medium text-[#932724]">{err}</p>}

      <div className="pt-1 space-y-2.5">
        {/* Direct Open Email Provider Button */}
        <a
          href={provider.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex h-12 w-full items-center justify-center gap-2.5 rounded-full bg-[#1d1b15] px-6 text-[14px] font-semibold text-white shadow-md transition-all hover:bg-[#38352b] hover:shadow-lg active:scale-[0.99]"
        >
          <Mail className="size-4 text-[#dde0b8]" />
          <span>{provider.name}</span>
          <ArrowRight className="size-4 opacity-75" />
        </a>

        {/* Optional instant code / link paste box */}
        <form onSubmit={handleManualVerify} className="flex items-center gap-2 pt-1">
          <input
            type="text"
            value={codeOrLink}
            onChange={(e) => setCodeOrLink(e.target.value)}
            placeholder="Or enter 6-digit code from email…"
            className="h-10 flex-1 rounded-xl border border-[#e5e2d2] bg-white px-3 text-[13px] text-[#1d1b15] outline-none focus:border-[#6f7c3d]"
          />
          <button
            type="submit"
            disabled={!codeOrLink.trim() || verifyingCode}
            className="inline-flex h-10 shrink-0 items-center justify-center rounded-xl bg-[#58632e] px-4 text-[12.5px] font-semibold text-white hover:bg-[#5a662f] disabled:opacity-50"
          >
            {verifyingCode ? <Loader2 className="size-3.5 animate-spin" /> : "Verify"}
          </button>
        </form>

        <button
          type="button"
          onClick={onBackToLogin}
          className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full border border-[#6f7c3d] bg-[#f7f9ee] px-6 text-[13px] font-semibold text-[#454e1e] transition-colors hover:bg-[#eef0da]"
        >
          Already clicked the link? Sign In <ArrowRight className="size-4" />
        </button>

        <button
          type="button"
          disabled={resending}
          onClick={resendLink}
          className="inline-flex h-9 w-full items-center justify-center gap-2 rounded-full border border-[#e5e2d2] bg-white text-[12.5px] font-medium text-[#55524a] hover:bg-[#f4f2ea] disabled:opacity-50"
        >
          {resending ? (
            <>
              <Loader2 className="size-3.5 animate-spin" /> Resending link…
            </>
          ) : resent ? (
            "Verification link resent!"
          ) : (
            "Resend verification link"
          )}
        </button>
      </div>

      <p className="pt-1 text-center text-[12px] text-[#5c584f]">
        Didn&apos;t receive it? Check your spam folder or click resend above.
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* OTP VERIFICATION VIEW (Two-Step Sign-In & Verification)            */
/* ------------------------------------------------------------------ */

export function OtpVerificationView({
  email,
  role,
  onSuccess,
  onCancel,
  title = "Two-step sign-in",
  badge = "SIGN-IN CODE",
  description,
}: {
  email: string;
  role: UserRole;
  onSuccess: (name?: string, role?: string) => void;
  onCancel: () => void;
  title?: string;
  badge?: string;
  description?: string;
}) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [resending, setResending] = useState(false);
  const [resent, setResent] = useState(false);
  const provider = getEmailProvider(email);

  const verify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!code.trim() || busy) return;
    setBusy(true);
    setErr(null);
    try {
      const res = await apiFetch("/api/v1/auth/verify-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, otp: code.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setErr(data.error || "Invalid or expired verification code.");
        return;
      }
      onSuccess(data.user?.name?.split(/\s+/)[0] || email.split("@")[0], data.user?.role || role);
    } catch {
      setErr("Could not reach server to verify code.");
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    if (resending) return;
    setResending(true);
    setErr(null);
    try {
      await apiFetch("/api/v1/auth/send-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, action: "sign in" }),
      });
      setResent(true);
      setTimeout(() => setResent(false), 5000);
    } catch {
      setErr("Failed to resend code.");
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="font-serif-display text-[26px] font-medium leading-tight text-[#1d1b15]">
          {title}
        </h1>
        <span className="rounded-full bg-[#dde0b8] px-2.5 py-0.5 text-[11px] font-bold text-[#454e1e]">
          {badge}
        </span>
      </div>
      <p className="text-[13.5px] leading-relaxed text-[#55524a]">
        {description || (
          <>
            We sent a 6-digit sign-in code to <strong className="font-semibold text-[#1d1b15]">{email}</strong>. Enter it below to access your account.
          </>
        )}
      </p>

      <form onSubmit={verify} className="mt-4 space-y-4">
        <div>
          <label htmlFor="otp-input" className="block text-[12.5px] font-semibold uppercase tracking-wider text-[#4d5726]">
            One-time verification code
          </label>
          <input
            id="otp-input"
            type="text"
            inputMode="numeric"
            maxLength={8}
            autoFocus
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/[^\w]/g, ""))}
            placeholder="······"
            className="mt-1.5 w-full rounded-2xl border-2 border-[#6f7c3d] bg-white py-3 text-center font-mono text-[28px] font-bold tracking-[10px] text-[#1d1b15] shadow-xs focus:outline-none focus:ring-4 focus:ring-[#dde0b8]/50"
          />
          {err && <p className="mt-1.5 text-[12px] font-medium text-[#932724]">{err}</p>}
        </div>

        <button
          type="submit"
          disabled={busy || code.trim().length < 4}
          className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#58632e] px-6 text-[14px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f] disabled:opacity-50"
        >
          {busy ? (
            <>
              <Loader2 className="size-4 animate-spin" /> Verifying…
            </>
          ) : (
            <>
              Verify & Sign In <ArrowRight className="size-4" />
            </>
          )}
        </button>

        <a
          href={provider.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full border border-[#e5e2d2] bg-white px-5 text-[13px] font-semibold text-[#1d1b15] hover:bg-[#f4f2ea]"
        >
          <Mail className="size-3.5 text-[#4d5726]" />
          <span>{provider.name} to view code</span>
        </a>

        <div className="flex items-center justify-between pt-2 text-[12.5px]">
          <button
            type="button"
            onClick={onCancel}
            className="font-medium text-[#5c584f] hover:text-[#1d1b15] hover:underline"
          >
            ← Back to credentials
          </button>
          <button
            type="button"
            disabled={resending}
            onClick={resend}
            className="font-medium text-[#4d5726] hover:underline disabled:opacity-50"
          >
            {resent ? "Code sent!" : resending ? "Sending code…" : "Resend code"}
          </button>
        </div>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* LOGIN FORM (RBAC Recruiter & Candidate)                            */
/* ------------------------------------------------------------------ */

export function LoginForm({ role, onRoleChange, onToggle, onSuccess, onNotice, initialEmail = "" }: FormProps) {
  const [email, setEmail] = useState(initialEmail);
  const [companyIdInput, setCompanyIdInput] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [remember, setRemember] = useState(true);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [busy, setBusy] = useState(false);
  const [verifyEmail, setVerifyEmail] = useState<string | null>(null);
  const [totpRequired, setTotpRequired] = useState(false);
  const [totpCode, setTotpCode] = useState("");
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null);
  const [pendingApprovalMsg, setPendingApprovalMsg] = useState<string | null>(null);
  const [resendingLink, setResendingLink] = useState(false);
  const [linkResent, setLinkResent] = useState(false);
  const shake = useAnimationControls();

  const handleResendLink = async () => {
    if (!unverifiedEmail || resendingLink) return;
    setResendingLink(true);
    try {
      await apiFetch("/api/v1/auth/send-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: unverifiedEmail, action: "signup" }),
      });
      setLinkResent(true);
      onNotice({ kind: "info", text: `Verification link sent to ${unverifiedEmail}. Please check your inbox.` });
      setTimeout(() => setLinkResent(false), 6000);
    } catch {
      setErrors((prev) => ({ ...prev, email: "Failed to resend confirmation link." }));
    } finally {
      setResendingLink(false);
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;

    const trimmed = email.trim();
    const isEmail = EMAIL_RE.test(trimmed);
    const isPhone = /^[+]?[\d\s\-()]{7,20}$/.test(trimmed);

    const errs: FieldErrors = {};
    if (!trimmed || (!isEmail && !isPhone)) {
      errs.email = "Enter a valid email address or phone number";
    } else if (role === "RECRUITER" && isEmail) {
      const dom = trimmed.split("@")[1]?.toLowerCase() || "";
      if (FREE_PERSONAL_DOMAINS.has(dom)) {
        errs.email = `Personal emails (@${dom}) are not permitted for Recruiter accounts. Use your corporate work email (e.g. @google.com, @vih.in).`;
      }
    }
    if (role === "RECRUITER" && !companyIdInput.trim()) {
      errs.companyId = "Enter your Company ID (e.g. comp-google or google.com)";
    }
    if (!password) errs.password = "Enter your password";

    if (Object.keys(errs).length > 0) {
      setErrors(errs);
      shake.start({ x: [0, -10, 10, -6, 6, 0], transition: { duration: 0.4 } });
      return;
    }

    setErrors({});
    setPendingApprovalMsg(null);
    setBusy(true);

    try {
      const res = await apiFetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: trimmed,
          password,
          role: role,
          company_id: role === "RECRUITER" ? companyIdInput.trim() : undefined,
          remember,
          totp: totpRequired && totpCode.trim() ? totpCode.trim() : undefined,
        }),
      });

      const data = await res.json().catch(() => ({}));

      // 1. Unverified email: User must verify via the confirmation link sent during signup
      if (data.status === "email_not_verified" || data.requires_link_verification) {
        const target = data.email || trimmed;
        setUnverifiedEmail(target);
        return;
      }

      // 1b. Pending Company Owner / Admin approval
      if (data.status === "pending_owner_approval") {
        setPendingApprovalMsg(
          data.error ||
            `Your recruiter account is pending approval from the ${data.company_name || "Company"} Owner (${data.company_id || companyIdInput}).`
        );
        return;
      }

      // 2. Sign-in OTP required: Step 2 of sign-in (only for subsequent logins!)
      if (data.status === "otp_required" || data.requires_otp) {
        setVerifyEmail(data.email || trimmed);
        return;
      }

      // 2b. TOTP Authenticator code required (FR-7.4)
      if (data.status === "totp_required" || data.requires_totp) {
        setTotpRequired(true);
        return;
      }

      if (!res.ok) {
        if (data.code === "COMPANY_ID_REQUIRED" || data.code === "COMPANY_ID_MISMATCH") {
          setErrors({ companyId: data.error });
        } else {
          setErrors({ password: data.error ?? "Sign-in failed. Please verify credentials." });
        }
        shake.start({ x: [0, -10, 10, -6, 6, 0], transition: { duration: 0.4 } });
        return;
      }

      onSuccess(data.user?.name?.split(/\s+/)[0] || (trimmed.includes("@") ? trimmed.split("@")[0] : trimmed), data.user?.role || role);
    } catch {
      setErrors({ password: "Could not reach authentication server." });
      shake.start({ x: [0, -10, 10, -6, 6, 0], transition: { duration: 0.4 } });
    } finally {
      setBusy(false);
    }
  };

  if (unverifiedEmail) {
    return (
      <SignupLinkSentView
        email={unverifiedEmail}
        role={role}
        onBackToLogin={() => setUnverifiedEmail(null)}
        title="Verify your email"
        badge="VERIFICATION REQUIRED"
        message="Your email address has not been verified yet. Please open your email and click the confirmation link before logging in."
      />
    );
  }

  if (verifyEmail) {
    return (
      <OtpVerificationView
        email={verifyEmail}
        role={role}
        title="Two-step sign-in"
        badge="SIGN-IN OTP"
        description={`We sent a 6-digit verification code to ${verifyEmail}. Enter it below to access your account.`}
        onSuccess={onSuccess}
        onCancel={() => setVerifyEmail(null)}
      />
    );
  }

  return (
    <motion.div animate={shake}>
      <motion.form
        noValidate
        onSubmit={submit}
        variants={STAGGER}
        initial="hidden"
        animate="show"
        className="space-y-3.5"
      >
        <motion.div variants={ITEM}>
          <div className="flex items-center justify-between">
            <h1 className="font-serif-display text-[26px] font-medium leading-tight text-[#1d1b15]">
              Welcome back
            </h1>
            <span className="rounded-full bg-[#f4f2ea] px-2.5 py-0.5 text-[11px] font-semibold text-[#5a662f]">
              {role === "RECRUITER" ? "Recruiter Portal" : "Candidate Portal"}
            </span>
          </div>
          <p className="mt-1 text-[13.5px] text-[#55524a]">
            {role === "RECRUITER"
              ? "Access pipeline, AI screening, and interview evaluations."
              : "Access your application progress, assessments, and AI mock interviews."}
          </p>
        </motion.div>

        {/* Role toggle tab */}
        <motion.div variants={ITEM} className="pt-1">
          <RoleTabs role={role} onChange={onRoleChange} />
        </motion.div>

        <motion.div variants={ITEM}>
          <AuthField
            id="login-email"
            label={role === "RECRUITER" ? "Corporate Work Email or Phone" : "Email or Phone number"}
            icon={Mail}
            error={errors.email}
          >
            <input
              id="login-email"
              type="text"
              autoComplete="username"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (errors.email) setErrors((p) => ({ ...p, email: undefined }));
                if (unverifiedEmail) setUnverifiedEmail(null);
                if (pendingApprovalMsg) setPendingApprovalMsg(null);
              }}
              placeholder={role === "RECRUITER" ? "name@google.com or @vih.in" : "candidate@example.com or phone"}
              className={inputCls}
            />
          </AuthField>
          {unverifiedEmail && (
            <div className="mt-2 flex items-center justify-between rounded-xl border border-[#dde0b8] bg-[#f7f8ee] px-3 py-2 text-[12px] text-[#454e1e]">
              <span>Need the verification link again?</span>
              <button
                type="button"
                disabled={resendingLink}
                onClick={handleResendLink}
                className="font-semibold text-[#4d5726] hover:underline disabled:opacity-50"
              >
                {resendingLink ? "Sending…" : linkResent ? "Link sent!" : "Resend link"}
              </button>
            </div>
          )}
        </motion.div>

        {role === "RECRUITER" && (
          <motion.div variants={ITEM}>
            <AuthField
              id="login-company-id"
              label="Company ID (Required for Owner, Admin & Recruiter)"
              icon={Building}
              error={errors.companyId}
            >
              <input
                id="login-company-id"
                type="text"
                value={companyIdInput}
                onChange={(e) => {
                  setCompanyIdInput(e.target.value);
                  if (errors.companyId) setErrors((p) => ({ ...p, companyId: undefined }));
                  if (pendingApprovalMsg) setPendingApprovalMsg(null);
                }}
                placeholder="e.g. comp-google or google.com"
                className={inputCls}
              />
            </AuthField>
          </motion.div>
        )}

        {pendingApprovalMsg && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex items-start gap-2.5 rounded-xl border border-[#e7d6ac] bg-[#fcf6e8] p-3 text-[12.5px] text-[#7a5419]"
          >
            <AlertCircle className="mt-0.5 size-4 shrink-0 text-[#b47b22]" />
            <span>{pendingApprovalMsg}</span>
          </motion.div>
        )}

        <motion.div variants={ITEM}>
          <AuthField
            id="login-password"
            label="Password"
            icon={Lock}
            error={errors.password}
            right={
              <button
                type="button"
                aria-label={showPw ? "Hide password" : "Show password"}
                aria-pressed={showPw}
                onClick={() => setShowPw((v) => !v)}
                className="grid size-8 place-items-center text-[#5c584f] hover:text-[#1d1b15]"
              >
                {showPw ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
              </button>
            }
          >
            <input
              id="login-password"
              type={showPw ? "text" : "password"}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (errors.password) setErrors((p) => ({ ...p, password: undefined }));
              }}
              placeholder="Your secure password"
              className={inputCls}
            />
          </AuthField>
        </motion.div>

        <motion.div variants={ITEM} className="flex items-center justify-between pt-1">
          <label className="flex items-center gap-2 text-[12.5px] text-[#55524a] cursor-pointer">
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
              className="accent-[#6f7c3d] rounded"
            />
            Keep me signed in
          </label>
          {/* Self-service reset isn't built yet — route people to a human
              instead of pretending an email was sent. */}
          <a
            href="/#contact"
            className="text-[12.5px] font-medium text-[#5a662f] hover:underline"
          >
            Forgot password?
          </a>
        </motion.div>

        <motion.div variants={ITEM} className="pt-2">
          {totpRequired && (
            <div className="mb-3 rounded-xl border border-[#dde0b8] bg-[#f7f8ee] p-3">
              <label htmlFor="login-totp" className="block text-[12px] font-semibold text-[#454e1e]">
                Authenticator App Code (6-digit TOTP)
              </label>
              <input
                id="login-totp"
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder="123456"
                className="mt-1.5 w-full rounded-lg border border-[#c6cb98] bg-white px-3 py-2 text-center font-mono text-[18px] font-bold tracking-[6px] text-[#1d1b15]"
              />
            </div>
          )}
          <SubmitButton busy={busy} busyLabel="Signing in…">
            {totpRequired ? "Verify MFA & Sign in" : `Sign in as ${role === "RECRUITER" ? "Recruiter" : "Candidate"}`}
          </SubmitButton>
        </motion.div>

        <motion.div variants={ITEM} className="grid grid-cols-2 gap-2 pt-2">
          <a
            href={`/api/v1/auth/oauth/google?role=${role}`}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-full border border-[#e5e2d2] bg-white px-3 text-[12.5px] font-medium text-[#1d1b15] transition-colors hover:bg-[#f4f2ea]"
          >
            Continue with Google
          </a>
          <a
            href={`/api/v1/auth/oauth/linkedin?role=${role}`}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-full border border-[#e5e2d2] bg-white px-3 text-[12.5px] font-medium text-[#1d1b15] transition-colors hover:bg-[#f4f2ea]"
          >
            Continue with LinkedIn
          </a>
        </motion.div>

        <motion.p variants={ITEM} className="pt-2 text-center text-[13px] text-[#55524a]">
          New to EvalixAI?{" "}
          <button
            type="button"
            onClick={onToggle}
            className="font-semibold text-[#5a662f] hover:underline"
          >
            Create an account
          </button>
        </motion.p>
      </motion.form>
    </motion.div>
  );
}

/* ------------------------------------------------------------------ */
/* SIGNUP FORM (RBAC Recruiter & Candidate Registration)               */
/* ------------------------------------------------------------------ */

export function SignupForm({ role, onRoleChange, onToggle, onSuccess, onNotice }: FormProps) {
  // Shared fields
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [countryIso, setCountryIso] = useState("IN");
  const [manualCountry, setManualCountry] = useState(false);
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);

  const selectedCountry =
    COUNTRY_CODES.find((c) => c.iso === countryIso) || COUNTRY_CODES[0];

  // Candidate fields
  const [skills, setSkills] = useState("");
  const [experience, setExperience] = useState("");
  const [education, setEducation] = useState("");
  const [location, setLocation] = useState("");
  const [profilePhotoUrl, setProfilePhotoUrl] = useState("");
  const [profilePhotoKey, setProfilePhotoKey] = useState("");
  const [resumeUrl, setResumeUrl] = useState("");
  const [resumeKey, setResumeKey] = useState("");

  // Recruiter fields
  const [companyName, setCompanyName] = useState("");
  const [designation, setDesignation] = useState("");
  const [companyDescription, setCompanyDescription] = useState("");
  const [website, setWebsite] = useState("");
  const [companyLogoUrl, setCompanyLogoUrl] = useState("");
  const [companyLogoKey, setCompanyLogoKey] = useState("");
  const [companyDocsUrl, setCompanyDocsUrl] = useState("");
  const [companyDocsKey, setCompanyDocsKey] = useState("");

  const [errors, setErrors] = useState<FieldErrors>({});
  const [busy, setBusy] = useState(false);
  const [linkSentEmail, setLinkSentEmail] = useState<string | null>(null);
  const [linkSentMeta, setLinkSentMeta] = useState<{
    companyId?: string;
    companyName?: string;
    orgRole?: string;
    membershipStatus?: string;
  }>({});
  const shake = useAnimationControls();

  const handlePhoneInput = (rawVal: string) => {
    const trimmed = rawVal.trim();
    if (trimmed.startsWith("+")) {
      // Sort by longest dial code first so +971 matches before +9
      const sorted = [...COUNTRY_CODES].sort((a, b) => b.dial.length - a.dial.length);
      const matched = sorted.find((c) => trimmed.startsWith(c.dial));
      if (matched) {
        setCountryIso(matched.iso);
        setManualCountry(true);
        const rest = trimmed
          .slice(matched.dial.length)
          .replace(/\D/g, "")
          .slice(0, matched.maxDigits);
        setPhone(rest);
        if (errors.phone) setErrors((p) => ({ ...p, phone: undefined }));
        return;
      }
    }
    let digits = rawVal.replace(/\D/g, "");
    if (selectedCountry.dial === "+91" && digits.length === 12 && digits.startsWith("91")) {
      digits = digits.slice(2);
    } else if (selectedCountry.dial === "+91" && digits.length === 11 && digits.startsWith("0")) {
      digits = digits.slice(1);
    }
    setPhone(digits.slice(0, selectedCountry.maxDigits));
    if (errors.phone) setErrors((p) => ({ ...p, phone: undefined }));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;

    const errs: FieldErrors = {};

    // Validate shared fields
    if (name.trim().length < 2) errs.name = "Enter your full name";
    else if (EMAIL_RE.test(name.trim())) {
      errs.name = "Enter your actual full name (e.g. Shivam Sharma), not an email address";
    }
    if (!EMAIL_RE.test(email.trim())) errs.email = "Enter a valid email address";
    const phoneCheck = validateAndFormatPhone(phone, selectedCountry);
    if (!phoneCheck.valid) {
      errs.phone = phoneCheck.error || "Enter a valid phone number";
    }
    const pwCategories = [
      /[a-z]/.test(password),
      /[A-Z]/.test(password),
      /\d/.test(password),
      /[^A-Za-z0-9]/.test(password),
    ].filter(Boolean).length;
    if (password.length < 10) errs.password = "Password must be at least 10 characters";
    else if (pwCategories < 3)
      errs.password = "Password must include at least 3 of: lowercase letter, uppercase letter, number, symbol";
    if (password !== confirmPassword) errs.confirmPassword = "Passwords do not match";

    // Validate Candidate specific
    if (role === "CANDIDATE") {
      if (!skills.trim()) errs.skills = "Enter your core skills (e.g. React, Python)";
      if (!experience.trim()) errs.experience = "Enter years of experience";
      if (!education.trim()) errs.education = "Enter highest qualification / degree";
      if (!location.trim()) errs.location = "Enter your current location";
    }

    // Validate Recruiter specific
    if (role === "RECRUITER") {
      if (companyName.trim().length < 2) errs.companyName = "Enter your company / organization name";
      if (designation.trim().length < 2) errs.designation = "Enter your designation / role";
      if (EMAIL_RE.test(email.trim())) {
        const dom = email.trim().split("@")[1]?.toLowerCase() || "";
        if (FREE_PERSONAL_DOMAINS.has(dom)) {
          errs.email = `Personal emails (@${dom}) are not allowed for Recruiter accounts. Use your corporate work email (e.g. @google.com, @vih.in).`;
        } else if (companyName.trim().length >= 2) {
          const emailBrand = extractCanonicalBrandClient(dom);
          const compBrand = extractCanonicalBrandClient(companyName);
          const webBrand = extractCanonicalBrandClient(website);
          if (
            compBrand &&
            compBrand.length >= 2 &&
            !emailBrand.includes(compBrand) &&
            !compBrand.includes(emailBrand) &&
            (!webBrand || (!emailBrand.includes(webBrand) && !webBrand.includes(emailBrand)))
          ) {
            errs.email = `Work email domain (@${dom}) must match your company '${companyName.trim()}' (e.g. @${compBrand}.com or @${compBrand}.in).`;
          }
        }
      }
    }

    if (Object.keys(errs).length > 0) {
      setErrors(errs);
      shake.start({ x: [0, -10, 10, -6, 6, 0], transition: { duration: 0.4 } });
      return;
    }

    setErrors({});
    setBusy(true);

    try {
      let endpoint = "/api/v1/auth/register";
      let payload: any = {};

      if (role === "CANDIDATE") {
        endpoint = "/api/v1/auth/register/candidate";
        payload = {
          name: name.trim(),
          email: email.trim(),
          phone: phoneCheck.formatted,
          password,
          skills: skills.trim(),
          experience: experience.trim(),
          education: education.trim(),
          location: location.trim(),
          profile_photo_url: profilePhotoUrl,
          profile_photo_key: profilePhotoKey,
          resume_url: resumeUrl,
          resume_key: resumeKey,
        };
      } else {
        endpoint = "/api/v1/auth/register/recruiter";
        payload = {
          name: name.trim(),
          email: email.trim(),
          phone: phoneCheck.formatted,
          password,
          company_name: companyName.trim(),
          designation: designation.trim(),
          company_description: companyDescription.trim(),
          website: website.trim(),
          location: location.trim() || "Remote",
          company_logo_url: companyLogoUrl,
          company_logo_key: companyLogoKey,
          company_docs_url: companyDocsUrl,
          company_docs_key: companyDocsKey,
        };
      }

      const res = await apiFetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await res.json().catch(() => ({}));
      if (
        data.status === "verification_link_sent" ||
        data.requires_link_verification ||
        data.requires_verification ||
        data.status === "verification_required"
      ) {
        setLinkSentMeta({
          companyId: data.company_id,
          companyName: data.company_name,
          orgRole: data.org_role,
          membershipStatus: data.company_membership_status,
        });
        setLinkSentEmail(data.email || data.verification_email || email.trim());
        return;
      }
      if (!res.ok) {
        if (res.status === 409) {
          setErrors({ email: "An account with this email already exists" });
        } else {
          setErrors({ password: data.error || "Registration failed. Please check inputs." });
        }
        shake.start({ x: [0, -10, 10, -6, 6, 0], transition: { duration: 0.4 } });
        return;
      }

      onSuccess(name.trim().split(/\s+/)[0], role);
    } catch {
      setErrors({ password: "Could not reach registration server." });
      shake.start({ x: [0, -10, 10, -6, 6, 0], transition: { duration: 0.4 } });
    } finally {
      setBusy(false);
    }
  };

  if (linkSentEmail) {
    return (
      <SignupLinkSentView
        email={linkSentEmail}
        role={role}
        onBackToLogin={onToggle}
        companyId={linkSentMeta.companyId}
        companyName={linkSentMeta.companyName}
        orgRole={linkSentMeta.orgRole}
        membershipStatus={linkSentMeta.membershipStatus}
      />
    );
  }

  return (
    <motion.div animate={shake}>
      <motion.form
        noValidate
        onSubmit={submit}
        variants={STAGGER}
        initial="hidden"
        animate="show"
        className="space-y-3"
      >
        <motion.div variants={ITEM}>
          <div className="flex items-center justify-between">
            <h1 className="font-serif-display text-[26px] font-medium leading-tight text-[#1d1b15]">
              Create an account
            </h1>
            <span className="rounded-full bg-[#f4f2ea] px-2.5 py-0.5 text-[11px] font-semibold text-[#5a662f]">
              {role === "RECRUITER" ? "Recruiter" : "Candidate"}
            </span>
          </div>
          <p className="mt-1 text-[13px] text-[#55524a]">
            {role === "RECRUITER"
              ? "Register your organization & manage candidate evaluations."
              : "Create your profile to apply for roles and take assessments."}
          </p>
        </motion.div>

        {/* Role toggle tab */}
        <motion.div variants={ITEM}>
          <RoleTabs role={role} onChange={onRoleChange} />
        </motion.div>

        {/* Shared Basic Info */}
        <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <AuthField
            id="reg-name"
            label={role === "RECRUITER" ? "Recruiter Full Name" : "Full Name"}
            icon={UserRound}
            error={errors.name}
          >
            <input
              id="reg-name"
              type="text"
              autoComplete="name"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                if (errors.name) setErrors((p) => ({ ...p, name: undefined }));
              }}
              placeholder="e.g. Shivam Sharma"
              className={inputCls}
            />
          </AuthField>

          <AuthField
            id="reg-email"
            label={role === "RECRUITER" ? "Work Email Address" : "Email Address"}
            icon={Mail}
            error={errors.email}
          >
            <input
              id="reg-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (errors.email) setErrors((p) => ({ ...p, email: undefined }));
              }}
              placeholder="name@company.com"
              className={inputCls}
            />
          </AuthField>
        </motion.div>

        <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <div>
            <label htmlFor="reg-phone" className="block text-[12.5px] font-medium text-[#55524a]">
              Phone Number ({selectedCountry.dial} · {selectedCountry.minDigits === selectedCountry.maxDigits ? `${selectedCountry.maxDigits} digits` : `${selectedCountry.minDigits}-${selectedCountry.maxDigits} digits`})
            </label>
            <div
              className={cn(
                "group mt-1 flex h-11 items-center gap-1.5 rounded-xl border bg-white px-2.5 transition-all duration-200",
                errors.phone
                  ? "border-[#c0563f] shadow-[0_0_0_3px_rgba(192,86,63,0.1)]"
                  : "border-[#e5e2d2] hover:border-[#d9d5c3] focus-within:border-[#6f7c3d] focus-within:shadow-[0_0_0_3px_rgba(111,124,61,0.12)]"
              )}
            >
              <select
                aria-label="Country code"
                value={countryIso}
                onChange={(e) => {
                  setCountryIso(e.target.value);
                  setManualCountry(true);
                  if (errors.phone) setErrors((p) => ({ ...p, phone: undefined }));
                }}
                className="h-8 max-w-[92px] cursor-pointer rounded-lg bg-[#faf8ef] px-1.5 text-[12.5px] font-semibold text-[#1d1b15] outline-none border border-[#e5e2d2]"
              >
                {COUNTRY_CODES.map((c) => (
                  <option key={c.iso} value={c.iso}>
                    {c.flag} {c.dial} ({c.iso})
                  </option>
                ))}
              </select>
              <input
                id="reg-phone"
                type="tel"
                inputMode="numeric"
                autoComplete="tel"
                maxLength={selectedCountry.maxDigits + 4}
                value={phone}
                onChange={(e) => handlePhoneInput(e.target.value)}
                placeholder={selectedCountry.dial === "+91" ? "9876543210" : "Phone number"}
                className={inputCls}
              />
            </div>
            {errors.phone && (
              <p role="alert" className="mt-1 text-[11.5px] font-medium text-[#c0563f]">
                {errors.phone}
              </p>
            )}
          </div>

          {role === "CANDIDATE" ? (
            <AuthField id="reg-loc" label="Location" icon={MapPin} error={errors.location}>
              <input
                id="reg-loc"
                type="text"
                value={location}
                onChange={(e) => {
                  const val = e.target.value;
                  setLocation(val);
                  if (!manualCountry && val.trim()) {
                    const inferred = inferCountryFromLocation(val);
                    setCountryIso(inferred.iso);
                  }
                  if (errors.location) setErrors((p) => ({ ...p, location: undefined }));
                }}
                placeholder="Bengaluru, India / Remote"
                className={inputCls}
              />
            </AuthField>
          ) : (
            <AuthField id="reg-desig" label="Designation" icon={Briefcase} error={errors.designation}>
              <input
                id="reg-desig"
                type="text"
                value={designation}
                onChange={(e) => {
                  setDesignation(e.target.value);
                  if (errors.designation) setErrors((p) => ({ ...p, designation: undefined }));
                }}
                placeholder="Head of Talent / HR Lead"
                className={inputCls}
              />
            </AuthField>
          )}
        </motion.div>

        {/* CANDIDATE SPECIFIC FIELDS */}
        {role === "CANDIDATE" && (
          <>
            <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <AuthField id="reg-exp" label="Experience" icon={Briefcase} error={errors.experience}>
                <input
                  id="reg-exp"
                  type="text"
                  value={experience}
                  onChange={(e) => {
                    setExperience(e.target.value);
                    if (errors.experience) setErrors((p) => ({ ...p, experience: undefined }));
                  }}
                  placeholder="3 years, Fullstack"
                  className={inputCls}
                />
              </AuthField>

              <AuthField id="reg-edu" label="Education" icon={GraduationCap} error={errors.education}>
                <input
                  id="reg-edu"
                  type="text"
                  value={education}
                  onChange={(e) => {
                    setEducation(e.target.value);
                    if (errors.education) setErrors((p) => ({ ...p, education: undefined }));
                  }}
                  placeholder="B.Tech Computer Science"
                  className={inputCls}
                />
              </AuthField>
            </motion.div>

            <motion.div variants={ITEM}>
              <AuthField id="reg-skills" label="Key Skills" icon={Sparkles} error={errors.skills}>
                <input
                  id="reg-skills"
                  type="text"
                  value={skills}
                  onChange={(e) => {
                    setSkills(e.target.value);
                    if (errors.skills) setErrors((p) => ({ ...p, skills: undefined }));
                  }}
                  placeholder="Python, SQL, data analysis"
                  className={inputCls}
                />
              </AuthField>
            </motion.div>

            {/* Secure Uploads for Candidate */}
            <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <FileUploadField
                label="Profile Photo"
                folder="photos"
                accept="image/png,image/jpeg,image/webp"
                icon={ImageIcon}
                uploadedUrl={profilePhotoUrl}
                onUploaded={(url, key) => {
                  setProfilePhotoUrl(url);
                  setProfilePhotoKey(key);
                }}
              />

              <FileUploadField
                label="Resume File"
                folder="resumes"
                accept=".pdf,.doc,.docx"
                icon={FileText}
                uploadedUrl={resumeUrl}
                onUploaded={(url, key) => {
                  setResumeUrl(url);
                  setResumeKey(key);
                }}
              />
            </motion.div>
          </>
        )}

        {/* RECRUITER SPECIFIC FIELDS */}
        {role === "RECRUITER" && (
          <>
            <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <AuthField id="reg-comp" label="Company Name" icon={Building} error={errors.companyName}>
                <input
                  id="reg-comp"
                  type="text"
                  value={companyName}
                  onChange={(e) => {
                    setCompanyName(e.target.value);
                    if (errors.companyName) setErrors((p) => ({ ...p, companyName: undefined }));
                  }}
                  placeholder="Acme Intelligence Corp"
                  className={inputCls}
                />
              </AuthField>

              <AuthField id="reg-web" label="Website" icon={Globe} error={errors.website}>
                <input
                  id="reg-web"
                  type="url"
                  value={website}
                  onChange={(e) => {
                    setWebsite(e.target.value);
                    if (errors.website) setErrors((p) => ({ ...p, website: undefined }));
                  }}
                  placeholder="https://acme.ai"
                  className={inputCls}
                />
              </AuthField>
            </motion.div>

            <motion.div variants={ITEM}>
              <AuthField
                id="reg-desc"
                label="Company Description"
                icon={FileText}
                error={errors.companyDescription}
              >
                <input
                  id="reg-desc"
                  type="text"
                  value={companyDescription}
                  onChange={(e) => {
                    setCompanyDescription(e.target.value);
                    if (errors.companyDescription)
                      setErrors((p) => ({ ...p, companyDescription: undefined }));
                  }}
                  placeholder="What your company does and who it hires"
                  className={inputCls}
                />
              </AuthField>
            </motion.div>

            {/* Secure Uploads for Recruiter */}
            <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <FileUploadField
                label="Company Logo"
                folder="logos"
                accept="image/png,image/jpeg,image/webp"
                icon={ImageIcon}
                uploadedUrl={companyLogoUrl}
                onUploaded={(url, key) => {
                  setCompanyLogoUrl(url);
                  setCompanyLogoKey(key);
                }}
              />

              <FileUploadField
                label="Company Documents"
                folder="documents"
                accept=".pdf,.doc,.docx"
                icon={FileText}
                uploadedUrl={companyDocsUrl}
                onUploaded={(url, key) => {
                  setCompanyDocsUrl(url);
                  setCompanyDocsKey(key);
                }}
              />
            </motion.div>
          </>
        )}

        {/* Passwords */}
        <motion.div variants={ITEM} className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          <div>
            <AuthField
              id="reg-pw"
              label="Password"
              icon={Lock}
              error={errors.password}
              right={
                <button
                  type="button"
                  aria-label={showPw ? "Hide password" : "Show password"}
                  aria-pressed={showPw}
                  onClick={() => setShowPw((v) => !v)}
                  className="grid size-8 place-items-center text-[#5c584f] hover:text-[#1d1b15]"
                >
                  {showPw ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
                </button>
              }
            >
              <input
                id="reg-pw"
                type={showPw ? "text" : "password"}
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (errors.password) setErrors((p) => ({ ...p, password: undefined }));
                }}
                placeholder="8+ characters"
                className={inputCls}
              />
            </AuthField>
            {password.length > 0 && <PasswordStrength value={password} />}
          </div>

          <AuthField
            id="reg-cpw"
            label="Confirm Password"
            icon={Lock}
            error={errors.confirmPassword}
          >
            <input
              id="reg-cpw"
              type={showPw ? "text" : "password"}
              value={confirmPassword}
              onChange={(e) => {
                setConfirmPassword(e.target.value);
                if (errors.confirmPassword)
                  setErrors((p) => ({ ...p, confirmPassword: undefined }));
              }}
              placeholder="Confirm password"
              className={inputCls}
            />
          </AuthField>
        </motion.div>

        <motion.div variants={ITEM} className="pt-2">
          <SubmitButton busy={busy} busyLabel="Registering…">
            Register as {role === "RECRUITER" ? "Recruiter" : "Candidate"}
          </SubmitButton>
          <p className="mt-3 text-center text-[12.5px] leading-relaxed text-[#55524a]">
            By creating an account you agree to our{" "}
            <a href="/terms" target="_blank" className="font-medium text-[#1d1b15] underline underline-offset-2">
              Terms of Service
            </a>{" "}
            and{" "}
            <a href="/privacy" target="_blank" className="font-medium text-[#1d1b15] underline underline-offset-2">
              Privacy Policy
            </a>
            .
          </p>
        </motion.div>

        <motion.p variants={ITEM} className="pt-1 text-center text-[13px] text-[#55524a]">
          Already have an account?{" "}
          <button
            type="button"
            onClick={onToggle}
            className="font-semibold text-[#5a662f] hover:underline"
          >
            Sign in
          </button>
        </motion.p>
      </motion.form>
    </motion.div>
  );
}

/* ------------------------------------------------------------------ */
/* SUCCESS VIEW                                                       */
/* ------------------------------------------------------------------ */

export function SuccessView({
  mode,
  name,
  role = "RECRUITER",
  target,
}: {
  mode: AuthMode;
  name?: string;
  role?: string;
  target?: string;
}) {
  const isCandidate = role === "CANDIDATE";
  const targetHref = target ?? (isCandidate ? "/portal" : "/dashboard");
  const toRoom = /^\/(assessment|interview)\//.test(targetHref);

  return (
    <motion.div
      variants={STAGGER}
      initial="hidden"
      animate="show"
      className="py-6 text-center"
    >
      <motion.div
        variants={ITEM}
        className="mx-auto grid size-16 place-items-center rounded-full bg-[#dde0b8]/60"
      >
        <Check className="size-8 text-[#454e1e]" strokeWidth={2.5} />
      </motion.div>

      <motion.h1
        variants={ITEM}
        className="font-serif-display mt-5 text-[28px] font-medium leading-tight text-[#1d1b15]"
      >
        Welcome{name ? `, ${name}` : ""}
      </motion.h1>

      <motion.p
        variants={ITEM}
        className="mx-auto mt-2 max-w-[38ch] text-[14px] leading-relaxed text-[#55524a]"
      >
        {isCandidate
          ? "Your profile is saved. Follow your application, take the assessments you are invited to and join your interview from here."
          : "Your workspace is ready. Publish a role, review candidates and follow each stage of your pipeline."}
      </motion.p>

      <motion.div variants={ITEM} className="mt-6">
        <Link
          href={targetHref}
          className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-[#58632e] px-7 text-[14.5px] font-semibold text-white shadow-xs transition-colors hover:bg-[#5a662f]"
        >
          {toRoom ? "Continue" : isCandidate ? "Go to your portal" : "Go to dashboard"}
          <ArrowRight className="size-4" />
        </Link>
      </motion.div>
    </motion.div>
  );
}
