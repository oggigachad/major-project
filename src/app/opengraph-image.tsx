import { ImageResponse } from "next/og";
import { SITE } from "@/lib/site";

// 1200x630 share card used by WhatsApp, LinkedIn, Slack, X, Facebook…
export const alt = SITE.title;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "72px 80px",
          background: "#f4f2ea",
          color: "#1d1b15",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div
            style={{
              width: 72,
              height: 72,
              borderRadius: 18,
              background: "#1d1b15",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <svg width="48" height="48" viewBox="0 0 32 32">
              <path
                d="M9 23v-3.5M16 23v-9M23 23V9"
                stroke="#f4f2ea"
                strokeWidth="3.4"
                strokeLinecap="round"
                fill="none"
              />
            </svg>
          </div>
          <div style={{ fontSize: 44, fontWeight: 700, letterSpacing: -1 }}>EvalixAI</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div style={{ display: "flex", flexDirection: "column", fontSize: 76, fontWeight: 700, lineHeight: 1.05, letterSpacing: -2 }}>
            <span>The AI recruiter for</span>
            <span>early-stage hiring</span>
          </div>
          <div style={{ fontSize: 34, color: "#55524a" }}>{SITE.tagline}</div>
        </div>
        <div style={{ display: "flex", gap: 14 }}>
          {["Resume screening", "Assessments", "AI interviews", "Candidate ranking"].map((t) => (
            <div
              key={t}
              style={{
                display: "flex",
                padding: "10px 22px",
                borderRadius: 999,
                background: "#dde0b8",
                color: "#3f4821",
                fontSize: 24,
                fontWeight: 600,
              }}
            >
              {t}
            </div>
          ))}
        </div>
      </div>
    ),
    size
  );
}
