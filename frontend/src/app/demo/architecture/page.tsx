"use client";

import React from "react";
import { DemoShell } from "@/components/demo/DemoShell";
import { ArchitectureDiagram } from "@/components/demo/ArchitectureDiagram";
import { Badge, Card } from "@/components/ui/primitives";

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
      title="System Architecture & Zero-Cost Design"
      subtitle="Modular monolith engineering decisions, free-tier hosting evaluation, and sanitized public data pipeline."
    >
      <div className="space-y-4">
        <ArchitectureDiagram />

        <Card className="p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Free Hosting Feasibility Assessment ($0 Constraint)
              </h2>
              <p className="text-[11px] text-text-muted">
                Why Cipher intentionally separates Cipher Core (full Docker stack) from Cipher Live (Vercel showcase).
              </p>
            </div>
            <Badge tone="blue">Measured Memory Footprint</Badge>
          </div>
          <div className="overflow-x-auto rounded border border-border">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-canvas font-mono text-[11px] text-text-muted">
                <tr>
                  <th className="px-3 py-2">Platform</th>
                  <th className="px-3 py-2">Cost</th>
                  <th className="px-3 py-2">Verified Limits</th>
                  <th className="px-3 py-2">Compatibility with Cipher</th>
                  <th className="px-3 py-2">Verdict</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border font-sans">
                {HOSTING_MATRIX.map((row) => (
                  <tr key={row.platform}>
                    <td className="px-3 py-2.5 font-medium text-text-primary">{row.platform}</td>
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
        </Card>

        <Card className="p-4 text-xs">
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-text-secondary">
            Sanitized Public Fixture Methodology (`scripts/export_public_demo.py`)
          </h2>
          <p className="leading-relaxed text-text-secondary">
            Public JSON fixtures in <code className="text-accent-muted">/demo-data/*.json</code> and PDFs in{" "}
            <code className="text-accent-muted">/demo-pdfs/*.pdf</code> are generated deterministically from synthetic
            Cipher Core records, scrubbed of internal filesystem paths, workspace secrets, user emails, session
            hashes, and credential strings, and validated against automated allowlists prior to build.
          </p>
        </Card>
      </div>
    </DemoShell>
  );
}
