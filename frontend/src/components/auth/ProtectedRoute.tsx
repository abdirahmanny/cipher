"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { isPublicLiveMode } from "@/lib/demo-data";
import { Skeleton } from "@/components/ui/primitives";

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const liveMode = isPublicLiveMode();

  useEffect(() => {
    if (liveMode) {
      router.replace("/demo");
      return;
    }
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [liveMode, loading, user, router]);

  if (liveMode || loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
        <div className="w-full max-w-md space-y-3 rounded-md border border-border bg-surface p-6">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-3/4" />
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
