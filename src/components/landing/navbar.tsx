"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { Menu, X, ArrowUpRight, ArrowRight } from "lucide-react";
import { EvalixLogo, EASE } from "./shared";
import { cn } from "@/lib/utils";
import { apiFetch } from "@/lib/api-client";

// Root-relative so the same links work from the legal pages and the 404.
const NAV_LINKS = [
  { label: "Screening", href: "/#features" },
  { label: "Assessments", href: "/#assessments" },
  { label: "Interviews", href: "/#interviews" },
  { label: "Careers", href: "/careers" },
  { label: "Analytics", href: "/#analytics" },
  { label: "Pricing", href: "/#pricing" },
  { label: "Contact", href: "/#contact" },
];

export function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const [user, setUser] = useState<{ id: string; name: string; role: string } | null>(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Fetch current user on mount to update navbar options
  useEffect(() => {
    let cancelled = false;
    apiFetch("/api/v1/auth/me")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!cancelled && data?.user) {
          setUser(data.user);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSignOut = async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {}
    setUser(null);
    window.location.reload();
  };

  // Mobile menu: lock page scroll behind it and close on Escape.
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <motion.header
      initial={{ y: -72, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.7, ease: EASE }}
      className={cn(
        "fixed inset-x-0 top-0 z-50 transition-[background,border-color,backdrop-filter] duration-300",
        scrolled
          ? "border-b border-[#e5e2d2] bg-[#f4f2ea]/85 backdrop-blur-xl"
          : "border-b border-transparent bg-transparent"
      )}
    >
      <nav
        aria-label="Main navigation"
        className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 sm:px-8"
      >
        <motion.a
          href="/"
          aria-label="EvalixAI home"
          whileHover={{ scale: 1.04 }}
          whileTap={{ scale: 0.96 }}
          transition={{ type: "spring", stiffness: 380, damping: 22 }}
          className="shrink-0"
        >
          <EvalixLogo />
        </motion.a>

        {/* Desktop links */}
        <ul className="hidden items-center gap-1 lg:flex">
          {NAV_LINKS.map((link) => (
            <li key={link.label}>
              <a
                href={link.href}
                className="group relative rounded-full px-3.5 py-2 text-[14.5px] text-[#55524a] transition-colors duration-200 hover:text-[#1d1b15]"
              >
                {link.label}
                <span
                  aria-hidden
                  className="absolute inset-x-3.5 bottom-0.5 h-px origin-left scale-x-0 bg-current transition-transform duration-300 ease-out group-hover:scale-x-100"
                />
              </a>
            </li>
          ))}
        </ul>

        <div className="hidden items-center gap-2 lg:flex">
          {user ? (
            <>
              <motion.div
                whileHover={{ scale: 1.04 }}
                whileTap={{ scale: 0.96 }}
                transition={{ type: "spring", stiffness: 380, damping: 22 }}
              >
                <Link
                  href={user.role === "CANDIDATE" ? "/portal" : "/dashboard"}
                  className="inline-flex h-10 items-center gap-2 rounded-full bg-[#6f7c3d] px-5 text-[14.5px] font-medium text-white shadow-[0_1px_2px_rgba(29,27,21,0.16)] transition-colors duration-200 hover:bg-[#5a662f]"
                >
                  {user.role === "CANDIDATE" ? "Candidate Portal" : "Dashboard"}
                  <ArrowRight className="size-4" aria-hidden />
                </Link>
              </motion.div>
              <button
                type="button"
                onClick={handleSignOut}
                className="inline-flex h-10 items-center rounded-full px-4 text-[14.5px] font-medium text-[#55524a] transition-colors duration-200 hover:bg-[#1d1b15]/[0.06] hover:text-[#932724]"
              >
                Sign out
              </button>
            </>
          ) : (
            <>
              <motion.div
                whileHover={{ scale: 1.04 }}
                whileTap={{ scale: 0.96 }}
                transition={{ type: "spring", stiffness: 380, damping: 22 }}
              >
                <Link
                  href="/login"
                  className="inline-flex h-10 items-center rounded-full px-4 text-[14.5px] font-medium text-[#55524a] transition-colors duration-200 hover:bg-[#1d1b15]/[0.06] hover:text-[#1d1b15]"
                >
                  Sign in
                </Link>
              </motion.div>
              <motion.div
                whileHover={{ scale: 1.04 }}
                whileTap={{ scale: 0.96 }}
                transition={{ type: "spring", stiffness: 380, damping: 22 }}
              >
                <Link
                  href="/signup"
                  className="inline-flex h-10 items-center gap-2 rounded-full bg-[#6f7c3d] px-5 text-[14.5px] font-medium text-white shadow-[0_1px_2px_rgba(29,27,21,0.16)] transition-colors duration-200 hover:bg-[#5a662f]"
                >
                  Get started
                  <ArrowRight className="size-4" aria-hidden />
                </Link>
              </motion.div>
            </>
          )}
        </div>

        {/* Mobile menu button */}
        <motion.button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-controls="mobile-menu"
          aria-label={open ? "Close menu" : "Open menu"}
          whileTap={{ scale: 0.9 }}
          className="grid size-11 place-items-center rounded-full text-[#1d1b15] transition-colors hover:bg-[#1d1b15]/[0.06] lg:hidden"
        >
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </motion.button>
      </nav>

      {/* Mobile menu panel */}
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="mobile-menu"
            id="mobile-menu"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.32, ease: EASE }}
            className="max-h-[calc(100dvh-4rem)] overflow-y-auto border-b border-[#e5e2d2] bg-[#f4f2ea] lg:hidden"
          >
            <ul className="space-y-1 px-5 pb-6 pt-2">
              {NAV_LINKS.map((link, i) => (
                <motion.li
                  key={link.label}
                  initial={{ opacity: 0, x: -14 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.05 + i * 0.05, duration: 0.3, ease: EASE }}
                >
                  <a
                    href={link.href}
                    onClick={() => setOpen(false)}
                    className="flex items-center justify-between rounded-xl px-3 py-3 text-base text-[#1d1b15] transition-colors hover:bg-[#1d1b15]/[0.05]"
                  >
                    {link.label}
                    <ArrowUpRight className="size-4 text-[#6b675c]" />
                  </a>
                </motion.li>
              ))}
              {user ? (
                <>
                  <motion.li
                    initial={{ opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.05 + NAV_LINKS.length * 0.05, duration: 0.3, ease: EASE }}
                    className="pt-2"
                  >
                    <Link
                      href={user.role === "CANDIDATE" ? "/portal" : "/dashboard"}
                      onClick={() => setOpen(false)}
                      className="flex h-11 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] text-[15px] font-medium text-white"
                    >
                      {user.role === "CANDIDATE" ? "Candidate Portal" : "Go to Dashboard"}
                      <ArrowRight className="size-4" aria-hidden />
                    </Link>
                  </motion.li>
                  <motion.li
                    initial={{ opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.1 + NAV_LINKS.length * 0.05, duration: 0.3, ease: EASE }}
                    className="pt-2"
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        handleSignOut();
                      }}
                      className="flex w-full items-center justify-between rounded-xl px-3 py-3 text-base text-[#932724] transition-colors hover:bg-[#932724]/[0.05]"
                    >
                      Sign out
                    </button>
                  </motion.li>
                </>
              ) : (
                <>
                  <motion.li
                    initial={{ opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.05 + NAV_LINKS.length * 0.05, duration: 0.3, ease: EASE }}
                    className="pt-2"
                  >
                    <Link
                      href="/login"
                      onClick={() => setOpen(false)}
                      className="flex items-center justify-between rounded-xl px-3 py-3 text-base text-[#1d1b15] transition-colors hover:bg-[#1d1b15]/[0.05]"
                    >
                      Sign in
                      <ArrowUpRight className="size-4 text-[#6b675c]" />
                    </Link>
                  </motion.li>
                  <motion.li
                    initial={{ opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.1 + NAV_LINKS.length * 0.05, duration: 0.3, ease: EASE }}
                    className="pt-2"
                  >
                    <Link
                      href="/signup"
                      onClick={() => setOpen(false)}
                      className="flex h-11 items-center justify-center gap-2 rounded-full bg-[#6f7c3d] text-[15px] font-medium text-white"
                    >
                      Get started
                      <ArrowRight className="size-4" aria-hidden />
                    </Link>
                  </motion.li>
                </>
              )}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.header>
  );
}
