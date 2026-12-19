"use client";

import React from "react";
import { DemoShell } from "@/components/demo/DemoShell";
import { ArchitectureDiagram } from "@/components/demo/ArchitectureDiagram";
import { Badge } from "@/components/ui/primitives";

const HOSTING_MATRIX = [
  {
    platform: "Vercel Hobby (Selected for Cipher Live)",
    cost: "$0 / mo",
    limits: "2 GB SSR/Node, 100 GB bandwidth, 1M CDN reqs",
    fit: "Fits Next.js App Router + static PDFs/JSON (~0.9 MB bundle)",
    verdict: "Selected",
  },
  {
    platform: "Render Free Web Service + Postgres",
    cost: "$0 / mo",
    limits: "512 MB RAM, 15-min idle sleep, 30-day Postgres expiry",
    fit: "Fails Cipher Core (1.154 GiB post-load / 4.15 GiB PaddleOCR RSS)",
    verdict: "Insufficient RAM",
  },
  {
    platform: "Railway Free Trial",
    cost: "$1/mo free credit (no card)",
    limits: "500 MB RAM, $1 usage cap, sleeps cleanly past cap",
    fit: "Exceeds 500 MB RAM immediately upon PyTorch + BGE load",
    verdict: "Insufficient RAM",
  },
  {
    platform: "Fly.io Free Allowance",
    cost: "Card required / legacy hobby",
    limits: "256 MB shared VM; container image >4 GB slow pull",
    fit: "Violates zero-card constraint & insufficient memory",
    verdict: "Infeasible",
  },
];

export default function DemoArchitecturePage() {
  return (
    <DemoShell
      title="Architecture"
      subtitle="Modular monolith layout, free-tier hosting evaluation, and sanitization boundary."
    >
      <div className="space-y-4">
        <ArchitectureDiagram />

        <div className="overflow-hidden rounded-lg border border-border bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
            <div>
              <h2 className="text-xs font-medium text-text-primary">
                Free Hosting Feasibility Assessment
              </h2>
              <p className="text-[11px] text-text-muted">
                Hardware memory constraints determining the Core vs. Live split.
              </p>
            </div>
            <Badge tone="blue">Measured Docker RSS</Badge>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border font-mono text-[11px] text-text-muted">
                <tr>
                  <th className="px-4 py-2.5">Platform</th>
                  <th className="px-3 py-2.5">Cost</th>
                  <th className="px-3 py-2.5">Verified Limits</th>
                  <th className="px-3 py-2.5">Compatibility</th>
                  <th className="px-3 py-2.5">Verdict</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {HOSTING_MATRIX.map((row) => (
                  <tr key={row.platform} className="hover:bg-surface-elevated/50">
                    <td className="px-4 py-2.5 font-medium text-text-primary">{row.platform}</td>
                    <td className="px-3 py-2.5 font-mono text-[11px]">{row.cost}</td>
                    <td className="px-3 py-2.5 text-[11px] text-text-secondary">{row.limits}</td>
                    <td className="px-3 py-2.5 text-[11px] text-text-secondary">{row.fit}</td>
                    <td className="px-3 py-2.5">
                      <Badge tone={row.verdict === "Selected" ? "green" : "amber"}>{row.verdict}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4 text-xs">
          <h2 className="mb-1.5 font-medium text-text-primary">
            Public Export Sanitization (<code className="font-mono text-accent-muted">scripts/export_public_demo.py</code>)
          </h2>
          <p className="leading-relaxed text-text-secondary">
            Static fixtures in <code className="font-mono text-accent-muted">/demo-data/*.json</code> and PDFs in{" "}
            <code className="font-mono text-accent-muted">/demo-pdfs/*.pdf</code> are exported deterministically from
            Cipher Core, stripped of local filesystem paths, emails, password/token hashes, and credential strings, and
            verified against allowlists and SHA-256 PDF checksums prior to build.
          </p>
        </div>
      </div>
    </DemoShell>
  );
}
