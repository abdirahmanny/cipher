import path from "node:path";
import { expect, test } from "@playwright/test";

const ARTIFACT_DIR =
  "C:/Users/abdir/.gemini/antigravity/brain/4df69d3a-cfd3-4a2b-947b-03cafb26743c";

test.describe("Intelligence Workspace & 5-Tab Evaluation Dashboard", () => {
  test("Owner runs hybrid RAG query, inspects trace/citation, and explores all 5 Evaluation tabs", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.locator("#email").fill("owner@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");

    await page.getByRole("link", { name: "Intelligence", exact: true }).click();
    await expect(page).toHaveURL("/intelligence");

    // Verify adaptive option is exposed cleanly alongside Phase 3 strategies
    await expect(page.getByLabel("Retrieval strategy").locator('option[value="adaptive"]')).toHaveCount(1);
    await page.getByLabel("Retrieval strategy").selectOption("hybrid_rrf");
    await page.getByLabel("Semantic verification mode").selectOption("deterministic");

    await page
      .getByPlaceholder(/Ask a question grounded strictly/i)
      .fill("What is the Assay Purity HPLC result and batch number for COA-NVB-2026-014?");
    await page.getByRole("button", { name: /Run Query/i }).click();

    await expect(page.getByText(/Evidence & Claim Verification/i)).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText(/Valid Reference/i).first()).toBeVisible();
    await expect(page.getByText(/Retrieval Pipeline Inspector/i)).toBeVisible();

    await page.getByText(/Retrieval Pipeline Inspector/i).click();
    await expect(page.getByText(/Stage Execution & Latencies/i)).toBeVisible();
    await expect(page.getByText(/Candidate Counts/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-intelligence.png"), fullPage: true });

    await page.getByRole("link", { name: /Open Page 1/i }).first().click();
    await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+\?page=1/);
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 30_000 });

    // Explore all 5 Evaluation Lab tabs
    await page.getByRole("link", { name: "Evaluation", exact: true }).click();
    await expect(page).toHaveURL("/evaluation");
    await expect(page.getByText(/Held-Out Retrieval Accuracy Across Strategies/i)).toBeVisible({ timeout: 20_000 });
    await page.waitForTimeout(500);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-evaluation.png"), fullPage: true });

    await page.getByRole("button", { name: "Generation", exact: true }).click();
    await expect(page.getByText(/Generation & Verification Ablation Matrix/i)).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-evaluation-gen.png"), fullPage: false });

    await page.getByRole("button", { name: "Document Intelligence", exact: true }).click();
    await expect(page.getByText(/Sequential OCR Engine Benchmark/i)).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-evaluation-di.png"), fullPage: false });

    await page.getByRole("button", { name: "Compliance", exact: true }).click();
    await expect(page.getByText(/Per-Rule Deterministic Precision/i)).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-evaluation-comp.png"), fullPage: false });

    await page.getByRole("button", { name: "System Performance", exact: true }).click();
    await expect(page.getByText(/Bounded In-Process Cache Benchmark/i)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/Live Backend Telemetry Snapshot/i)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/documents_list c=10/i)).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-evaluation-sys.png"), fullPage: false });
  });
});
