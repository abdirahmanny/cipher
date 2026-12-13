import type {
  DemoDocumentItem,
  DemoFindingItem,
  DemoIntelligenceItem,
  DemoOverviewPayload,
} from "@/types/demo";

export function isPublicLiveMode(): boolean {
  return process.env.NEXT_PUBLIC_APP_MODE === "live";
}

export const GITHUB_REPO_URL = "https://github.com/abdirahmanny/cipher";
export const WALKTHROUGH_VIDEO_URL =
  process.env.NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL?.trim() || "";

async function loadDemoJson<T>(name: string): Promise<T> {
  const resp = await fetch(`/demo-data/${name}.json`, { cache: "force-cache" });
  if (!resp.ok) {
    throw new Error(`Unable to load public demo fixture '${name}.json' (HTTP ${resp.status}).`);
  }
  const data = (await resp.json()) as unknown;
  if (!data || typeof data !== "object") {
    throw new Error(`Public demo fixture '${name}.json' returned malformed JSON.`);
  }
  return data as T;
}

export const demoData = {
  overview: () => loadDemoJson<DemoOverviewPayload>("overview"),
  documents: () =>
    loadDemoJson<{ fixture_version: string; items: DemoDocumentItem[] }>("documents"),
  intelligence: () =>
    loadDemoJson<{ fixture_version: string; items: DemoIntelligenceItem[] }>("intelligence"),
  compliance: () =>
    loadDemoJson<{ fixture_version: string; items: DemoFindingItem[] }>("compliance"),
  evaluation: () =>
    loadDemoJson<{
      fixture_version: string;
      exported_at: string;
      phase5: Record<string, unknown>;
      phase3_reference: Record<string, unknown>;
    }>("evaluation"),
};
