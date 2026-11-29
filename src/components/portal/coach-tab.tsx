"use client";

/* ------------------------------------------------------------------ */
/* Candidate Portal — Cindy AI Career Coach Tab                        */
/* ------------------------------------------------------------------ */

import { useState, useRef, useEffect } from "react";
import {
  Sparkles,
  Send,
  Loader2,
  Bot,
  User,
  ArrowRight,
  HelpCircle,
  Lightbulb,
} from "lucide-react";
import { apiFetch, apiProblem } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { PortalProfile } from "./types";

interface ChatMessage {
  id: string;
  sender: "cindy" | "user";
  text: string;
  timestamp: string;
}

export function CoachTab({ profile }: { profile: PortalProfile | null }) {
  const candidate = profile?.candidate;
  const role = candidate?.role || "Software Engineer";

  const DEFAULT_SUGGESTIONS = [
    `How should I prepare for the ${role} assessment?`,
    `What interview questions are typical for ${role}?`,
    "Explain the STAR method for behavioral questions",
    "What are the proctoring rules for the test?",
    "How can I improve my profile match score?",
  ];

  const [messages, setMessages] = useState<ChatMessage[]>(() => [
    {
      id: "intro",
      sender: "cindy",
      text: `Hello! I'm Cindy, your AI Career Coach for the ${role} position. I'm here to help you ace your technical assessment, practice conversational AI interview answers, and refine your skill profile. What would you like to explore today?`,
      timestamp: "Just now",
    },
  ]);

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [suggestions, setSuggestions] = useState<string[]>(DEFAULT_SUGGESTIONS);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const sendMessage = async (textToSend?: string) => {
    const text = (textToSend || input).trim();
    if (!text || loading) return;

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      sender: "user",
      text,
      timestamp: "Just now",
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await apiFetch("/api/v1/cindy/coach", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });

      if (!res.ok) {
        throw new Error((await apiProblem(res, "Cindy could not process your message.")).message);
      }

      const data = await res.json();
      const botMsg: ChatMessage = {
        id: `cindy-${Date.now()}`,
        sender: "cindy",
        text: data.reply,
        timestamp: "Just now",
      };

      setMessages((prev) => [...prev, botMsg]);
      if (Array.isArray(data.suggestions) && data.suggestions.length > 0) {
        setSuggestions(data.suggestions);
      }
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          sender: "cindy",
          text:
            err?.message ||
            "I ran into a temporary hiccup communicating with the coaching engine. Please try asking again.",
          timestamp: "Just now",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Coach Header Banner */}
      <section className="rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-sm sm:p-8">
        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3.5">
            <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-[#eeece1] text-[#6f7c3d]">
              <Sparkles className="size-6" />
            </span>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-serif-display text-[22px] font-semibold text-[#1d1b15]">
                  Cindy AI Career Coach
                </h2>
                <span className="flex items-center gap-1 rounded-full bg-[#dde0b8] px-2.5 py-0.5 text-[11px] font-bold text-[#454e1e]">
                  <span className="size-1.5 rounded-full bg-[#10b981] animate-pulse" />
                  Active
                </span>
              </div>
              <p className="mt-1 text-[13.5px] text-[#55524a]">
                Tailored interview strategies, code preparation, and resume alignment for{" "}
                <strong className="text-[#1d1b15]">{role}</strong>.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Suggested Topic Chips */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-1 text-[12px] font-semibold text-[#6b665b]">
          <Lightbulb className="size-3.5" /> Suggested:
        </span>
        {suggestions.map((s) => (
          <button
            key={s}
            type="button"
            disabled={loading}
            onClick={() => sendMessage(s)}
            className="rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-3 py-1 text-[12px] font-medium text-[#55524a] transition-colors hover:border-[#6f7c3d] hover:bg-[#faf8ef] disabled:opacity-50"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Interactive Chat Conversation Container */}
      <div className="flex h-[480px] flex-col rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] shadow-sm overflow-hidden">
        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {messages.map((m) => (
            <div
              key={m.id}
              className={cn(
                "flex items-start gap-3 max-w-[85%]",
                m.sender === "user" ? "ml-auto flex-row-reverse" : "mr-auto"
              )}
            >
              <span
                className={cn(
                  "grid size-8 shrink-0 place-items-center rounded-full text-[12px] font-bold",
                  m.sender === "user"
                    ? "bg-[#2c2a20] text-[#dde0b8]"
                    : "bg-[#dde0b8] text-[#454e1e]"
                )}
              >
                {m.sender === "user" ? <User className="size-4" /> : <Sparkles className="size-4" />}
              </span>

              <div
                className={cn(
                  "rounded-2xl px-4 py-3 text-[13.5px] leading-relaxed shadow-sm",
                  m.sender === "user"
                    ? "bg-[#1d1b15] text-[#f4f2ea] rounded-tr-none"
                    : "border border-[#e5e2d2] bg-[#faf8ef] text-[#1d1b15] rounded-tl-none"
                )}
              >
                {m.text}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex items-start gap-3 max-w-[80%] mr-auto">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-[#dde0b8] text-[#454e1e]">
                <Sparkles className="size-4" />
              </span>
              <div className="flex items-center gap-2 rounded-2xl border border-[#e5e2d2] bg-[#faf8ef] px-4 py-3 text-[13px] text-[#6b665b] rounded-tl-none">
                <Loader2 className="size-4 animate-spin text-[#6f7c3d]" />
                Cindy is analyzing and formulating guidance...
              </div>
            </div>
          )}

          <div ref={chatEndRef} />
        </div>

        {/* Input Bar */}
        <div className="border-t border-[#e5e2d2] bg-[#faf8ef] p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2"
          >
            <input
              type="text"
              value={input}
              disabled={loading}
              onChange={(e) => setInput(e.target.value)}
              placeholder={`Ask Cindy anything about preparing for ${role}...`}
              className="h-11 flex-1 rounded-full border border-[#e5e2d2] bg-[#fffdf7] px-5 text-[13.5px] text-[#1d1b15] placeholder-[#6b665b] focus:border-[#6f7c3d] focus:outline-none focus:ring-1 focus:ring-[#6f7c3d] disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={!input.trim() || loading}
              className="inline-flex size-11 shrink-0 items-center justify-center rounded-full bg-[#6f7c3d] text-white transition-colors hover:bg-[#5a662f] disabled:opacity-40"
            >
              <Send className="size-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

