"use client";

import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Shield, Trash2, UserPlus } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  ErrorBanner,
  Input,
  Select,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import type { WorkspaceRole } from "@/types/api";

function SettingsContent() {
  const { user, activeWorkspace, hasPermission, refreshAuth } = useAuth();
  const wsId = activeWorkspace?.workspace_id;
  const queryClient = useQueryClient();

  const canManage = hasPermission("workspace:manage_members");
  const canUpdateWs = hasPermission("workspace:update");
  const canReadAudit = hasPermission("audit:read");

  const [wsName, setWsName] = useState(activeWorkspace?.workspace_name || "");
  const [wsDesc, setWsDesc] = useState(activeWorkspace?.workspace_description || "");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<WorkspaceRole>("analyst");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<WorkspaceRole>("viewer");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [acceptToken, setAcceptToken] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  React.useEffect(() => {
    setWsName(activeWorkspace?.workspace_name || "");
    setWsDesc(activeWorkspace?.workspace_description || "");
  }, [activeWorkspace]);

  const membersQuery = useQuery({
    queryKey: ["ws-members", wsId],
    queryFn: () => api.workspaces.listMembers(wsId!),
    enabled: Boolean(wsId),
  });

  const auditQuery = useQuery({
    queryKey: ["ws-audit", wsId],
    queryFn: () => api.workspaces.listAuditEvents(wsId!, { limit: 50 }),
    enabled: Boolean(wsId) && canReadAudit,
  });

  const sessionsQuery = useQuery({
    queryKey: ["auth-sessions"],
    queryFn: () => api.auth.sessions(),
  });

  const handleUpdateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wsId) return;
    setErrorMsg(null);
    setNotice(null);
    try {
      await api.workspaces.update(wsId, {
        name: wsName.trim(),
        description: wsDesc.trim(),
      });
      await refreshAuth();
      setNotice("Workspace settings updated.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to update workspace.");
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wsId) return;
    setErrorMsg(null);
    setNotice(null);
    try {
      await api.workspaces.addMember(wsId, {
        email: memberEmail.trim(),
        role: memberRole,
      });
      setMemberEmail("");
      await membersQuery.refetch();
      if (canReadAudit) void auditQuery.refetch();
      setNotice("Member added to workspace.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to add member.");
    }
  };

  const handleRoleChange = async (userId: string, role: WorkspaceRole) => {
    if (!wsId) return;
    setErrorMsg(null);
    setNotice(null);
    try {
      await api.workspaces.updateMemberRole(wsId, userId, role);
      await membersQuery.refetch();
      if (canReadAudit) void auditQuery.refetch();
      await refreshAuth();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to change member role.");
    }
  };

  const handleRemoveMember = async (userId: string) => {
    if (!wsId) return;
    setErrorMsg(null);
    setNotice(null);
    try {
      await api.workspaces.removeMember(wsId, userId);
      await membersQuery.refetch();
      if (canReadAudit) void auditQuery.refetch();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to remove member.");
    }
  };

  const handleCreateInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wsId) return;
    setErrorMsg(null);
    setCreatedToken(null);
    try {
      const inv = await api.workspaces.createInvitation(wsId, {
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setInviteEmail("");
      setCreatedToken(inv.invitation_token || null);
      if (canReadAudit) void auditQuery.refetch();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to create invitation.");
    }
  };

  const handleAcceptInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setNotice(null);
    try {
      const joined = await api.auth.acceptInvitation(acceptToken.trim());
      setAcceptToken("");
      await refreshAuth();
      void queryClient.invalidateQueries();
      setNotice(`Joined workspace '${joined.workspace_name}' as ${joined.role}.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to accept invitation.");
    }
  };

  const handleRevokeSession = async (sessionId: string) => {
    try {
      await api.auth.revokeSession(sessionId);
      await sessionsQuery.refetch();
      await refreshAuth();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to revoke session.");
    }
  };

  return (
    <AppShell
      title="Workspace Settings & Governance"
      breadcrumbs={[{ label: activeWorkspace?.workspace_name || "Workspace", href: "/" }, { label: "Settings" }]}
    >
      <div className="space-y-6">
        {errorMsg && <ErrorBanner message={errorMsg} />}
        {notice && (
          <div className="rounded border border-emerald-700/60 bg-emerald-950/35 px-4 py-2.5 text-xs text-emerald-200">
            {notice}
          </div>
        )}

        {/* Workspace Profile & Active Role */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between border-b border-border pb-2.5">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Workspace Metadata
              </h2>
              {activeWorkspace && (
                <Badge tone="blue">Your Role: {activeWorkspace.role.toUpperCase()}</Badge>
              )}
            </div>
            <form onSubmit={handleUpdateWorkspace} className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block text-text-secondary">Workspace Name</label>
                <Input
                  disabled={!canUpdateWs}
                  value={wsName}
                  onChange={(e) => setWsName(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-text-secondary">Description</label>
                <Input
                  disabled={!canUpdateWs}
                  value={wsDesc}
                  onChange={(e) => setWsDesc(e.target.value)}
                />
              </div>
              {canUpdateWs && (
                <Button size="sm" type="submit">
                  Save Workspace Metadata
                </Button>
              )}
            </form>
          </Card>

          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between border-b border-border pb-2.5">
              <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                <KeyRound className="h-3.5 w-3.5" /> Account &amp; Accept Local Invitation
              </h2>
              <span className="font-mono text-[11px] text-text-muted">{user?.email}</span>
            </div>
            <form onSubmit={handleAcceptInvite} className="space-y-3 text-xs">
              <p className="text-text-muted">
                Paste a single-use invitation token generated by a workspace owner to join another workspace locally.
              </p>
              <div className="flex gap-2">
                <Input
                  value={acceptToken}
                  onChange={(e) => setAcceptToken(e.target.value)}
                  placeholder="Invitation token..."
                  className="font-mono"
                />
                <Button size="sm" type="submit" disabled={!acceptToken.trim()}>
                  Accept
                </Button>
              </div>
            </form>
          </Card>
        </div>

        {/* Memberships & Invitations */}
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between border-b border-border pb-2.5">
            <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-text-secondary">
              <Shield className="h-3.5 w-3.5" /> Workspace Membership &amp; RBAC
            </h2>
            <span className="text-[11px] text-text-muted">
              Server-side enforced roles (Owner, Analyst, Viewer)
            </span>
          </div>

          {canManage && (
            <div className="mb-4 grid grid-cols-1 gap-4 border-b border-border pb-4 md:grid-cols-2">
              <form onSubmit={handleAddMember} className="space-y-2 text-xs">
                <div className="font-medium text-text-primary">Add Existing Registered User</div>
                <div className="flex flex-wrap gap-2">
                  <Input
                    type="email"
                    required
                    value={memberEmail}
                    onChange={(e) => setMemberEmail(e.target.value)}
                    placeholder="user@cipher.local"
                    className="flex-1"
                  />
                  <Select
                    aria-label="New member role"
                    value={memberRole}
                    onChange={(e) => setMemberRole(e.target.value as WorkspaceRole)}
                  >
                    <option value="viewer">Viewer</option>
                    <option value="analyst">Analyst</option>
                    <option value="owner">Owner</option>
                  </Select>
                  <Button size="sm" type="submit">
                    <UserPlus className="h-3.5 w-3.5" /> Add
                  </Button>
                </div>
              </form>

              <form onSubmit={handleCreateInvite} className="space-y-2 text-xs">
                <div className="font-medium text-text-primary">Create Expiring Invitation Token</div>
                <div className="flex flex-wrap gap-2">
                  <Input
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="invitee@cipher.local"
                    className="flex-1"
                  />
                  <Select
                    aria-label="Invited role"
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value as WorkspaceRole)}
                  >
                    <option value="viewer">Viewer</option>
                    <option value="analyst">Analyst</option>
                    <option value="owner">Owner</option>
                  </Select>
                  <Button size="sm" type="submit" variant="secondary">
                    Generate
                  </Button>
                </div>
                {createdToken && (
                  <div className="rounded border border-blue-500/40 bg-accent-soft/30 p-2 font-mono text-[11px] text-text-primary">
                    Single-use local token (copy once): <strong>{createdToken}</strong>
                  </div>
                )}
              </form>
            </div>
          )}

          {membersQuery.isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase text-text-muted">
                  <tr>
                    <th className="py-2 pr-4">User</th>
                    <th className="py-2 pr-4">Email</th>
                    <th className="py-2 pr-4">Role</th>
                    {canManage && <th className="py-2 text-right">Actions</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {(membersQuery.data || []).map((m) => (
                    <tr key={m.membership_id}>
                      <td className="py-2.5 pr-4 font-medium text-text-primary">
                        {m.display_name}
                      </td>
                      <td className="py-2.5 pr-4 font-mono text-[11px] text-text-secondary">
                        {m.email}
                      </td>
                      <td className="py-2.5 pr-4">
                        {canManage ? (
                          <Select
                            aria-label={`Role for ${m.email}`}
                            value={m.role}
                            onChange={(e) =>
                              void handleRoleChange(m.user_id, e.target.value as WorkspaceRole)
                            }
                            className="h-7 text-xs"
                          >
                            <option value="owner">owner</option>
                            <option value="analyst">analyst</option>
                            <option value="viewer">viewer</option>
                          </Select>
                        ) : (
                          <Badge tone="blue">{m.role}</Badge>
                        )}
                      </td>
                      {canManage && (
                        <td className="py-2.5 text-right">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleRemoveMember(m.user_id)}
                            title="Revoke membership"
                            className="hover:text-red-300"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        {/* Active Authenticated Sessions */}
        <Card className="p-4 text-xs">
          <h2 className="mb-3 border-b border-border pb-2 font-semibold uppercase tracking-wider text-text-secondary">
            Active &amp; Recent Sessions
          </h2>
          <div className="divide-y divide-border">
            {(sessionsQuery.data || []).map((s) => (
              <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div className="font-mono text-[11px]">
                  <span className="text-text-primary">{s.ip_address || "local"}</span> ·{" "}
                  <span className="text-text-muted">{s.user_agent?.slice(0, 60) || "Browser"}</span>
                  {s.is_current && <Badge tone="blue" className="ml-2">Current</Badge>}
                  {s.revoked_at && <Badge tone="red" className="ml-2">Revoked</Badge>}
                </div>
                {!s.revoked_at && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => void handleRevokeSession(s.id)}
                  >
                    Revoke
                  </Button>
                )}
              </div>
            ))}
          </div>
        </Card>

        {/* Owner-Only Sanitized Audit Log */}
        {canReadAudit && (
          <Card className="overflow-hidden">
            <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-text-secondary">
              Workspace Audit History
            </div>
            {auditQuery.isLoading ? (
              <div className="p-4">
                <Skeleton className="h-24 w-full" />
              </div>
            ) : (
              <div className="max-h-96 overflow-auto">
                <table className="w-full text-left font-mono text-[11px]">
                  <thead className="border-b border-border bg-surface-elevated text-text-muted">
                    <tr>
                      <th className="px-4 py-2">Timestamp</th>
                      <th className="px-3 py-2">Actor</th>
                      <th className="px-3 py-2">Action</th>
                      <th className="px-3 py-2">Resource</th>
                      <th className="px-3 py-2">Outcome</th>
                      <th className="px-4 py-2">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {(auditQuery.data?.items || []).map((evt) => (
                      <tr key={evt.id} className="hover:bg-surface-elevated/40">
                        <td className="px-4 py-2 text-text-muted">
                          {new Date(evt.created_at).toLocaleString()}
                        </td>
                        <td className="px-3 py-2 text-text-secondary">
                          {evt.actor_email || "system"}
                        </td>
                        <td className="px-3 py-2 text-text-primary">{evt.action}</td>
                        <td className="px-3 py-2 text-text-secondary">
                          {evt.resource_type}
                          {evt.resource_id ? `:${evt.resource_id.slice(0, 8)}` : ""}
                        </td>
                        <td className="px-3 py-2">
                          <Badge tone={statusTone(evt.outcome === "success" ? "SUCCEEDED" : "FAILED")}>
                            {evt.outcome}
                          </Badge>
                        </td>
                        <td className="max-w-xs truncate px-4 py-2 text-text-muted">
                          {JSON.stringify(evt.details)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        )}
      </div>
    </AppShell>
  );
}

export default function SettingsPage() {
  return (
    <ProtectedRoute>
      <SettingsContent />
    </ProtectedRoute>
  );
}
