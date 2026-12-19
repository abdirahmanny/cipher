import path from "node:path";
import { expect, test } from "@playwright/test";

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const SCREENSHOTS_DIR = path.join(REPO_ROOT, "docs", "screenshots");
const ARTIFACT_DIR =
  "C:/Users/abdir/.gemini/antigravity/brain/4df69d3a-cfd3-4a2b-947b-03cafb26743c";
const LIVE_BASE = process.env.CIPHER_LIVE_URL || "http://localhost:3000";

test.use({ baseURL: LIVE_BASE });

test.describe("Cipher Live Public Demonstration", () => {
  test("Visitor explores dedicated minimal homepage, Overview dashboard, and all showcase sections", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });

    // 0. Dedicated Minimal Homepage (/ in Live mode, /demo/home in Core mode)
    const homeUrl = process.env.CIPHER_LIVE_URL ? "/" : "/demo/home";
    await page.goto(homeUrl);
    await expect(
      page.getByRole("heading", { name: "Intelligence beyond the document." })
    ).toBeVisible();
    await expect(
      page.getByText("Extract, retrieve, and uncover insights from complex documents.")
    ).toBeVisible();
    await expect(page.getByRole("button", { name: /Explore Cipher/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /Watch Walkthrough/i })).toBeVisible();
    // Ensure no benchmark tables or metric panels pollute the minimal homepage
    await expect(page.getByText("Retrieval Accuracy by Strategy")).toHaveCount(0);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "homepage-desktop.png"), fullPage: false });
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "demo-home.png"), fullPage: false });

    // 1. Overview Dashboard (/demo)
    await page.goto("/demo");
    await expect(page.getByRole("heading", { name: "Cipher", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /Explore Intelligence/i })).toBeVisible();
    await expect(page.getByText("1.000")).toBeVisible();
    await expect(page.getByRole("link", { name: /Workspace Settings/i })).toHaveCount(0);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "demo-overview.png"), fullPage: false });

    // 2. Documents split workspace + real PDF.js rendering
    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/documents/);
    await expect(page.getByText("01_digital_coa_novabiologics.pdf").first()).toBeVisible();
    await page.locator("canvas").first().waitFor({ state: "visible", timeout: 20_000 });
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-documents.png"),
      fullPage: false,
    });

    // 3. Intelligence AI workspace -> citations -> expandable retrieval trace
    await page.getByRole("link", { name: "Intelligence", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/intelligence/);
    await expect(page.getByText("Exact Identifier Lookup").first()).toBeVisible();
    await expect(page.getByText(/Evidence & Claim Verification/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-intelligence.png"),
      fullPage: false,
    });

    // Expand Retrieval Strategy & Pipeline Trace + switch strategy
    await page.getByRole("button", { name: /Retrieval Strategy & Pipeline Trace/i }).click();
    await expect(page.getByText(/Top Ranked Candidates/i)).toBeVisible();
    await page.getByRole("button", { name: /Hybrid RRF/i }).click();
    await page.getByText(/Top Ranked Candidates/i).scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "demo-trace.png"), fullPage: false });

    // Verify citation click navigates straight to /demo/documents?doc=...&page=...
    await page.getByRole("link", { name: /Open Page /i }).first().click();
    await expect(page).toHaveURL(/\/demo\/documents\?doc=.*page=/);
    await page.locator("canvas").first().waitFor({ state: "visible", timeout: 20_000 });

    // 4. Compliance table & filtering
    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/compliance/);
    await expect(page.getByText(/Demonstration Policy Disclaimer/i)).toBeVisible();
    await page.getByLabel("Filter by severity").selectOption("high");
    await expect(page.getByRole("button", { name: /EXPIRED_DOCUMENT/i })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-compliance.png"),
      fullPage: false,
    });

    // 5. Evaluation Lab 5 tabs
    await page.getByRole("link", { name: "Evaluation", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/evaluation/);
    await expect(page.getByText(/Held-Out Retrieval Quality/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-evaluation.png"),
      fullPage: false,
    });
    await page.getByRole("button", { name: /2\. Generation/i }).click();
    await expect(page.getByText(/Live Gemini Generation Verification/i)).toBeVisible();
    await page.getByRole("button", { name: /5\. System Performance/i }).click();
    await expect(page.getByText(/Bounded Retrieval Cache Benchmark/i)).toBeVisible();

    // 6. Architecture & Walkthrough (bottom utility link)
    await page.getByRole("link", { name: "Architecture", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/architecture/);
    await expect(page.getByText(/Free Hosting Feasibility Assessment/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-architecture.png"),
      fullPage: false,
    });

    await page.getByRole("link", { name: "Walkthrough", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/walkthrough/);
    await expect(page.getByText(/Timed Walkthrough Chapter Sequence/i)).toBeVisible();
  });

  test("Validates typography, responsive homepage mobile capture, and zero horizontal overflow across viewports", async ({
    page,
  }) => {
    const viewports = [
      { width: 1440, height: 900 },
      { width: 1280, height: 800 },
      { width: 768, height: 1024 },
      { width: 390, height: 844 },
    ];

    const homeUrl = process.env.CIPHER_LIVE_URL ? "/" : "/demo/home";
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(homeUrl);
    await expect(
      page.getByRole("heading", { name: "Intelligence beyond the document." })
    ).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "homepage-mobile.png"), fullPage: false });

    for (const route of [homeUrl, "/demo", "/demo/intelligence", "/demo/documents", "/demo/compliance", "/demo/evaluation"]) {
      for (const vp of viewports) {
        await page.setViewportSize(vp);
        await page.goto(route);
        await page.waitForLoadState("networkidle");

        const metrics = await page.evaluate(() => {
          const bodyFont = window.getComputedStyle(document.body).fontFamily;
          return {
            bodyFont,
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
          };
        });
        expect(metrics.bodyFont.toLowerCase()).toContain("inter");
        expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.innerWidth + 2);
      }
    }
  });

  test("Handles missing demo fixture gracefully on mobile", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.route("**/demo-data/overview.json", (route) =>
      route.fulfill({ status: 404, body: "Not found" })
    );
    await page.goto("/demo");
    await expect(page.getByText(/Unable to load public demo fixture/i)).toBeVisible();
    await expect(page.getByLabel("Open navigation")).toBeVisible();
  });

  test("In standalone NEXT_PUBLIC_APP_MODE=live, Homepage CTA opens Intelligence and private routes redirect home", async ({
    page,
  }) => {
    test.skip(
      !process.env.CIPHER_LIVE_URL,
      "Set CIPHER_LIVE_URL when running standalone live Next.js server"
    );
    await page.goto("/");
    await page.getByRole("button", { name: /Explore Cipher/i }).click();
    await expect(page).toHaveURL(/\/demo\/intelligence/);

    await page.goto("/settings");
    await expect(page).toHaveURL("/");

    await page.goto("/login");
    await expect(page).toHaveURL("/");
  });
});
