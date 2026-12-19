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
  Home,
  LayoutDashboard,
  Menu,
  PlaySquare,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import { AmbientMesh } from "@/components/brand/AmbientMesh";
import { CipherLogo } from "@/components/brand/CipherLogo";
import { cn } from "@/components/ui/primitives";
import { GITHUB_REPO_URL, isPublicLiveMode } from "@/lib/demo-data";

export function getDemoNavItems(liveMode: boolean) {
  return [
    { href: liveMode ? "/" : "/demo/home", label: "Home", icon: Home, exact: true },
    { href: "/demo", label: "Overview", icon: LayoutDashboard, exact: true },
    { href: "/demo/documents", label: "Documents", icon: FileText, exact: false },
    { href: "/demo/intelligence", label: "Intelligence", icon: Search, exact: false },
    { href: "/demo/compliance", label: "Compliance", icon: ShieldAlert, exact: false },
    { href: "/demo/evaluation", label: "Evaluation", icon: BarChart3, exact: false },
    { href: "/demo/architecture", label: "Architecture", icon: GitBranch, exact: false },
  ];
}

export function DemoShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const liveMode = isPublicLiveMode();
  const navItems = getDemoNavItems(liveMode);
  const walkthroughActive = pathname.startsWith("/demo/walkthrough");

  return (
    <div className="cipher-cosmos-bg relative flex min-h-screen overflow-x-hidden text-text-primary lg:p-4">
      <AmbientMesh className="pointer-events-none fixed inset-0 hidden h-full w-full opacity-55 lg:block" />

      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/75 backdrop-blur-xs lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Metallic Specular Obsidian Application Frame */}
      <div className="cipher-obsidian-rim relative z-10 flex min-h-screen w-full flex-1 lg:min-h-[calc(100vh-2rem)] lg:rounded-[18px] lg:p-[1px]">
        <div className="flex w-full flex-1 overflow-hidden bg-obsidian lg:rounded-[17px]">
          <aside
            className={cn(
              "fixed inset-y-0 left-0 z-50 flex flex-col justify-between border-r border-violet-300/15 bg-gradient-to-b from-[#0D0B18] to-[#080710] transition-all duration-200 lg:static",
              collapsed ? "w-16" : "w-60",
              mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
            )}
          >
            <div>
              <div className="flex h-14 items-center justify-between border-b border-violet-300/12 px-3.5">
                <Link
                  href={liveMode ? "/" : "/demo/home"}
                  className="flex items-center gap-2.5 overflow-hidden"
                >
                  <CipherLogo size={28} />
                  {!collapsed && (
                    <span className="truncate text-sm font-semibold tracking-tight text-white">
                      Cipher
                    </span>
                  )}
                </Link>
                <button
                  type="button"
                  onClick={() => setCollapsed((c) => !c)}
                  aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                  className="hidden rounded-md p-1 text-text-muted transition-colors hover:bg-surface-elevated hover:text-white lg:inline-flex"
                >
                  {collapsed ? (
                    <ChevronRight className="h-4 w-4" />
                  ) : (
                    <ChevronLeft className="h-4 w-4" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation"
                  className="rounded-md p-1 text-text-muted hover:bg-surface-elevated lg:hidden"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <nav className="space-y-1 px-2.5 py-3" aria-label="Cipher Navigation">
                {navItems.map((item) => {
                  const active = item.exact
                    ? pathname === item.href
                    : pathname.startsWith(item.href);
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={cn(
                        "group relative flex items-center justify-between rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all duration-150",
                        active
                          ? "border border-violet-300/25 bg-gradient-to-r from-violet-600/30 to-sky-500/15 text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]"
                          : "border border-transparent text-text-secondary hover:bg-surface-elevated/70 hover:text-white"
                      )}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <Icon
                          className={cn(
                            "h-4 w-4 shrink-0 transition-colors",
                            active
                              ? "text-accent-muted"
                              : "text-text-muted group-hover:text-text-secondary"
                          )}
                        />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </span>
                      {!collapsed && active && (
                        <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent-muted shadow-[0_0_8px_#C4B5FD]" />
                      )}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="space-y-1 border-t border-violet-300/12 p-2.5">
              <Link
                href="/demo/walkthrough"
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "group relative flex items-center justify-between rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all duration-150",
                  walkthroughActive
                    ? "border border-violet-300/25 bg-gradient-to-r from-violet-600/30 to-sky-500/15 text-white"
                    : "border border-transparent text-text-secondary hover:bg-surface-elevated/70 hover:text-white"
                )}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <PlaySquare
                    className={cn(
                      "h-4 w-4 shrink-0",
                      walkthroughActive
                        ? "text-accent-muted"
                        : "text-text-muted group-hover:text-text-secondary"
                    )}
                  />
                  {!collapsed && <span className="truncate">Walkthrough</span>}
                </span>
              </Link>

              <a
                href={GITHUB_REPO_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-text-secondary transition-colors duration-150 hover:bg-surface-elevated/70 hover:text-white"
              >
                <ExternalLink className="h-4 w-4 shrink-0 text-text-muted group-hover:text-text-secondary" />
                {!collapsed && <span className="truncate">GitHub</span>}
              </a>

              {!collapsed && (
                <div className="px-2.5 pt-1.5 text-[11px] text-text-muted">
                  Synthetic showcase dataset
                </div>
              )}
            </div>
          </aside>

          <div className="cipher-workspace-glow flex min-w-0 flex-1 flex-col">
            <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-violet-300/12 bg-obsidian/80 px-4 backdrop-blur-md sm:px-6">
              <div className="flex min-w-0 items-center gap-3">
                <button
                  type="button"
                  onClick={() => setMobileOpen(true)}
                  aria-label="Open navigation"
                  className="rounded-lg border border-violet-300/20 p-1.5 text-text-secondary hover:bg-surface-elevated lg:hidden"
                >
                  <Menu className="h-4 w-4" />
                </button>
                <div className="min-w-0">
                  {title && (
                    <h1 className="truncate text-sm font-semibold tracking-tight text-white">
                      {title}
                    </h1>
                  )}
                  {subtitle && <p className="truncate text-xs text-text-muted">{subtitle}</p>}
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2.5">
                {actions}
                <span className="hidden items-center gap-1.5 rounded-full border border-violet-300/20 bg-surface/90 px-2.5 py-1 text-[11px] text-text-secondary sm:inline-flex">
                  <span className="h-1.5 w-1.5 rounded-full bg-accent-muted shadow-[0_0_6px_#C4B5FD]" />
                  Public Showcase · Precomputed Outputs
                </span>
              </div>
            </header>

            <main className="mx-auto w-full max-w-[1340px] flex-1 p-4 sm:p-6">{children}</main>
          </div>
        </div>
      </div>
    </div>
  );
}
