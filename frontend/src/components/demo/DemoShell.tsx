"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  GitBranch,
  LayoutDashboard,
  Menu,
  PlaySquare,
  Search,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { Badge, cn } from "@/components/ui/primitives";
import { GITHUB_REPO_URL, isPublicLiveMode } from "@/lib/demo-data";

const DEMO_NAV = [
  { href: "/demo", label: "Overview", icon: LayoutDashboard },
  { href: "/demo/documents", label: "Documents", icon: FileText },
  { href: "/demo/intelligence", label: "Intelligence", icon: Search },
  { href: "/demo/compliance", label: "Compliance", icon: ShieldAlert },
  { href: "/demo/evaluation", label: "Evaluation", icon: BarChart3 },
  { href: "/demo/architecture", label: "Architecture", icon: GitBranch },
  { href: "/demo/walkthrough", label: "Video Walkthrough", icon: PlaySquare },
];

export function DemoShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const liveMode = isPublicLiveMode();

  return (
    <div className="flex min-h-screen bg-canvas text-text-primary">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex flex-col border-r border-border bg-surface transition-all duration-150 lg:static",
          collapsed ? "w-16" : "w-64",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3.5">
          <Link href="/demo" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded border border-blue-500/40 bg-accent/15 text-accent-muted">
              <ShieldCheck className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 text-sm font-semibold tracking-wide text-text-primary">
                  CIPHER
                  <span className="rounded bg-blue-500/20 px-1.5 py-0.5 font-mono text-[9px] text-blue-300">
                    LIVE
                  </span>
                </div>
                <div className="truncate font-mono text-[10px] text-text-muted">
                  PUBLIC SHOWCASE
                </div>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded p-1 text-text-muted hover:bg-surface-elevated hover:text-text-primary lg:inline-flex"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            className="rounded p-1 text-text-muted hover:bg-surface-elevated lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-2.5" aria-label="Cipher Live Navigation">
          {DEMO_NAV.map((item) => {
            const active =
              item.href === "/demo"
                ? pathname === "/demo" || (liveMode && pathname === "/")
                : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "flex items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium transition-colors",
                  active
                    ? "border border-blue-500/30 bg-accent-soft/70 text-blue-200"
                    : "border border-transparent text-text-secondary hover:bg-surface-elevated hover:text-text-primary"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        <div className="space-y-2 border-t border-border p-3">
          {!collapsed && (
            <div className="rounded border border-border-strong bg-surface-elevated p-2.5 text-[11px]">
              <div className="flex items-center justify-between gap-1">
                <span className="font-semibold text-text-primary">Zero-Auth Demo</span>
                <Badge tone="blue">SYNTHETIC</Badge>
              </div>
              <p className="mt-1 leading-snug text-text-muted">
                Powered by exported Cipher Core fixtures. No uploads, credentials, or external DB exposure.
              </p>
            </div>
          )}
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="flex w-full items-center justify-center gap-1.5 rounded border border-border-strong bg-surface-elevated px-2.5 py-1.5 text-xs font-medium text-text-primary hover:bg-surface-hover"
          >
            <ExternalLink className="h-3.5 w-3.5 shrink-0" />
            {!collapsed && <span>GitHub Repository</span>}
          </a>
          {!liveMode && (
            <Link
              href="/login"
              className="flex w-full items-center justify-center rounded border border-border px-2.5 py-1 text-[11px] text-text-muted hover:text-text-primary"
            >
              {!collapsed ? "Switch to Cipher Core Login" : "Core"}
            </Link>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-surface/90 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded border border-border p-1.5 text-text-secondary hover:bg-surface-elevated lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-text-muted">
                <span>Cipher Live</span>
                <span>/</span>
                <span className="text-text-secondary">{title}</span>
              </div>
              <h1 className="text-base font-semibold tracking-tight text-text-primary">
                {title}
              </h1>
              {subtitle && <p className="text-[11px] text-text-muted">{subtitle}</p>}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {actions}
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center gap-1.5 rounded border border-border-strong bg-surface-elevated px-2.5 text-xs text-text-primary hover:bg-surface-hover"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Source Code
            </a>
          </div>
        </header>

        <div className="border-b border-border/70 bg-accent-soft/15 px-4 py-2 text-[11px] text-text-secondary sm:px-6">
          <strong className="text-text-primary">Public Interactive Mode:</strong> Client-side PDF.js rendering, filtering, trace inspection, and benchmark charts run live in your browser from sanitized Cipher Core exports; arbitrary PDF upload, OCR workers, and live Gemini generation remain exclusive to local Docker <span className="font-mono text-text-primary">Cipher Core</span>.
        </div>

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
