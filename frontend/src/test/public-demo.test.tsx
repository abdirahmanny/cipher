import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { DemoShell } from "@/components/demo/DemoShell";
import { demoData, isPublicLiveMode } from "@/lib/demo-data";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/demo",
}));

describe("Cipher Live public demo modules", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    delete process.env.NEXT_PUBLIC_APP_MODE;
  });

  it("reads NEXT_PUBLIC_APP_MODE flag cleanly without leaking Core auth", () => {
    expect(isPublicLiveMode()).toBe(false);
    process.env.NEXT_PUBLIC_APP_MODE = "live";
    expect(isPublicLiveMode()).toBe(true);

    render(
      <DemoShell title="Cipher Live">
        <div>Public body</div>
      </DemoShell>
    );

    expect(screen.getByText("Home")).toBeInTheDocument();
    expect(screen.getByText("Overview")).toBeInTheDocument();
    expect(screen.getByText("Documents")).toBeInTheDocument();
    expect(screen.getByText("Intelligence")).toBeInTheDocument();
    expect(screen.getByText("Compliance")).toBeInTheDocument();
    expect(screen.getByText("Evaluation")).toBeInTheDocument();
    expect(screen.getByText("Architecture")).toBeInTheDocument();
    expect(screen.getByText("Walkthrough")).toBeInTheDocument();
    expect(screen.queryByText(/Switch to Cipher Core Login/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Settings/i)).not.toBeInTheDocument();
  });

  it("loads static demo fixtures from /demo-data/*.json and errors loudly on failures", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          fixture_version: "cipher-public-demo-v1",
          showcase_metrics: { total_documents: 9 },
        }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 404,
      });
    vi.stubGlobal("fetch", fetchMock);

    const overview = await demoData.overview();
    expect(overview.fixture_version).toBe("cipher-public-demo-v1");
    expect(fetchMock).toHaveBeenCalledWith("/demo-data/overview.json", { cache: "force-cache" });

    await expect(demoData.documents()).rejects.toThrow(/HTTP 404/i);
  });
});
