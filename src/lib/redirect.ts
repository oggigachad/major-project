// Safe post-login redirects. Only same-site paths into the signed-in areas are
// accepted, so a crafted `?next=` can never send someone to another site.

const ALLOWED_PREFIXES = ["/dashboard", "/portal", "/assessment/", "/interview/", "/careers"];

export function safeNext(raw: string | null | undefined): string | null {
  if (!raw) return null;
  let value = raw.trim();
  try {
    value = decodeURIComponent(value);
  } catch {
    return null;
  }
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return null;
  if (!ALLOWED_PREFIXES.some((p) => value === p || value.startsWith(p))) return null;
  return value;
}

/** Link rooms are only meant for candidate accounts. */
export function roomKind(path: string | null): "assessment" | "interview" | null {
  if (!path) return null;
  const m = path.match(/^\/(assessment|interview)\/([A-Za-z0-9_-]+)/);
  return m ? (m[1] as "assessment" | "interview") : null;
}

export function roomId(path: string | null): string | null {
  const m = path?.match(/^\/(?:assessment|interview)\/([A-Za-z0-9_-]+)/);
  return m ? m[1] : null;
}

export function defaultHome(role: string | undefined | null): string {
  return String(role).toUpperCase() === "CANDIDATE" ? "/portal" : "/dashboard";
}
