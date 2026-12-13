"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { z } from "zod";
import { ShieldCheck, UserPlus } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { isPublicLiveMode } from "@/lib/demo-data";
import { ApiError } from "@/lib/api";
import { Button, Card, Input } from "@/components/ui/primitives";

const registerSchema = z.object({
  display_name: z.string().min(2, "Display name must be at least 2 characters."),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters."),
  workspace_name: z.string().optional(),
});

export default function RegisterPage() {
  const router = useRouter();
  const { register, user } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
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
    const parsed = registerSchema.safeParse({
      display_name: displayName,
      email,
      password,
      workspace_name: workspaceName.trim() || undefined,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message || "Invalid registration details.");
      return;
    }
    setSubmitting(true);
    try {
      await register(parsed.data);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed.");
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
              Create your local account and initial owner workspace
            </p>
          </div>
        </div>

        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2 border-b border-border pb-3">
            <UserPlus className="h-4 w-4 text-accent-muted" />
            <h2 className="text-sm font-semibold text-text-primary">Create Account</h2>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 rounded border border-red-800/70 bg-red-950/50 px-3 py-2 text-xs text-red-200"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label htmlFor="display_name" className="mb-1 block text-xs font-medium text-text-secondary">
                Full Name
              </label>
              <Input
                id="display_name"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Dr. Jordan Patel"
              />
            </div>
            <div>
              <label htmlFor="email" className="mb-1 block text-xs font-medium text-text-secondary">
                Email Address
              </label>
              <Input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="jordan@organization.local"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-xs font-medium text-text-secondary">
                Password (min. 8 characters)
              </label>
              <Input
                id="password"
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
              />
            </div>
            <div>
              <label htmlFor="workspace_name" className="mb-1 block text-xs font-medium text-text-secondary">
                Initial Workspace Name (optional)
              </label>
              <Input
                id="workspace_name"
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder="Synthetic QA Operations"
              />
            </div>

            <Button type="submit" disabled={submitting} className="w-full">
              {submitting ? "Creating Account..." : "Register & Enter Workspace"}
            </Button>
          </form>

          <div className="mt-4 border-t border-border pt-3 text-center text-xs text-text-secondary">
            Already registered?{" "}
            <Link href="/login" className="font-medium text-accent-muted hover:underline">
              Sign In
            </Link>
          </div>
        </Card>
      </div>
    </div>
  );
}
