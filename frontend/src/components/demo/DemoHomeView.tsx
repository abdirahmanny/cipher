"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRight, ExternalLink, Menu, PlaySquare, X } from "lucide-react";
import { AmbientMesh } from "@/components/brand/AmbientMesh";
import { CipherLogo } from "@/components/brand/CipherLogo";
import { getDemoNavItems } from "@/components/demo/DemoShell";
import { Button, cn } from "@/components/ui/primitives";
import { GITHUB_REPO_URL, isPublicLiveMode } from "@/lib/demo-data";

export function DemoHomeView() {
  const pathname = usePathname();
  const [navOpen, setNavOpen] = useState(false);
  const liveMode = isPublicLiveMode();
  const navItems = getDemoNavItems(liveMode);

  return (
    <div className="cipher-cosmos-bg relative flex min-h-screen flex-col justify-between overflow-x-hidden text-text-primary">
      <AmbientMesh className="cipher-ambient-breathe pointer-events-none absolute inset-0 h-full w-full" />

      {navOpen && (
        <div className="fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/80 backdrop-blur-xs"
            onClick={() => setNavOpen(false)}
          />
          <aside
            aria-label="Cipher Navigation Drawer"
            className="relative z-10 flex w-64 flex-col justify-between border-r border-border bg-obsidian p-3"
          >
            <div>
              <div className="flex h-11 items-center justify-between border-b border-border px-2 pb-3">
                <div className="flex items-center gap-2.5">
                  <CipherLogo size={26} />
                  <span className="text-sm font-semibold tracking-tight text-white">
                    Cipher
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setNavOpen(false)}
                  aria-label="Close navigation"
                  className="rounded-md p-1 text-text-muted transition-colors hover:bg-surface-elevated hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <nav className="mt-3 space-y-0.5" aria-label="Primary Sections">
                {navItems.map((item) => {
                  const active = item.exact
                    ? pathname === item.href
                    : pathname.startsWith(item.href);
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setNavOpen(false)}
                      className={cn(
                        "flex items-center justify-between rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors duration-150",
                        active
                          ? "border border-violet-400/25 bg-accent-soft/60 text-white"
                          : "border border-transparent text-text-secondary hover:bg-surface-elevated hover:text-white"
                      )}
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon
                          className={cn(
                            "h-4 w-4 shrink-0",
                            active ? "text-accent-muted" : "text-text-muted"
                          )}
                        />
                        <span>{item.label}</span>
                      </span>
                      {active && (
                        <span className="h-1.5 w-1.5 rounded-full bg-accent-muted shadow-[0_0_8px_#A78BFA]" />
                      )}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="space-y-1 border-t border-border pt-2.5">
              <Link
                href="/demo/walkthrough"
                onClick={() => setNavOpen(false)}
                className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-text-secondary transition-colors hover:bg-surface-elevated hover:text-white"
              >
                <PlaySquare className="h-4 w-4 text-text-muted" />
                <span>Walkthrough</span>
              </Link>
              <a
                href={GITHUB_REPO_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-text-secondary transition-colors hover:bg-surface-elevated hover:text-white"
              >
                <ExternalLink className="h-4 w-4 text-text-muted" />
                <span>GitHub</span>
              </a>
            </div>
          </aside>
        </div>
      )}

      {/* Top Navigation */}
      <header className="relative z-10 mx-auto flex h-16 w-full max-w-[1360px] items-center justify-between px-5 sm:px-8">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setNavOpen(true)}
            aria-label="Open navigation"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border bg-obsidian/90 text-text-secondary transition-colors hover:text-white lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>
          <Link href={liveMode ? "/" : "/demo/home"} className="flex items-center gap-2.5">
            <CipherLogo size={28} />
            <span className="text-sm font-semibold tracking-tight text-white">Cipher</span>
          </Link>
        </div>

        <nav
          aria-label="Primary Navigation"
          className="hidden items-center gap-1 rounded-xl border border-border bg-obsidian/90 p-1 shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_12px_32px_rgba(0,0,0,0.55)] lg:flex"
        >
          {navItems.map((item) => {
            const active = item.exact
              ? pathname === item.href
              : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors duration-150",
                  active
                    ? "border border-violet-400/25 bg-accent-soft/70 text-white"
                    : "border border-transparent text-text-secondary hover:text-white"
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <a
          href={GITHUB_REPO_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-obsidian/90 px-3 py-1.5 text-xs font-medium text-text-secondary transition-colors hover:border-border-strong hover:text-white"
        >
          <span>GitHub</span>
          <ExternalLink className="h-3 w-3" />
        </a>
      </header>

      {/* Editorial Split Hero (Fusion A: Obsidian Noir + Reflected Ultraviolet Prism) */}
      <main className="relative z-10 mx-auto grid w-full max-w-[1220px] flex-1 grid-cols-1 items-center gap-10 px-6 py-8 sm:px-10 lg:grid-cols-12 lg:gap-12">
        <div className="mx-auto flex max-w-xl flex-col items-center text-center lg:col-span-6 lg:mx-0 lg:items-start lg:text-left">
          <div className="mb-5 inline-flex items-center gap-3">
            <CipherLogo size={36} className="rounded-[10px]" />
            <span className="text-xs font-semibold tracking-[0.26em] text-text-secondary">
              CIPHER
            </span>
          </div>

          <h1 className="text-3xl font-semibold tracking-tight text-white sm:text-5xl sm:leading-[1.06] lg:text-[56px]">
            Intelligence beyond
            <br />
            the document.
          </h1>

          <p className="mt-4 max-w-md text-sm leading-relaxed text-text-secondary sm:text-base">
            Extract, retrieve, and uncover insights from complex documents.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5 lg:justify-start">
            <Link href="/demo/intelligence">
              <Button variant="primary" size="md" className="h-11 px-6 text-sm">
                Explore Cipher
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link href="/demo/walkthrough">
              <Button variant="secondary" size="md" className="h-11 px-6 text-sm">
                Watch Walkthrough
              </Button>
            </Link>
          </div>
        </div>

        {/* Stacked Translucent Obsidian Document Glyph + Ultraviolet Floor Reflection */}
        <div
          aria-hidden="true"
          className="relative mx-auto hidden h-[400px] w-full max-w-[380px] flex-col items-center justify-center lg:col-span-6 lg:flex"
        >
          <div
            className="pointer-events-none absolute h-72 w-72 rounded-full blur-3xl"
            style={{
              background:
                "radial-gradient(circle, rgba(124, 58, 237, 0.24) 0%, rgba(167, 139, 250, 0.06) 45%, transparent 72%)",
            }}
          />

          <div
            className="relative h-[300px] w-[260px]"
            style={{
              transform: "perspective(950px) rotateY(-18deg) rotateX(4deg)",
            }}
          >
            {/* Back Document Plane */}
            <div className="absolute left-12 -top-6 h-[272px] w-[212px] rounded-[20px] border border-white/10 bg-[#12121A]/45 backdrop-blur-xs" />

            {/* Middle Document Plane */}
            <div className="absolute left-6 -top-3 h-[272px] w-[212px] rounded-[20px] border border-violet-400/20 bg-[#12121B]/65 backdrop-blur-xs" />

            {/* Front Document Plane with Integrated 3-Bar Option 5 Glyph */}
            <div
              className="relative flex h-[272px] w-[212px] flex-col justify-center gap-4 overflow-hidden rounded-[20px] border border-violet-400/35 px-9 shadow-[0_28px_60px_rgba(0,0,0,0.75),0_0_32px_-8px_rgba(124,58,237,0.38)]"
              style={{
                background:
                  "linear-gradient(150deg, rgba(28, 28, 38, 0.72) 0%, rgba(11, 11, 16, 0.88) 70%, rgba(36, 20, 71, 0.56) 100%)",
                boxShadow:
                  "inset 1px 1px 0 rgba(255,255,255,0.18), inset -1px -1px 0 rgba(167,139,250,0.2), 0 28px 60px rgba(0,0,0,0.75), 0 0 36px -8px rgba(124,58,237,0.38)",
              }}
            >
              {/* Folded Page Corner */}
              <div
                className="absolute right-0 top-0 h-9 w-9 rounded-bl-xl border-b border-l border-white/15"
                style={{
                  background:
                    "linear-gradient(225deg, rgba(255,255,255,0.16) 0%, rgba(255,255,255,0.03) 54%, transparent 55%)",
                }}
              />

              <div className="h-3.5 w-full rounded-full bg-gradient-to-r from-[#E4E4EA] to-[#CBD5E1] shadow-[inset_0_1px_0_rgba(255,255,255,0.9),0_4px_12px_rgba(0,0,0,0.35)]" />
              <div className="h-3.5 w-[64%] rounded-full bg-gradient-to-r from-[#7C3AED] to-[#A78BFA] shadow-[inset_0_1px_0_rgba(233,213,254,0.6),0_0_20px_rgba(139,92,246,0.7)]" />
              <div className="h-3.5 w-full rounded-full bg-gradient-to-r from-[#E4E4EA] to-[#CBD5E1] shadow-[inset_0_1px_0_rgba(255,255,255,0.9),0_4px_12px_rgba(0,0,0,0.35)]" />
            </div>
          </div>

          {/* Soft Studio Floor Reflection */}
          <div
            className="pointer-events-none mt-4 h-12 w-[230px] rounded-full blur-md"
            style={{
              background:
                "radial-gradient(ellipse at center, rgba(124, 58, 237, 0.28) 0%, rgba(167, 139, 250, 0.1) 45%, transparent 75%)",
            }}
          />
        </div>
      </main>

      <footer className="relative z-10 px-6 pb-5 text-center text-[11px] text-text-muted">
        Synthetic document showcase using precomputed AI outputs from Cipher Core.
      </footer>
    </div>
  );
}
