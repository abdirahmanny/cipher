"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Clock, ExternalLink, FileCheck, PlaySquare, Video } from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { GITHUB_REPO_URL, WALKTHROUGH_VIDEO_URL } from "@/lib/demo-data";

const WALKTHROUGH_TIMELINE = [
  { time: "0:00", title: "Cipher Overview & Architecture", detail: "Docker stack, Postgres 16 + pgvector, and RBAC login boundary." },
  { time: "0:25", title: "Live PDF Upload & Tesseract OCR", detail: "Ingest synthetic mixed digital + scanned SDS (`doc_055`), deduplicate SHA-256, run OCR on Page 2." },
  { time: "0:55", title: "Document Detail & Provenance", detail: "Split-pane PDF.js viewer synchronized with extracted fields, segments, and page tokens." },
  { time: "1:20", title: "Deterministic Compliance Triage", detail: "Inspect expired certificates and conflicting specification rules with human review audit log." },
  { time: "1:45", title: "Hybrid RRF + BGE Reranked RAG", detail: "Compare keyword/vector/hybrid ranking trace and click validated claim citations to exact PDF pages." },
  { time: "2:20", title: "Evaluation Lab & Trade-offs", detail: "Review 105-doc benchmarks, live Gemini citation correctness, and Cipher Live public mode." },
];

function getEmbedUrl(raw: string): { kind: "youtube" | "mp4" | "none"; src: string } {
  const url = raw.trim();
  if (!url) return { kind: "none", src: "" };
  try {
    const u = new URL(url);
    if (u.hostname.includes("youtube.com")) {
      const v = u.searchParams.get("v");
      if (v) return { kind: "youtube", src: `https://www.youtube-nocookie.com/embed/${v}` };
      if (u.pathname.startsWith("/embed/")) return { kind: "youtube", src: url };
    }
    if (u.hostname === "youtu.be" && u.pathname.length > 1) {
      return { kind: "youtube", src: `https://www.youtube-nocookie.com/embed${u.pathname}` };
    }
  } catch {
    // Allow relative public asset path such as /walkthrough.mp4
  }
  return { kind: "mp4", src: url };
}

export default function DemoWalkthroughPage() {
  const media = getEmbedUrl(WALKTHROUGH_VIDEO_URL);

  return (
    <DemoShell
      title="Cipher Core Video Walkthrough"
      subtitle="Prepared 2–3 minute end-to-end demonstration of live Docker ingestion, OCR, RAG, and RBAC."
    >
      <div className="space-y-4">
        <Card className="overflow-hidden border-blue-500/30 p-0">
          {media.kind === "youtube" ? (
            <div className="aspect-video w-full bg-black">
              <iframe
                src={media.src}
                title="Cipher Core End-to-End Walkthrough"
                className="h-full w-full"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                allowFullScreen
              />
            </div>
          ) : media.kind === "mp4" ? (
            <div className="aspect-video w-full bg-black">
              <video
                src={media.src}
                poster="/demo-walkthrough-poster.svg"
                controls
                preload="metadata"
                className="h-full w-full"
              >
                <track kind="captions" label="English captions" default />
                Your browser does not support HTML5 video playback.
              </video>
            </div>
          ) : (
            <div className="relative bg-canvas">
              <Image
                src="/demo-walkthrough-poster.svg"
                alt="Cipher Core Video Walkthrough Preview"
                width={1280}
                height={720}
                className="aspect-video w-full object-cover opacity-90"
                priority
              />
              <div className="border-t border-border bg-surface p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-start gap-2.5 text-xs">
                    <Video className="mt-0.5 h-4 w-4 shrink-0 text-accent-muted" />
                    <div>
                      <div className="font-semibold text-text-primary">
                        Walkthrough Player Ready (`NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL` not yet linked)
                      </div>
                      <p className="mt-0.5 text-[11px] text-text-secondary">
                        After recording using <code className="text-accent-muted">docs/VIDEO_WALKTHROUGH_GUIDE.md</code>
                        , set <code className="text-accent-muted">NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL</code> to your
                        unlisted YouTube or MP4 link in Vercel to enable instant embedded playback. Meanwhile, every
                        stage covered in the video can be explored interactively below in Cipher Live.
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link href="/demo/documents">
                      <Button variant="primary" size="sm">
                        <FileCheck className="h-3.5 w-3.5" />
                        Explore Live Fixtures Now
                      </Button>
                    </Link>
                    <a href={`${GITHUB_REPO_URL}/blob/main/docs/VIDEO_WALKTHROUGH_GUIDE.md`} target="_blank" rel="noreferrer">
                      <Button variant="secondary" size="sm">
                        <ExternalLink className="h-3.5 w-3.5" />
                        Recording Script
                      </Button>
                    </a>
                  </div>
                </div>
              </div>
            </div>
          )}
        </Card>

        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <PlaySquare className="h-4 w-4 text-accent-muted" />
              <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Timed Walkthrough Chapter Sequence (2m 45s Target)
              </h2>
            </div>
            <Badge tone="blue">1920×1080 H.264 Ready</Badge>
          </div>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2 lg:grid-cols-3">
            {WALKTHROUGH_TIMELINE.map((step) => (
              <div key={step.time} className="rounded border border-border bg-canvas p-3 text-xs">
                <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-accent-muted">
                  <Clock className="h-3 w-3" />
                  {step.time}
                </div>
                <div className="mt-1 font-semibold text-text-primary">{step.title}</div>
                <p className="mt-1 text-[11px] text-text-secondary">{step.detail}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </DemoShell>
  );
}
