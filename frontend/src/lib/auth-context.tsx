"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, setActiveWorkspaceHeader, setCsrfToken } from "@/lib/api";
import { isPublicLiveMode } from "@/lib/demo-data";
import type { UserRead, WorkspaceMembershipSummary } from "@/types/api";

interface AuthContextValue {
  user: UserRead | null;
  memberships: WorkspaceMembershipSummary[];
  activeWorkspace: WorkspaceMembershipSummary | null;
  loading: boolean;
  setActiveWorkspaceId: (id: string) => void;
  hasPermission: (permission: string) => boolean;
  refreshAuth: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    display_name: string;
    workspace_name?: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const WORKSPACE_STORAGE_KEY = "cipher_active_workspace_id";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<UserRead | null>(null);
  const [memberships, setMemberships] = useState<WorkspaceMembershipSummary[]>([]);
  const [activeWorkspaceIdState, setActiveWorkspaceIdState] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const applyWorkspaceSelection = useCallback(
    (list: WorkspaceMembershipSummary[], preferredId?: string | null) => {
      if (list.length === 0) {
        setActiveWorkspaceIdState(null);
        setActiveWorkspaceHeader(null);
        return;
      }
      const saved =
        preferredId ||
        (typeof window !== "undefined" ? window.sessionStorage.getItem(WORKSPACE_STORAGE_KEY) : null);
      const found = list.find((m) => m.workspace_id === saved) || list[0];
      setActiveWorkspaceIdState(found.workspace_id);
      setActiveWorkspaceHeader(found.workspace_id);
      if (typeof window !== "undefined") {
        window.sessionStorage.setItem(WORKSPACE_STORAGE_KEY, found.workspace_id);
      }
    },
    []
  );

  const refreshAuth = useCallback(async () => {
    if (isPublicLiveMode()) {
      setUser(null);
      setMemberships([]);
      setActiveWorkspaceIdState(null);
      setActiveWorkspaceHeader(null);
      setLoading(false);
      return;
    }
    try {
      const res = await api.auth.me();
      setUser(res.user);
      setCsrfToken(res.csrf_token);
      setMemberships(res.memberships);
      applyWorkspaceSelection(res.memberships, activeWorkspaceIdState);
    } catch {
      setUser(null);
      setMemberships([]);
      setActiveWorkspaceIdState(null);
      setActiveWorkspaceHeader(null);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceIdState, applyWorkspaceSelection]);

  useEffect(() => {
    void refreshAuth();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setActiveWorkspaceId = useCallback(
    (id: string) => {
      applyWorkspaceSelection(memberships, id);
      void queryClient.invalidateQueries();
    },
    [memberships, applyWorkspaceSelection, queryClient]
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await api.auth.login({ email, password });
      setCsrfToken(res.csrf_token);
      setUser(res.user);
      setMemberships(res.memberships);
      applyWorkspaceSelection(res.memberships, null);
      await queryClient.invalidateQueries();
    },
    [applyWorkspaceSelection, queryClient]
  );

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      display_name: string;
      workspace_name?: string;
    }) => {
      const res = await api.auth.register(payload);
      setCsrfToken(res.csrf_token);
      setUser(res.user);
      setMemberships(res.memberships);
      applyWorkspaceSelection(res.memberships, null);
      await queryClient.invalidateQueries();
    },
    [applyWorkspaceSelection, queryClient]
  );

  const logout = useCallback(async () => {
    try {
      await api.auth.logout();
    } finally {
      setUser(null);
      setCsrfToken("");
      setMemberships([]);
      setActiveWorkspaceIdState(null);
      setActiveWorkspaceHeader(null);
      if (typeof window !== "undefined") {
        window.sessionStorage.removeItem(WORKSPACE_STORAGE_KEY);
      }
      queryClient.clear();
    }
  }, [queryClient]);

  const activeWorkspace =
    memberships.find((m) => m.workspace_id === activeWorkspaceIdState) || memberships[0] || null;

  const hasPermission = useCallback(
    (permission: string) => {
      if (!activeWorkspace) return false;
      return activeWorkspace.permissions.includes(permission);
    },
    [activeWorkspace]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        memberships,
        activeWorkspace,
        loading,
        setActiveWorkspaceId,
        hasPermission,
        refreshAuth,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
