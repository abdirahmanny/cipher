import path from "node:path";
import { expect, test } from "@playwright/test";

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const ARTIFACT_DIR =
  "C:/Users/abdir/.gemini/antigravity/brain/4df69d3a-cfd3-4a2b-947b-03cafb26743c";
const DEMO_WS_ID = "197b235d-16e5-4f13-89a2-1e53e1995d00";

test.describe.serial("Cipher Phase 4 Full-Stack End-to-End Verification", () => {
  test("1-14: Full owner workflow, Viewer RBAC, populated cross-workspace isolation, and logout", async ({
    page,
  }) => {
    const uniq = Date.now();
    const regEmail = `e2e.owner.${uniq}@cipher.local`;
    const regPass = "CipherE2ePass!2026";
    const regWsName = `E2E Ops ${uniq}`;

    // 1. Register new user & create initial Owner workspace
    await page.goto("/register");
    await expect(page.getByRole("heading", { name: /Create Account/i })).toBeVisible();
    await page.locator("#display_name").fill("E2E QA Owner");
    await page.locator("#email").fill(regEmail);
    await page.locator("#password").fill(regPass);
    await page.locator("#workspace_name").fill(regWsName);
    await page.getByRole("button", { name: /Register & Enter Workspace/i }).click();

    await expect(page).toHaveURL("/");
    await expect(page.getByRole("heading", { name: "Operational Overview" })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("OWNER", { exact: true })).toBeVisible();

    // 2. Upload two synthetic PDFs (valid digital COA + expired certificate with findings)
    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page).toHaveURL("/documents");

    const coaPath = path.join(REPO_ROOT, "sample_documents", "01_digital_coa_novabiologics.pdf");
    const expiredPath = path.join(REPO_ROOT, "sample_documents", "08_expired_vendor_certificate.pdf");

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles([coaPath, expiredPath]);

    // 3. Observe processing & indexing completion (status=PROCESSED & INDEXED)
    await expect(page.getByText("01_digital_coa_novabiologics.pdf").first()).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText("08_expired_vendor_certificate.pdf").first()).toBeVisible({
      timeout: 30_000,
    });

    await expect
      .poll(
        async () => {
          const text = await page.locator("table").innerText();
          const processedCount = (text.match(/(?:PROCESSED|NEEDS_REVIEW)/g) || []).length;
          const indexedCount = (text.match(/INDEXED/g) || []).length;
          return processedCount >= 2 && indexedCount >= 2;
        },
        { timeout: 60_000, intervals: [1500] }
      )
      .toBeTruthy();

    // Verify cross-workspace UI isolation: demo document from cipher-demo must NOT appear here
    await expect(page.locator("table")).not.toContainText("15_adversarial_injection_notice.pdf");

    // 4. Inspect processed document & verify PDF.js viewer renders
    await page
      .locator("tr", { hasText: "01_digital_coa_novabiologics.pdf" })
      .getByTitle("Inspect Document")
      .click();
    await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/);
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/Page 1 of/i)).toBeVisible();

    // Check metadata tab
    await page.getByRole("button", { name: /Metadata/i }).click();
    await expect(page.getByText(/doc_identifier|COA/i).first()).toBeVisible();

    // 5. Navigate to Intelligence Workspace & execute real RAG query (hybrid_rrf + deterministic verification)
    await page.getByRole("link", { name: "Intelligence", exact: true }).click();
    await expect(page).toHaveURL("/intelligence");

    await page
      .getByLabel("Retrieval strategy")
      .selectOption("hybrid_rrf");
    await page
      .getByLabel("Semantic verification mode")
      .selectOption("deterministic");

    await page
      .getByPlaceholder(/Ask a question grounded strictly/i)
      .fill("What is the Assay Purity HPLC result and batch number for COA-NVB-2026-014?");
    await page.getByRole("button", { name: /Run Query/i }).click();

    await expect(page.getByText(/Evidence & Claim Verification/i)).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText(/Valid Reference/i).first()).toBeVisible();
    await expect(page.getByText(/Retrieval Pipeline Inspector/i)).toBeVisible();

    // 6. Expand Retrieval Trace Inspector and verify real backend metrics
    await page.getByText(/Retrieval Pipeline Inspector/i).click();
    await expect(page.getByText(/Stage Execution & Latencies/i)).toBeVisible();
    await expect(page.getByText(/Candidate Counts/i)).toBeVisible();

    // 7. Navigate from citation back to cited document page
    await page.getByRole("link", { name: /Open Page 1/i }).first().click();
    await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+\?page=1/);
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 30_000 });

    // 8. Compliance Center: review & update deterministic finding
    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page).toHaveURL("/compliance");
    await expect(
      page.getByText(/NOT legally authoritative regulatory determinations/i)
    ).toBeVisible();
    await page.getByRole("button", { name: /^Review$/i }).first().click();
    await expect(page.getByRole("heading", { name: /Review Finding:/i })).toBeVisible();
    await page.getByLabel("Review status decision").selectOption("APPROVED");
    await page.getByPlaceholder(/Document QA review rationale/i).fill("Verified expired certificate in E2E.");
    await page.getByRole("button", { name: /Save Review Decision/i }).click();
    await expect(page.getByText("Verified expired certificate in E2E.")).toBeVisible();

    // 9. Populated cross-workspace API isolation check from authenticated context
    const crossWsStatus = await page.evaluate(async (targetWsId) => {
      const res = await fetch("/api/v1/documents", {
        credentials: "include",
        headers: { "X-Workspace-Id": targetWsId },
      });
      return res.status;
    }, DEMO_WS_ID);
    expect(crossWsStatus).toBe(403);

    // 10. Sign out and verify protected route redirects to /login
    await page.getByRole("button", { name: /Sign Out/i }).click();
    await expect(page).toHaveURL("/login");
    await page.goto("/documents");
    await expect(page).toHaveURL("/login");

    // 11. Log in as Viewer and verify RBAC restrictions across UI and API
    await page.locator("#email").fill("viewer@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("complementary").getByText("VIEWER", { exact: true })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("Thorfinn", { exact: true })).toBeVisible();

    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page.getByRole("button", { name: /Select PDF Files/i })).toHaveCount(0);

    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Review$/i })).toHaveCount(0);
    await expect(page.getByText("Read-only").first()).toBeVisible();

    // Viewer cannot access traces or evaluation run controls
    await page.getByRole("link", { name: "Evaluation", exact: true }).click();
    await expect(page.getByRole("button", { name: /Run Workspace Benchmark/i })).toHaveCount(0);
    await expect(page.getByText(/Retrieval Accuracy Across Strategies/i)).toBeVisible();

    await page.getByRole("link", { name: "Workspace Settings", exact: true }).click();
    await expect(page.getByText(/Workspace Audit History/i)).toHaveCount(0);

    await page.getByRole("button", { name: /Sign Out/i }).click();
    await expect(page).toHaveURL("/login");

    // 11b. Log in as Analyst and verify display name & role badge
    await page.locator("#email").fill("analyst@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("complementary").getByText("ANALYST", { exact: true })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("Light Yagami", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: /Sign Out/i }).click();
    await expect(page).toHaveURL("/login");

    // 12. Log in as Demo Owner and capture clean screenshots of every major view
    await page.locator("#email").fill("owner@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("complementary").getByText("OWNER", { exact: true })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("Minato", { exact: true })).toBeVisible();
    await expect(page.getByText("Total Documents")).toBeVisible();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-overview.png"), fullPage: false });

    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page.getByText("01_digital_coa_novabiologics.pdf").first()).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-documents.png"), fullPage: false });

    await page
      .locator("tr", { hasText: "01_digital_coa_novabiologics.pdf" })
      .getByTitle("Inspect Document")
      .click();
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 30_000 });
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-document-viewer.png"), fullPage: false });

    await page.getByRole("link", { name: "Intelligence", exact: true }).click();
    await page.getByLabel("Retrieval strategy").selectOption("hybrid_rrf");
    await page.getByLabel("Semantic verification mode").selectOption("deterministic");
    await page
      .getByPlaceholder(/Ask a question grounded strictly/i)
      .fill("Compare assay purity and acceptance criteria in NovaBiologics certificates.");
    await page.getByRole("button", { name: /Run Query/i }).click();
    await expect(page.getByText(/Evidence & Claim Verification/i)).toBeVisible({ timeout: 45_000 });
    await page.getByText(/Retrieval Pipeline Inspector/i).click();
    await expect(page.getByText(/Stage Execution & Latencies/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-intelligence.png"), fullPage: true });

    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page.getByText(/Rule & Origin/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-compliance.png"), fullPage: false });

    await page.getByRole("link", { name: "Evaluation", exact: true }).click();
    await expect(page.getByText(/Retrieval Accuracy Across Strategies/i)).toBeVisible();
    await page.waitForTimeout(800);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-evaluation.png"), fullPage: true });

    await page.getByRole("link", { name: "Workspace Settings", exact: true }).click();
    await expect(page.getByText(/Workspace Audit History/i)).toBeVisible();
    await expect(page.getByRole("cell", { name: "owner@cipher.local", exact: true }).first()).toBeVisible();
    await expect(page.getByRole("cell", { name: "Minato", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Light Yagami", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Thorfinn", exact: true })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-settings.png"), fullPage: false });
  });
});
