"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldAlert,
  X,
} from "lucide-react";
import { CipherLogo } from "@/components/brand/CipherLogo";
import { useAuth } from "@/lib/auth-context";
import { Badge, Button, Input, Modal, Select, cn } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  permission?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard, permission: "workspace:read" },
  { href: "/documents", label: "Documents", icon: FileText, permission: "document:read" },
  { href: "/intelligence", label: "Intelligence", icon: Search, permission: "rag:query" },
  { href: "/compliance", label: "Compliance", icon: ShieldAlert, permission: "compliance:read" },
  { href: "/evaluation", label: "Evaluation", icon: BarChart3, permission: "evaluation:read" },
  { href: "/settings", label: "Workspace Settings", icon: Settings, permission: "workspace:read" },
];

function roleBadgeTone(role?: string) {
  if (role === "owner") return "blue" as const;
  if (role === "analyst") return "green" as const;
  return "neutral" as const;
}

export function AppShell({
  title,
  breadcrumbs,
  actions,
  children,
}: {
  title: string;
  breadcrumbs?: Array<{ label: string; href?: string }>;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, memberships, activeWorkspace, setActiveWorkspaceId, hasPermission, logout, refreshAuth } =
    useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [newWsName, setNewWsName] = useState("");
  const [newWsSlug, setNewWsSlug] = useState("");
  const [newWsDesc, setNewWsDesc] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const visibleNav = NAV_ITEMS.filter(
    (item) => !item.permission || hasPermission(item.permission)
  );

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError(null);
    setCreating(true);
    try {
      const ws = await api.workspaces.create({
        name: newWsName.trim(),
        slug: newWsSlug.trim().toLowerCase(),
        description: newWsDesc.trim() || undefined,
      });
      await refreshAuth();
      setActiveWorkspaceId(ws.id);
      setCreateOpen(false);
      setNewWsName("");
      setNewWsSlug("");
      setNewWsDesc("");
    } catch (err) {
      setCreateError(err instanceof ApiError ? err.message : "Failed to create workspace.");
    } finally {
      setCreating(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    router.replace("/login");
  };

  const SidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex h-14 items-center justify-between border-b border-border px-3">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <CipherLogo size={30} />
            {!collapsed && (
              <div className="truncate">
                <div className="text-sm font-semibold tracking-tight text-text-primary">
                  Cipher
                </div>
                <div className="text-[10px] text-text-muted">
                  Document Intelligence
                </div>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="hidden rounded p-1 text-text-muted hover:bg-surface-elevated hover:text-text-primary lg:block"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded p-1 text-text-muted hover:bg-surface-elevated lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="space-y-1 p-2" aria-label="Primary Navigation">
          {visibleNav.map((item) => {
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-all duration-150",
                  active
                    ? "border border-violet-300/25 bg-gradient-to-r from-violet-600/30 to-sky-500/15 text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]"
                    : "border border-transparent text-text-secondary hover:bg-surface-elevated hover:text-white"
                )}
              >
                <Icon className={cn("h-4 w-4 shrink-0", active ? "text-accent-muted" : "text-text-muted")} />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-border p-3">
        {!collapsed && user && (
          <div className="mb-2.5 rounded border border-border bg-canvas/80 p-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-xs font-medium text-text-primary">
                {user.display_name}
              </span>
              {activeWorkspace && (
                <Badge tone={roleBadgeTone(activeWorkspace.role)}>
                  {activeWorkspace.role.toUpperCase()}
                </Badge>
              )}
            </div>
            <div className="mt-0.5 truncate font-mono text-[11px] text-text-muted">
              {user.email}
            </div>
          </div>
        )}
        <Button
          variant="ghost"
          size="sm"
          onClick={handleLogout}
          className="w-full justify-start text-text-secondary hover:text-red-300"
        >
          <LogOut className="h-3.5 w-3.5 shrink-0" />
          {!collapsed && <span>Sign Out</span>}
        </Button>
      </div>
    </div>
  );

  return (
    <div className="cipher-cosmos-bg flex min-h-screen lg:p-4">
      <div className="cipher-obsidian-rim flex min-h-screen w-full flex-1 lg:min-h-[calc(100vh-2rem)] lg:rounded-[18px] lg:p-[1px]">
        <div className="flex w-full flex-1 overflow-hidden bg-obsidian lg:rounded-[17px]">
          {/* Desktop Sidebar */}
          <aside
            className={cn(
              "hidden shrink-0 border-r border-violet-300/15 bg-gradient-to-b from-[#0D0B18] to-[#080710] transition-all duration-150 lg:block",
              collapsed ? "w-16" : "w-60"
            )}
          >
            {SidebarContent}
          </aside>

          {/* Mobile Drawer */}
          {mobileOpen && (
            <div className="fixed inset-0 z-40 flex lg:hidden">
              <div
                className="fixed inset-0 bg-black/70"
                onClick={() => setMobileOpen(false)}
              />
              <aside className="relative z-50 w-64 border-r border-violet-300/15 bg-obsidian">
                {SidebarContent}
              </aside>
            </div>
          )}

          {/* Main Column */}
          <div className="cipher-workspace-glow flex min-w-0 flex-1 flex-col">
            <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-violet-300/12 bg-obsidian/85 px-4 backdrop-blur-md">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded p-1.5 text-text-secondary hover:bg-surface-elevated lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              {breadcrumbs && breadcrumbs.length > 0 && (
                <div className="flex items-center gap-1.5 text-[11px] text-text-muted">
                  {breadcrumbs.map((bc, idx) => (
                    <React.Fragment key={`${bc.label}-${idx}`}>
                      {idx > 0 && <span>/</span>}
                      {bc.href ? (
                        <Link href={bc.href} className="hover:text-text-secondary">
                          {bc.label}
                        </Link>
                      ) : (
                        <span className="truncate">{bc.label}</span>
                      )}
                    </React.Fragment>
                  ))}
                </div>
              )}
              <h1 className="truncate text-sm font-semibold text-text-primary">{title}</h1>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {actions}
            <div className="flex items-center gap-1.5">
              <Select
                aria-label="Active workspace"
                value={activeWorkspace?.workspace_id || ""}
                onChange={(e) => setActiveWorkspaceId(e.target.value)}
                className="h-8 max-w-[200px] text-xs"
              >
                {memberships.map((m) => (
                  <option key={m.workspace_id} value={m.workspace_id}>
                    {m.workspace_name} ({m.role})
                  </option>
                ))}
              </Select>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setCreateOpen(true)}
                title="Create new workspace"
              >
                + WS
              </Button>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6">{children}</main>
          </div>
        </div>
      </div>

      <Modal
        open={createOpen}
        title="Create Workspace"
        onClose={() => setCreateOpen(false)}
      >
        <form onSubmit={handleCreateWorkspace} className="space-y-3">
          {createError && (
            <div className="rounded border border-red-800 bg-red-950/60 p-2.5 text-xs text-red-200">
              {createError}
            </div>
          )}
          <div>
            <label className="mb-1 block text-xs font-medium text-text-secondary">
              Workspace Name
            </label>
            <Input
              required
              minLength={2}
              value={newWsName}
              onChange={(e) => {
                setNewWsName(e.target.value);
                if (!newWsSlug) {
                  setNewWsSlug(
                    e.target.value
                      .toLowerCase()
                      .replace(/[^a-z0-9]+/g, "-")
                      .replace(/^-|-$/g, "")
                  );
                }
              }}
              placeholder="e.g. Regulatory QA Operations"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-text-secondary">
              Workspace Slug
            </label>
            <Input
              required
              pattern="^[a-z0-9-]+$"
              value={newWsSlug}
              onChange={(e) => setNewWsSlug(e.target.value.toLowerCase())}
              placeholder="e.g. reg-qa-ops"
              className="font-mono"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-text-secondary">
              Description (optional)
            </label>
            <Input
              value={newWsDesc}
              onChange={(e) => setNewWsDesc(e.target.value)}
              placeholder="Workspace purpose"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={creating}>
              {creating ? "Creating..." : "Create Workspace"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
