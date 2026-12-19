import path from "node:path";
import { expect, test } from "@playwright/test";

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const SCREENSHOTS_DIR = path.join(REPO_ROOT, "docs", "screenshots");
const LIVE_BASE = process.env.CIPHER_LIVE_URL || "http://localhost:3000";

test.use({ baseURL: LIVE_BASE });

test.describe("Cipher Live Public Demonstration", () => {
  test("Visitor navigates all 7 demo sections, jumps from citation to PDF page, and inspects ranking traces", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });

    // 1. Overview hero & benchmark highlights (no login required)
    await page.goto("/demo");
    await expect(
      page.getByRole("heading", { name: /Verifiable Document Intelligence/i })
    ).toBeVisible();
    await expect(page.getByText("105 PDFs", { exact: true })).toBeVisible();
    await expect(page.getByText("9 Docs", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: /Workspace Settings/i })).toHaveCount(0);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "demo-home.png"), fullPage: false });

    // 2. Documents explorer & real PDF.js canvas rendering
    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/documents/);
    await expect(page.getByText("01_digital_coa_novabiologics.pdf").first()).toBeVisible();
    await page.locator("canvas").first().waitFor({ state: "visible", timeout: 20_000 });
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-documents.png"),
      fullPage: false,
    });

    // 3. Intelligence explorer, answer, citations & cross-strategy trace
    await page.getByRole("link", { name: "Intelligence", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/intelligence/);
    await expect(page.getByText("Exact Identifier Lookup").first()).toBeVisible();
    await expect(page.getByText(/Evidence & Claim Verification/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-intelligence.png"),
      fullPage: false,
    });

    // Expand Retrieval Trace panel & capture trace screenshot
    await page.getByText("Retrieval Pipeline Inspector").click();
    await expect(page.getByText(/Ranking & Score Comparison/i)).toBeVisible();
    await page.getByRole("button", { name: /Hybrid RRF/i }).click();
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "demo-trace.png"), fullPage: false });

    // Verify citation click navigates straight to /demo/documents?doc=...&page=...
    await page.getByRole("link", { name: /Open Page /i }).first().click();
    await expect(page).toHaveURL(/\/demo\/documents\?doc=.*page=/);
    await page.locator("canvas").first().waitFor({ state: "visible", timeout: 20_000 });

    // 4. Compliance filtering & disclaimer
    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/compliance/);
    await expect(page.getByText(/Demonstration Policy Disclaimer/i)).toBeVisible();
    await page.locator("select").first().selectOption("high");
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

    // 6. Architecture & Walkthrough
    await page.getByRole("link", { name: "Architecture", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/architecture/);
    await expect(page.getByText(/Free Hosting Feasibility Assessment/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOTS_DIR, "demo-architecture.png"),
      fullPage: false,
    });

    await page.getByRole("link", { name: "Video Walkthrough", exact: true }).click();
    await expect(page).toHaveURL(/\/demo\/walkthrough/);
    await expect(page.getByText(/Timed Walkthrough Chapter Sequence/i)).toBeVisible();
  });

  test("Handles missing demo fixture gracefully and remains responsive on mobile", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.route("**/demo-data/overview.json", (route) =>
      route.fulfill({ status: 404, body: "Not found" })
    );
    await page.goto("/demo");
    await expect(page.getByText(/Unable to load public demo fixture/i)).toBeVisible();
    await expect(page.getByLabel("Open navigation")).toBeVisible();
  });

  test("In standalone NEXT_PUBLIC_APP_MODE=live, private Core routes redirect to /demo", async ({
    page,
  }) => {
    test.skip(
      !process.env.CIPHER_LIVE_URL,
      "Set CIPHER_LIVE_URL when running standalone live Next.js server"
    );
    await page.goto("/");
    await expect(page.getByText("CIPHER").first()).toBeVisible();
    await expect(page.getByText("LIVE").first()).toBeVisible();

    await page.goto("/settings");
    await expect(page).toHaveURL(/\/demo/);

    await page.goto("/login");
    await expect(page).toHaveURL(/\/demo/);
  });
});
