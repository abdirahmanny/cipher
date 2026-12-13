"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { z } from "zod";
import { Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { isPublicLiveMode } from "@/lib/demo-data";
import { ApiError } from "@/lib/api";
import { Button, Card, Input } from "@/components/ui/primitives";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

export default function LoginPage() {
  const router = useRouter();
  const { login, user } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  React.useEffect(() => {
    if (isPublicLiveMode()) {
      router.replace("/demo");
      return;
    }
    if (user) {
      router.replace("/");
    }
  }, [user, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const parsed = loginSchema.safeParse({ email, password });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message || "Invalid credentials format.");
      return;
    }
    setSubmitting(true);
    try {
      await login(parsed.data.email, parsed.data.password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-md space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md border border-blue-500/40 bg-accent-soft text-accent-muted">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-text-primary">
              Cipher Document Intelligence
            </h1>
            <p className="text-xs text-text-secondary">
              Authenticated compliance & verifiable RAG workbench
            </p>
          </div>
        </div>

        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2 border-b border-border pb-3">
            <Lock className="h-4 w-4 text-accent-muted" />
            <h2 className="text-sm font-semibold text-text-primary">Sign In</h2>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 rounded border border-red-800/70 bg-red-950/50 px-3 py-2 text-xs text-red-200"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="email" className="mb-1 block text-xs font-medium text-text-secondary">
                Email Address
              </label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@organization.local"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-xs font-medium text-text-secondary">
                Password
              </label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
              />
            </div>

            <Button type="submit" disabled={submitting} className="w-full">
              {submitting ? "Signing in..." : "Sign In"}
            </Button>
          </form>

          <div className="mt-4 border-t border-border pt-3 text-center text-xs text-text-secondary">
            Need a new local account?{" "}
            <Link href="/register" className="font-medium text-accent-muted hover:underline">
              Create Workspace Account
            </Link>
          </div>
        </Card>

        <Card className="border-border bg-surface/60 p-4 text-xs text-text-secondary">
          <div className="font-semibold text-text-primary">
            Development-Only Demo Seed Roles
          </div>
          <p className="mt-1 text-[11px] text-text-muted">
            When seeded locally via <code className="font-mono">seed_phase4_demo.py</code>, test RBAC roles on <code className="font-mono">cipher-demo</code>:
          </p>
          <ul className="mt-2 space-y-1 font-mono text-[11px] text-text-secondary">
            <li>Minato — owner@cipher.local (Owner)</li>
            <li>Light Yagami — analyst@cipher.local (Analyst)</li>
            <li>Thorfinn — viewer@cipher.local (Viewer)</li>
          </ul>
          <p className="mt-1.5 text-[11px] text-text-muted">
            Use the password configured in <code className="font-mono">scripts/seed_phase4_demo.py</code>. Cipher is a portfolio tool and makes no legally authoritative decisions.
          </p>
        </Card>
      </div>
    </div>
  );
}
