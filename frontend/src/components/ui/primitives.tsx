"use client";

import React from "react";
import { clsx } from "clsx";
import { AlertCircle, Inbox, X } from "lucide-react";

export function cn(...inputs: Array<string | undefined | null | false>) {
  return clsx(inputs);
}

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "cipher-card-specular rounded-xl border border-violet-300/15 bg-surface/90 transition-colors duration-150",
        className
      )}
    >
      {children}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
}) {
  const variants = {
    primary:
      "bg-accent text-white hover:bg-accent-vibrant border border-violet-300/30 shadow-[inset_0_1px_0_rgba(255,255,255,0.2),0_10px_28px_rgba(109,40,217,0.45)] disabled:opacity-50",
    secondary:
      "bg-obsidian/90 text-text-primary hover:bg-surface-elevated border border-violet-300/20 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] disabled:opacity-50",
    ghost:
      "bg-transparent text-text-secondary hover:text-text-primary hover:bg-surface-elevated/80 border border-transparent disabled:opacity-50",
    danger:
      "bg-red-950/70 text-red-200 hover:bg-red-900/80 border border-red-800/70 disabled:opacity-50",
  };
  const sizes = {
    sm: "h-8 px-2.5 text-xs",
    md: "h-9 px-3.5 text-sm",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-muted",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export type BadgeTone = "neutral" | "blue" | "green" | "amber" | "red";

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  const tones: Record<BadgeTone, string> = {
    neutral: "border-violet-300/15 bg-surface-elevated text-text-secondary",
    blue: "border-violet-300/25 bg-violet-500/15 text-violet-200",
    green: "border-emerald-500/25 bg-emerald-500/10 text-emerald-300",
    amber: "border-amber-500/25 bg-amber-500/10 text-amber-300",
    red: "border-red-500/25 bg-red-500/10 text-red-300",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium tracking-tight",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Input({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "h-9 w-full rounded border border-border-strong bg-canvas px-3 text-sm text-text-primary placeholder:text-text-muted focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent",
        className
      )}
      {...props}
    />
  );
}

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "h-9 rounded border border-border-strong bg-canvas px-2.5 text-sm text-text-primary focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded bg-surface-elevated", className)} />;
}

export function ErrorBanner({
  message,
  onRetry,
  className,
}: {
  message: string;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-center justify-between gap-3 rounded-md border border-red-800/60 bg-red-950/40 px-4 py-3 text-sm text-red-200",
        className
      )}
    >
      <div className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-border-strong bg-surface/50 px-6 py-12 text-center">
      <Inbox className="mb-3 h-8 w-8 text-text-muted" />
      <h3 className="text-sm font-semibold text-text-primary">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-text-secondary">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-lg rounded-md border border-border-strong bg-surface shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-text-primary">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded p-1 text-text-muted hover:bg-surface-elevated hover:text-text-primary"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export function statusTone(status?: string | null): BadgeTone {
  const s = (status || "unknown").toUpperCase();
  if (["PROCESSED", "INDEXED", "SUCCEEDED", "SUPPORTED", "APPROVED", "VALID_REFERENCE"].includes(s)) {
    return "green";
  }
  if (["NEEDS_REVIEW", "PARTIALLY_SUPPORTED", "QUEUED", "RUNNING", "INDEXING", "OPEN", "MEDIUM", "CORRECTED"].includes(s)) {
    return "amber";
  }
  if (["FAILED", "HIGH", "CRITICAL", "CONTRADICTED", "UNSUPPORTED", "REJECTED", "REJECTED_INVALID_CITATION", "INSUFFICIENT_EVIDENCE"].includes(s)) {
    return "red";
  }
  return "neutral";
}
