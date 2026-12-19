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
      {/* Vector silk wave ribbons + constellation lattice */}
      <AmbientMesh className="cipher-ambient-breathe pointer-events-none absolute inset-0 h-full w-full" />

      {/* Subtle perspective floor luminescence */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-0 h-36 border-b border-violet-300/15 bg-gradient-to-t from-violet-600/15 to-transparent"
      />

      {/* Collapsible Drawer (Mobile / Tablet / Keyboard Quick Access) */}
      {navOpen && (
        <div className="fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/75 backdrop-blur-xs"
            onClick={() => setNavOpen(false)}
          />
          <aside
            aria-label="Cipher Navigation Drawer"
            className="relative z-10 flex w-64 flex-col justify-between border-r border-violet-300/15 bg-obsidian p-3"
          >
            <div>
              <div className="flex h-11 items-center justify-between border-b border-violet-300/15 px-2 pb-3">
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
                          ? "border border-violet-300/25 bg-gradient-to-r from-violet-600/30 to-sky-500/15 text-white"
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
                        <span className="h-1.5 w-1.5 rounded-full bg-accent-muted shadow-[0_0_8px_#C4B5FD]" />
                      )}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="space-y-1 border-t border-violet-300/15 pt-2.5">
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

      {/* Top Navigation with Floating Obsidian Dock */}
      <header className="relative z-10 mx-auto flex h-16 w-full max-w-[1360px] items-center justify-between px-5 sm:px-8">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setNavOpen(true)}
            aria-label="Open navigation"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-violet-300/20 bg-obsidian/80 text-text-secondary transition-colors hover:text-white lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>
          <Link href={liveMode ? "/" : "/demo/home"} className="flex items-center gap-2.5">
            <CipherLogo size={28} />
            <span className="text-sm font-semibold tracking-tight text-white">Cipher</span>
          </Link>
        </div>

        {/* Floating Obsidian Nav Dock */}
        <nav
          aria-label="Primary Navigation"
          className="hidden items-center gap-1 rounded-xl border border-violet-200/15 bg-obsidian/85 p-1 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_12px_32px_rgba(0,0,0,0.45)] lg:flex"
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
                    ? "border border-violet-200/20 bg-gradient-to-br from-violet-600/40 to-indigo-600/25 text-white"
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
          className="inline-flex items-center gap-1.5 rounded-lg border border-violet-300/20 bg-obsidian/80 px-3 py-1.5 text-xs font-medium text-violet-200 transition-colors hover:border-violet-300/35 hover:text-white"
        >
          <span>GitHub</span>
          <ExternalLink className="h-3 w-3" />
        </a>
      </header>

      {/* Spacious Central Composition with Luminous Pedestal Stage */}
      <main className="relative z-10 flex flex-1 flex-col items-center justify-center px-6 py-10 text-center">
        <div className="relative mb-6 flex items-center justify-center">
          <div
            aria-hidden="true"
            className="absolute h-40 w-40 rounded-full border border-violet-200/15"
            style={{
              background:
                "radial-gradient(circle, rgba(139, 92, 246, 0.24) 0%, transparent 70%)",
            }}
          />
          <CipherLogo
            size={82}
            className="relative rounded-[18px] shadow-[0_22px_60px_-8px_rgba(124,58,237,0.75),0_0_32px_rgba(56,189,248,0.2)]"
          />
        </div>

        <div className="text-base font-semibold tracking-[0.14em] text-violet-200 sm:text-lg">
          CIPHER
        </div>

        <h1 className="mt-3 max-w-2xl bg-gradient-to-b from-white to-violet-200 bg-clip-text text-3xl font-semibold tracking-tight text-transparent sm:text-5xl sm:leading-[1.08]">
          Intelligence beyond
          <br />
          the document.
        </h1>

        <p className="mt-4 max-w-md text-sm leading-relaxed text-text-secondary sm:text-base">
          Extract, retrieve, and uncover insights from complex documents.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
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
      </main>

      {/* Quiet Horizon Disclosure */}
      <footer className="relative z-10 px-6 pb-5 text-center text-[11px] text-text-muted">
        Synthetic document showcase using precomputed AI outputs from Cipher Core.
      </footer>
    </div>
  );
}
